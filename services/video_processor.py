import os
import re
import subprocess
import json
import httpx
from pathlib import Path
from config import settings

try:
    import structlog
    logger = structlog.get_logger()
    log = logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    log = logger

OUT = Path(settings.VIDEO_OUTPUT_DIR)
OUT.mkdir(parents=True, exist_ok=True)


def get_render_dimensions() -> tuple[int, int]:
    """Retorna largura e altura de saída (9:16) conforme configuração."""
    preset = getattr(settings, "RENDER_PRESET", "fast").lower()
    if preset in ("hq", "1080p", "high"):
        return 1080, 1920
    # Padrão rápido para economia de CPU (ideal para instâncias com 2 núcleos)
    return 720, 1280


W, H = get_render_dimensions()


def _probe_duration(video_path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        str(video_path),
    ]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(json.loads(out.stdout)["format"]["duration"])


def _probe_dimensions(video_path: Path) -> tuple[int, int]:
    """Obtém largura e altura do vídeo via ffprobe."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "json",
        str(video_path),
    ]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(out.stdout)
        stream = data["streams"][0]
        return int(stream["width"]), int(stream["height"])
    except Exception:
        return 1920, 1080


_letterbox_cache: dict[str, tuple[int, int, int, int] | None] = {}
_layout_cache: dict[str, dict] = {}


def detect_screen_and_webcam_layout(video_path: Path, sample_time: float = 15.0) -> dict:
    """
    Usa Gemini Multimodal Vision em 1 frame de amostragem para detectar com precisão
    a posição da tela/gráfico e a posição da webcam do apresentador.
    """
    path_key = str(video_path)
    if path_key in _layout_cache:
        return _layout_cache[path_key]

    import tempfile, base64
    thumb_path = Path(tempfile.gettempdir()) / f"layout_{Path(video_path).stem}.jpg"
    cmd = ["ffmpeg", "-y", "-ss", str(max(0.0, sample_time)), "-i", str(video_path), "-vframes", "1", str(thumb_path)]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Fallback inteligente (webcam à esquerda padrão de muitas lives de trading)
    layout = {
        "is_screen_cam": True,
        "has_webcam": True,
        "webcam_side": "left",
        "webcam_box": [130, 0, 870, 333],
        "screen_box": [130, 333, 870, 1000]
    }

    if thumb_path.exists():
        try:
            with open(thumb_path, "rb") as f:
                img_b64 = base64.b64encode(f.read()).decode("utf-8")

            prompt = (
                "Analise este quadro de vídeo 16:9.\n"
                "Pergunta essencial: Este vídeo é uma GRAVAÇÃO DE TELA DE COMPUTADOR / APRESENTAÇÃO (mostrando gráficos financeiros, software, slides, navegador, tutoriais de tela) acompanhada de uma webcam/câmera PIP do apresentador?\n"
                "OU é um vídeo convencional de CÂMERA / ESTÚDIO / TALKING HEAD em tela cheia (apresentador falando diretamente para a câmera sem tela de computador compartilhada)?\n\n"
                "Responda estritamente em JSON:\n"
                "{\n"
                '  "is_screen_cam": true, // false se for apenas vídeo de câmera normal sem tela de computador\n'
                '  "webcam_side": "left", // "left" ou "right" (ou null se is_screen_cam for false)\n'
                '  "webcam_box": [ymin, xmin, ymax, xmax], // coordenadas normalizadas de 0 a 1000 da câmera\n'
                '  "screen_box": [ymin, xmin, ymax, xmax] // coordenadas normalizadas de 0 a 1000 da tela/gráfico (ou null se false)\n'
                "}"
            )
            api_key = os.environ.get("GEMINI_API_KEY") or getattr(settings, "GEMINI_API_KEY", "")
            if not api_key:
                logger.warning("detect_screen_and_webcam_layout.missing_gemini_api_key")
                raise ValueError("GEMINI_API_KEY não configurada")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
            payload = {
                "contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}}]}],
                "generationConfig": {"temperature": 0.1, "response_mime_type": "application/json"}
            }
            res = httpx.post(url, json=payload, timeout=12.0)
            if res.status_code == 200:
                raw_json = res.json()["candidates"][0]["content"]["parts"][0]["text"]
                data = json.loads(raw_json)
                if "is_screen_cam" in data:
                    layout["is_screen_cam"] = bool(data["is_screen_cam"])
                if "webcam_side" in data and "screen_box" in data and data.get("screen_box"):
                    layout["webcam_side"] = data["webcam_side"]
                    layout["webcam_box"] = data.get("webcam_box", layout["webcam_box"])
                    layout["screen_box"] = data["screen_box"]
        except Exception as e:
            logger.warning("detect_screen_and_webcam_layout.fallback", error=str(e))
        finally:
            try:
                thumb_path.unlink()
            except Exception:
                pass

    _layout_cache[path_key] = layout
    return layout


def detect_letterbox_crop(video_path: Path, start: float = 0.0, duration: float = 60.0) -> tuple[int, int, int, int] | None:
    """
    Detecta tarjas pretas horizontais (letterbox) embutidas no vídeo-fonte via cropdetect.
    Cacheia por arquivo para eliminar execuções redundantes do FFmpeg em clipes subsequentes.
    """
    path_key = str(video_path)
    if path_key in _letterbox_cache:
        return _letterbox_cache[path_key]

    orig_w, orig_h = _probe_dimensions(video_path)
    if orig_w <= 0 or orig_h <= 0 or duration <= 0:
        _letterbox_cache[path_key] = None
        return None
    from collections import Counter
    votes: Counter = Counter()
    for frac in (0.2, 0.5, 0.8):
        t = max(0.0, start + duration * frac)
        cmd = [
            "ffmpeg", "-hide_banner", "-ss", f"{t:.2f}", "-i", str(video_path),
            "-t", "2", "-vf", "cropdetect=limit=24:round=2:reset=0", "-an", "-f", "null", "-",
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        except Exception:
            continue
        last = None
        for line in res.stderr.splitlines():
            if "crop=" in line:
                last = line.split("crop=")[-1].strip()
        if last:
            votes[last] += 1
    if not votes:
        _letterbox_cache[path_key] = None
        return None
    try:
        w, h, x, y = (int(v) for v in votes.most_common(1)[0][0].split(":"))
    except Exception:
        _letterbox_cache[path_key] = None
        return None
    if w < orig_w * 0.98 or h > orig_h * 0.96 or h < orig_h * 0.4:
        _letterbox_cache[path_key] = None
        return None
    res = (orig_w, (h // 2) * 2, 0, (y // 2) * 2)
    _letterbox_cache[path_key] = res
    return res


def _probe_has_audio(video_path: Path) -> bool:
    """Verifica se o arquivo contém trilha de áudio."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-select_streams", "a:0",
        "-show_entries", "stream=codec_type",
        "-of", "json",
        str(video_path),
    ]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, check=True)
        data = json.loads(out.stdout)
        return len(data.get("streams", [])) > 0
    except Exception:
        return True


def detect_face_box(video_path: Path, start: float, duration: float) -> tuple[float, float, float, float] | None:
    """
    Detecta a posição e tamanho normalizados (center_x, center_y, width, height) do rosto dominante.
    Retorna None se não houver rostos ou se as bibliotecas não estiverem instaladas.
    """
    if duration <= 0:
        return None

    sample_points = [
        start + (duration * 0.2),
        start + (duration * 0.5),
        start + (duration * 0.8),
    ]

    boxes = []

    # 1. Tentativa via MediaPipe (alta precisão)
    try:
        import mediapipe as mp
        import cv2

        mp_face = mp.solutions.face_detection
        with mp_face.FaceDetection(model_selection=1, min_detection_confidence=0.45) as detector:
            cap = cv2.VideoCapture(str(video_path))
            for t in sample_points:
                cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
                ret, frame = cap.read()
                if not ret or frame is None:
                    continue
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                res = detector.process(rgb)
                if res and res.detections:
                    best_det = max(
                        res.detections,
                        key=lambda d: d.location_data.relative_bounding_box.width * d.location_data.relative_bounding_box.height,
                    )
                    bb = best_det.location_data.relative_bounding_box
                    cx = bb.xmin + (bb.width / 2.0)
                    cy = bb.ymin + (bb.height / 2.0)
                    boxes.append((cx, cy, bb.width, bb.height))
            cap.release()

        if boxes:
            import statistics
            med_cx = float(statistics.median([b[0] for b in boxes]))
            med_cy = float(statistics.median([b[1] for b in boxes]))
            med_w  = float(statistics.median([b[2] for b in boxes]))
            med_h  = float(statistics.median([b[3] for b in boxes]))
            return (med_cx, med_cy, med_w, med_h)
    except Exception:
        pass

    # 2. Fallback via OpenCV Haar Cascade
    try:
        import cv2
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        face_cascade = cv2.CascadeClassifier(cascade_path)
        cap = cv2.VideoCapture(str(video_path))
        for t in sample_points:
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
            ret, frame = cap.read()
            if not ret or frame is None:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=4, minSize=(60, 60))
            if len(faces) > 0:
                largest = max(faces, key=lambda f: f[2] * f[3])
                x, y, w, h = largest
                cx = (x + w / 2.0) / frame.shape[1]
                cy = (y + h / 2.0) / frame.shape[0]
                rw = w / frame.shape[1]
                rh = h / frame.shape[0]
                boxes.append((cx, cy, rw, rh))
        cap.release()

        if boxes:
            import statistics
            med_cx = float(statistics.median([b[0] for b in boxes]))
            med_cy = float(statistics.median([b[1] for b in boxes]))
            med_w  = float(statistics.median([b[2] for b in boxes]))
            med_h  = float(statistics.median([b[3] for b in boxes]))
            return (med_cx, med_cy, med_w, med_h)
    except Exception:
        pass

    return None


def detect_speaker_face_x(video_path: Path, start: float, duration: float) -> float | None:
    """
    Detecta a posição horizontal média do rosto do falante (0.0 = esquerda, 1.0 = direita).
    Usa MediaPipe Face Detection ou OpenCV Haar Cascade com amostragem leve de frames.
    Retorna None se não houver rostos ou se as bibliotecas não estiverem instaladas.
    """
    box = detect_face_box(video_path, start, duration)
    return box[0] if box else None


def detect_dual_faces_x(video_path: Path, start: float, duration: float) -> tuple[float, float] | None:
    """
    Detecta se existem simultaneamente dois rostos distintos (esquerda e direita) no enquadramento
    para habilitar layout split-screen genuíno.
    Retorna (left_x, right_x) se ambos os lados tiverem rostos detectados com confiança.
    Retorna None se houver apenas 1 pessoa (ou nenhuma), indicando fallback seguro para modo fill.
    """
    if duration <= 0:
        return None

    sample_points = [
        start + (duration * 0.15),
        start + (duration * 0.35),
        start + (duration * 0.55),
        start + (duration * 0.75),
        start + (duration * 0.90),
    ]

    left_faces = []
    right_faces = []

    # 1. Tentativa via MediaPipe (alta precisão)
    try:
        import mediapipe as mp
        import cv2

        mp_face = mp.solutions.face_detection
        with mp_face.FaceDetection(model_selection=1, min_detection_confidence=0.45) as detector:
            cap = cv2.VideoCapture(str(video_path))
            for t in sample_points:
                cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
                ret, frame = cap.read()
                if not ret or frame is None:
                    continue
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                res = detector.process(rgb)
                if res and res.detections:
                    for det in res.detections:
                        bb = det.location_data.relative_bounding_box
                        center_x = bb.xmin + (bb.width / 2.0)
                        if bb.width > 0.04 and bb.height > 0.04:
                            if center_x < 0.48:
                                left_faces.append(center_x)
                            elif center_x > 0.52:
                                right_faces.append(center_x)
            cap.release()
    except Exception:
        pass

    # 2. Fallback via OpenCV Haar Cascade se MediaPipe não achar
    if not left_faces or not right_faces:
        try:
            import cv2
            cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            face_cascade = cv2.CascadeClassifier(cascade_path)
            cap = cv2.VideoCapture(str(video_path))
            for t in sample_points:
                cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
                ret, frame = cap.read()
                if not ret or frame is None:
                    continue
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                faces = face_cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=4, minSize=(60, 60))
                for (fx, fy, fw, fh) in faces:
                    cx = (fx + fw / 2.0) / frame.shape[1]
                    if cx < 0.48:
                        left_faces.append(cx)
                    elif cx > 0.52:
                        right_faces.append(cx)
            cap.release()
        except Exception:
            pass

    # Validação estrita de presença bilateral:
    # Ambos os lados (esquerda e direita) precisam ter pelo menos 2 detecções confirmadas
    # Se faltar um lado, é uma cena de plano fechado/solo -> não divide a tela para não duplicar
    if len(left_faces) < 2 or len(right_faces) < 2:
        return None

    import statistics
    left_x = float(statistics.median(left_faces))
    right_x = float(statistics.median(right_faces))

    # Clamping de segurança para enquadramentos utilizáveis
    left_x = max(0.12, min(0.45, left_x))
    right_x = max(0.55, min(0.88, right_x))

    return left_x, right_x


def build_dynamic_split_filter(
    video_path: Path,
    start: float,
    duration: float,
    W: int,
    H: int,
    v_src: str = "[0:v]",
) -> str | None:
    """
    Constrói filter_complex com auto-reframe inteligente corte-a-corte (estilo Opus Clip).
    - Cenas com duas pessoas / plano aberto: empilha Convidados no topo e Host na base com linha divisória.
    - Cenas com plano fechado (close-up de fala individual): expande para 9:16 vertical centralizado no falante.
    Retorna a string do filtro que produz [v_base], ou None para fallback padrão.
    """
    if duration <= 1.0 or not video_path.exists():
        return None

    orig_w, orig_h = _probe_dimensions(video_path)
    if orig_w <= 0 or orig_h <= 0:
        return None

    raw_cuts = _detect_scenes_in_window(video_path, start, start + duration)
    cuts = [round(c, 2) for c in raw_cuts if (start + 1.2) <= c <= (start + duration - 1.2)]

    shots = []
    curr = start
    for c in cuts:
        if c - curr >= 1.2:
            shots.append((curr, c))
            curr = c
    shots.append((curr, start + duration))

    if not shots:
        return None

    split_h = H // 2
    crop_h_s = orig_h
    crop_w_s = int(orig_h * (W / split_h))
    if crop_w_s > orig_w:
        crop_w_s = orig_w
        crop_h_s = int(crop_w_s * (split_h / W))
    crop_w_s = (crop_w_s // 2) * 2
    crop_h_s = (crop_h_s // 2) * 2
    crop_y_s = (max(0, (orig_h - crop_h_s) // 2) // 2) * 2

    scale_w = int(orig_w * (H / orig_h)) if orig_h > 0 else W
    pan_range = max(0, scale_w - W)

    has_at_least_one_split = False
    shot_configs = []

    for idx, (s_t, e_t) in enumerate(shots):
        s_dur = e_t - s_t
        rel_s = max(0.0, s_t - start)
        rel_e = e_t - start

        dual = detect_dual_faces_x(video_path, s_t, s_dur)
        if dual is not None:
            has_at_least_one_split = True
            shot_configs.append((idx, rel_s, rel_e, "split", dual))
        else:
            face_x = detect_speaker_face_x(video_path, s_t, s_dur)
            shot_configs.append((idx, rel_s, rel_e, "solo", face_x))

    if not has_at_least_one_split:
        return None

    filter_lines = []
    for idx, rel_s, rel_e, mode, data in shot_configs:
        if mode == "split":
            left_x, right_x = data
            ideal_c1 = int(left_x * orig_w)
            ideal_c2 = int(right_x * orig_w)
            cx1 = (max(0, min(orig_w - crop_w_s, ideal_c1 - (crop_w_s // 2))) // 2) * 2
            cx2 = (max(0, min(orig_w - crop_w_s, ideal_c2 - (crop_w_s // 2))) // 2) * 2

            filter_lines.append(
                f"{v_src}trim=start={rel_s:.3f}:end={rel_e:.3f},setpts=PTS-STARTPTS,split=2[tin_{idx}][bin_{idx}];"
                f"[tin_{idx}]crop={crop_w_s}:{crop_h_s}:{cx1}:{crop_y_s},scale={W}:{split_h},setsar=1[top_{idx}];"
                f"[bin_{idx}]crop={crop_w_s}:{crop_h_s}:{cx2}:{crop_y_s},scale={W}:{split_h},setsar=1[bot_{idx}];"
                f"[top_{idx}][bot_{idx}]vstack=inputs=2,drawbox=x=0:y={split_h - 2}:w={W}:h=4:color=black@0.9:t=fill[vshot_{idx}];"
            )
        else:
            face_x = data
            if face_x is not None and pan_range > 0:
                ideal_center = int(face_x * scale_w)
                crop_x = (max(0, min(pan_range, ideal_center - (W // 2))) // 2) * 2
                solo_scale_crop = f"scale={scale_w}:{H},crop={W}:{H}:{crop_x}:0,setsar=1"
            else:
                solo_scale_crop = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"

            filter_lines.append(
                f"{v_src}trim=start={rel_s:.3f}:end={rel_e:.3f},setpts=PTS-STARTPTS,{solo_scale_crop}[vshot_{idx}];"
            )

    concat_inputs = "".join(f"[vshot_{i}]" for i, _, _, _, _ in shot_configs)
    filter_lines.append(f"{concat_inputs}concat=n={len(shot_configs)}:v=1:a=0[v_base];")

    return "".join(filter_lines)


def plan_jump_cut_intervals(
    start: float,
    end: float,
    segments: list[dict] | None,
    min_silence: float = 0.22,
    lead_in: float = 0.08,
    lead_out: float = 0.08,
    target_active_duration: float | None = None,
    max_scan_window: float = 120.0,
) -> list[tuple[float, float]]:
    """
    Identifica sub-intervalos ativos de fala dentro de [start, end].
    Elimina pausas de silêncio mortas (> min_silence) mantendo margem natural de fala.
    Se target_active_duration for especificado e a fala útil ficar abaixo do alvo (ex: < 68s),
    avança dinamicamente no vídeo para incorporar mais fala da mesma cena até completar a duração desejada.
    """
    if not segments:
        return [(start, end)]

    desired_active = float(target_active_duration) if target_active_duration else (end - start)
    is_monetization = desired_active >= 60.0

    curr_start = start
    curr_end = end

    def _extract_speech_intervals(s_win: float, e_win: float) -> list[tuple[float, float]]:
        clip_segs = [s for s in segments if float(s.get("end", 0)) > s_win and float(s.get("start", 0)) < e_win]
        if not clip_segs:
            return []
        ranges = []
        for s in clip_segs:
            s_st = max(s_win, float(s.get("start", s_win)))
            s_en = min(e_win, float(s.get("end", e_win)))
            if s_en > s_st:
                ranges.append((s_st, s_en))
        if not ranges:
            return []
        merged_ranges = []
        c_s, c_e = ranges[0]
        for n_s, n_e in ranges[1:]:
            if n_s - c_e <= min_silence:
                c_e = max(c_e, n_e)
            else:
                merged_ranges.append((c_s, c_e))
                c_s, c_e = n_s, n_e
        merged_ranges.append((c_s, c_e))

        exp = []
        for m_s, m_e in merged_ranges:
            ext_s = max(s_win, m_s - lead_in)
            ext_e = min(e_win, m_e + lead_out)
            if exp and ext_s <= exp[-1][1]:
                p_s, _ = exp.pop()
                exp.append((p_s, ext_e))
            else:
                exp.append((ext_s, ext_e))
        return exp

    intervals = _extract_speech_intervals(curr_start, curr_end)
    active_dur = sum(e - s for s, e in intervals)

    # Compensação Dinâmica: avança na cena puxando mais fala para compensar os silêncios cortados
    if is_monetization and active_dur < desired_active:
        future_segs = [s for s in segments if float(s.get("start", 0)) >= curr_end]
        for seg in future_segs:
            seg_en = float(seg.get("end", 0))
            if seg_en - start > max_scan_window:
                break
            curr_end = max(curr_end, seg_en + 0.5)
            intervals = _extract_speech_intervals(curr_start, curr_end)
            active_dur = sum(e - s for s, e in intervals)
            if active_dur >= desired_active:
                break

    if not intervals:
        return [(start, end)]

    # Se a diferença para a borda inicial for mínima (< 0.20s), mantém a borda inicial
    if intervals and (intervals[0][0] - curr_start) < 0.20:
        intervals[0] = (curr_start, intervals[0][1])
    # Para o final, preserva o corte rente à fala sem silêncio morto (SEAMLESS LOOP para retenção)
    if intervals and (curr_end - intervals[-1][1]) < 0.08:
        intervals[-1] = (intervals[-1][0], curr_end)

    total_kept = sum(e - s for s, e in intervals)

    # Trava de segurança TikTok / Monetização:
    # Se o corte original pretendia ser monetizável (>= 60s) e a soma dos intervalos cortados
    # ficou abaixo de 64.0s, descarta os jump cuts para garantir > 61s no MP4 final pós-speed boost.
    if is_monetization and (total_kept < 64.0 or (desired_active >= 64.0 and total_kept < 64.0)):
        return [(start, end)]

    if (curr_end - curr_start) - total_kept < 0.6:
        return [(curr_start, curr_end)]

    return intervals


def _remap_time_for_jump_cuts(t: float, intervals: list[tuple[float, float]]) -> float:
    """Mapeia o timestamp original do vídeo para a linha do tempo concatenada pós-corte de silêncios."""
    accum = 0.0
    for s, e in intervals:
        dur = e - s
        if t < s:
            return accum
        elif t <= e:
            return accum + (t - s)
        accum += dur
    return accum


SPORT_ASPECT_MODES = ("sport", "sport_fit", "sport_follow")
SPORT_ENHANCE_FILTER = ",unsharp=5:5:0.7,eq=contrast=1.05:saturation=1.15"


def detect_action_track(
    video_path: Path,
    start: float,
    duration: float,
    fps: int = 4,
    keypoint_every: float = 1.5,
) -> list[tuple[float, float]] | None:
    """
    Estima a posição horizontal (0..1) da ação principal ao longo do clipe (ex: drible, finalização) usando o
    centroide de movimento entre frames de baixa resolução, com suavização (mediana + EMA + limite de velocidade).
    Retorna lista de keypoints (t_segundos, x_normalizado) ou None quando não há movimento confiável.
    """
    try:
        import numpy as np
        fw, fh = 160, 90
        cmd = [
            "ffmpeg", "-v", "error",
            "-ss", f"{max(0.0, start):.3f}", "-t", f"{max(1.0, duration):.3f}",
            "-i", str(video_path),
            "-vf", f"fps={fps},scale={fw}:{fh},format=gray",
            "-f", "rawvideo", "-",
        ]
        raw = subprocess.check_output(cmd, timeout=60)
        frames = np.frombuffer(raw, dtype=np.uint8)
        n = len(frames) // (fw * fh)
        if n < 4:
            return None
        frames = frames[: n * fw * fh].reshape(n, fh, fw).astype(np.int16)

        top_skip = int(fh * 0.12)  # ignora placar/gráficos no topo
        xs: list[float | None] = []
        cols = np.arange(fw, dtype=np.float64)
        for i in range(1, n):
            diff = np.abs(frames[i, top_skip:, :] - frames[i - 1, top_skip:, :]).astype(np.float64)
            thr = max(18.0, float(np.percentile(diff, 90)))
            mask = np.where(diff >= thr, diff, 0.0)
            col_w = mask.sum(axis=0)
            total = float(col_w.sum())
            if total < 400.0:
                xs.append(None)
            else:
                xs.append(float((cols * col_w).sum() / total) / (fw - 1))

        valid = [x for x in xs if x is not None]
        if len(valid) < max(3, int(len(xs) * 0.5)):
            return None

        # preenche lacunas com o último valor válido (ou mediana global)
        median_all = float(np.median(valid))
        filled: list[float] = []
        last = median_all
        for x in xs:
            if x is not None:
                last = x
            filled.append(last)

        # mediana móvel (janela 5) + EMA + limite de velocidade
        arr = np.array(filled, dtype=np.float64)
        pad = np.pad(arr, (2, 2), mode="edge")
        med = np.array([np.median(pad[i:i + 5]) for i in range(len(arr))])
        smooth: list[float] = []
        cur = float(med[0])
        max_step = 0.35 / fps  # no máx. 35% da largura por segundo
        for v in med:
            target = cur + 0.3 * (float(v) - cur)
            step = max(-max_step, min(max_step, target - cur))
            cur = cur + step
            smooth.append(cur)

        step_frames = max(1, int(round(keypoint_every * fps)))
        keypoints: list[tuple[float, float]] = []
        for idx in range(0, len(smooth), step_frames):
            keypoints.append((round((idx + 1) / fps, 3), round(float(smooth[idx]), 4)))
        last_t = round(len(smooth) / fps + 1.0, 3)
        if not keypoints or keypoints[-1][0] < last_t:
            keypoints.append((last_t, round(float(smooth[-1]), 4)))
        if keypoints[0][0] > 0:
            keypoints.insert(0, (0.0, keypoints[0][1]))
        return keypoints if len(keypoints) >= 2 else None
    except Exception as exc:
        try:
            log.warning("video_processor.action_track_failed", error=str(exc)[:140])
        except TypeError:
            log.warning("video_processor.action_track_failed: %s", str(exc)[:140])
        return None


def _build_x_expr(keypoints: list[tuple[float, float]], crop_w: int, orig_w: int) -> str:
    """Monta expressão FFmpeg linear por partes para o X do crop (em pixels) acompanhando a ação."""
    max_x = max(0, orig_w - crop_w)

    def _px(xn: float) -> float:
        return max(0.0, min(float(max_x), xn * orig_w - crop_w / 2.0))

    pts = [(float(t), _px(x)) for t, x in keypoints]
    expr = f"{pts[-1][1]:.1f}"
    for (t0, x0), (t1, x1) in reversed(list(zip(pts[:-1], pts[1:]))):
        dt = max(0.001, t1 - t0)
        seg = f"{x0:.1f}+({x1 - x0:.1f})*(t-{t0:.3f})/{dt:.3f}"
        expr = f"if(lt(t,{t1:.3f}),{seg},{expr})"
    return expr


def build_sport_filter(
    v_src: str,
    mode: str,
    W: int,
    H: int,
    orig_w: int,
    orig_h: int,
    keypoints: list[tuple[float, float]] | None = None,
    enhance: bool = True,
) -> str:
    """
    Enquadramento para lances de futebol: fundo desfocado + campo visível centralizado.
    - sport / sport_fit: vídeo 16:9 inteiro (nunca perde o lance).
    - sport_follow: recorte 4:3 (75% da largura) que acompanha a ação (fallback: fit se não houver tracking).
    """
    enh = SPORT_ENHANCE_FILTER if enhance else ""
    follow = mode == "sport_follow" and keypoints and orig_w > 0
    if follow:
        crop_w = (int(orig_w * 0.75) // 2) * 2
        x_expr = _build_x_expr(keypoints, crop_w, orig_w)
        fg_chain = f"crop=w={crop_w}:h={orig_h}:x='{x_expr}':y=0,scale={W}:-2:flags=lanczos,setsar=1{enh}"
    else:
        fg_chain = f"scale={W}:-2:flags=lanczos,setsar=1{enh}"
    return (
        f"{v_src}split=2[sp_bg][sp_fg];"
        f"[sp_bg]scale=270:480:flags=fast_bilinear:force_original_aspect_ratio=increase,"
        f"crop=270:480,boxblur=10:2,eq=brightness=-0.08,scale={W}:{H}:flags=fast_bilinear[bg];"
        f"[sp_fg]{fg_chain}[fg];"
        f"[bg][fg]overlay=0:(H-h)/2-80[v_base];"
    )


def cut_and_convert_to_vertical(
    video_path: Path,
    start: float,
    end: float,
    output_path: str,
    segments: list[dict] | None = None,  # segmentos Whisper para legendas
    subtitle_style: str = "none",        # "none" | "simple" | "karaoke"
    aspect_mode: str = "fill",           # "fill" (com auto face tracking) | "blur" (fundo desfocado)
    hook_text: str | None = None,        # Texto de gancho nos primeiros 5s
    headline_text: str | None = None,    # Banner superior chamativo persistente
    jump_cut: bool = True,               # Remove pausas mortas de silêncio se ativo
    enable_bgm: bool = True,             # Trilha de fundo royalty-free para mascarar Content ID
    bgm_volume: float = 0.08,            # Volume sutil de BGM (0.05 - 0.12)
    speed_boost: float = 1.03,           # Leve aceleração (1.03x) para alterar pitch e tempo
    horizontal_flip: bool = False,       # Espelha horizontalmente o vídeo (anti-fingerprint óptico)
    watermark_text: str | None = None,   # Marca d'água / assinatura autoral no canto
    cta_text: str | None = None,         # Chamada para ação (CTA) de engajamento nos últimos segundos
    motion_overlay: str | None = None,   # Tarja/motion gráfico oficial (ex: AchismosTV / Sicoob 1080x238)
    teaser_interval: tuple[float, float] | None = None, # Gancho em vídeo de 2 a 4s costurado no segundo zero (Opus-style)
    punch_in: bool = True,               # Zoom 108% alternado a cada 4s para retenção/quebra de padrão visual
    subtitle_theme: str | None = None,   # Tema visual de legenda/gancho (ex: 'sicoob' para Turquesa #00AE9D)
    campaign_audio: str | None = None,   # Faixa oficial de campanha (ex: Rafa & Junior) mixada bem audível
    campaign_audio_offset: float | None = None, # Offset exato (s) na faixa de campanha p/ sincronia com karaoke
    campaign_audio_volume: float = 1.0,  # Volume da faixa de campanha
    original_audio_volume: float = 0.15, # Volume do áudio original quando há faixa de campanha
    frame_overlay: str | None = None,    # Template PNG RGBA 1080x1920 com transparência central (ex: LukAI Cortes)
) -> Path:
    """
    Corta start→end, converte para 9:16 com auto face tracking, legendas, gancho, headline, BGM e jump-cuts opcionais.
    - fill (padrão): zoom 1080x1920 centralizado no rosto do falante (ou centro se sem rosto).
    - blur: letterbox com fundo desfocado acima e abaixo.
    - hook_text: texto chamativo fixado no topo nos primeiros 4.5s.
    - headline_text: banner superior persistente durante todo o corte.
    - enable_bgm: mix de música neutra sutil para quebra de fingerprint de áudio.
    - speed_boost: aceleração 1.03x de vídeo e áudio contra Content ID.
    - horizontal_flip: espelhamento óptico que quebra hashes de imagem sem inverter legendas.
    - watermark_text: assinatura autoral do canal de cortes no canto inferior.
    - jump_cut: remove pausas mortas de respiração e silêncios mantendo sincronia perfeita.
    """
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    raw_duration = end - start
    if raw_duration <= 1.0:
        raise ValueError(f"Intervalo inválido para corte: start={start:.2f}, end={end:.2f}")
    duration = raw_duration

    W, H = get_render_dimensions()

    has_audio = _probe_has_audio(video_path)

    valid_teaser = None
    teaser_dur = 0.0
    if teaser_interval:
        t_s, t_e = teaser_interval
        # Só ativa se o teaser tiver entre 1.5s e 5.5s e estiver dentro do escopo do vídeo
        if t_e > t_s + 1.2 and (t_e - t_s) <= 5.5 and t_s >= start + 2.5:
            valid_teaser = (t_s, t_e)
            teaser_dur = t_e - t_s

    # 1. Planejamento de intervalos com jump-cuts se solicitado
    intervals = [(start, end)]
    if jump_cut and segments and has_audio:
        intervals = plan_jump_cut_intervals(start, end, segments, target_active_duration=duration)
        # Garantia monetizável: se o clipe de entrada tinha >= 64s, o resultado com jump-cuts
        # NUNCA pode ter menos de 64s. Se tiver, recua para o clipe contínuo sem cortes de silêncio.
        if duration >= 64.0 and sum(e - s for s, e in intervals) < 64.0:
            intervals = [(start, end)]

    body_intervals = list(intervals)
    # NÃO insere valid_teaser no intervals do stream 0:v para não quebrar a ordem cronológica do decodificador
    is_jump_cut = len(intervals) > 1 or (len(intervals) == 1 and (abs(intervals[0][0] - start) > 0.05 or abs(intervals[0][1] - end) > 0.05))
    final_target_duration = max(1.0, (sum(e - s for s, e in intervals) if is_jump_cut else duration) + teaser_dur)

    # O alcance máximo no vídeo original pode se estender além de 'end' devido à compensação dinâmica
    clip_max_end = max(end, max((e for _, e in intervals), default=end))

    # 2. Prepara arquivo de legendas/gancho/headline/watermark se necessário
    sub_filter = None
    has_sub = subtitle_style != "none" and bool(segments)
    has_hook = bool(hook_text and hook_text.strip())
    has_headline = bool(headline_text and headline_text.strip())
    has_watermark = bool(watermark_text and watermark_text.strip())
    resolved_cta = cta_text if cta_text is not None else (settings.CTA_TEXT if getattr(settings, "ENABLE_CTA", True) else None)
    has_cta = bool(resolved_cta and resolved_cta.strip())

    dual_faces = detect_dual_faces_x(video_path, start, duration) if aspect_mode in ("split", "smart_split") else None
    effective_aspect_mode = aspect_mode
    screencam_layout = None
    if aspect_mode in ("split", "smart_split", "screen_cam"):
        if aspect_mode in ("split", "smart_split"):
            effective_aspect_mode = aspect_mode
        else:
            screencam_layout = detect_screen_and_webcam_layout(video_path, sample_time=start + (duration / 2.0))
            if screencam_layout.get("is_screen_cam", True):
                effective_aspect_mode = "screen_cam"
            else:
                log.info("video_processor.screen_cam_fallback_to_fill", reason="camera_only_detected", orig_aspect=aspect_mode)
                effective_aspect_mode = "fill"
    is_split = (effective_aspect_mode in ("split", "smart_split", "screen_cam"))

    if has_sub or has_hook or has_headline or has_watermark or has_cta:
        from services.subtitle_generator import (
            generate_ass_hook_only,
            generate_ass_simple,
            generate_ass_karaoke,
        )

        sub_dir = OUT / "subs"
        sub_dir.mkdir(parents=True, exist_ok=True)
        sub_path = sub_dir / f"{out.stem}.ass"

        adjusted = []
        if has_sub and segments:
            # Se houver teaser, mapeia primeiro as legendas do teaser (tempo 0.0 até teaser_dur)
            if valid_teaser:
                t_s, t_e = valid_teaser
                for s in segments:
                    if s["end"] > t_s and s["start"] < t_e:
                        t_c_start = max(0.0, s["start"] - t_s)
                        t_c_end = min(teaser_dur, s["end"] - t_s)
                        if t_c_end > t_c_start:
                            t_item = {**s, "start": t_c_start, "end": t_c_end}
                            if "words" in s and s["words"]:
                                t_words = []
                                for w in s["words"]:
                                    w_st = float(w.get("start", s["start"]))
                                    w_en = float(w.get("end", s["end"]))
                                    if w_en > t_s and w_st < t_e:
                                        w_mapped_st = max(0.0, w_st - t_s)
                                        w_mapped_en = min(teaser_dur, w_en - t_s)
                                        if w_mapped_en > w_mapped_st:
                                            t_words.append({**w, "start": w_mapped_st, "end": w_mapped_en})
                                if t_words:
                                    t_item["words"] = t_words
                                else:
                                    t_item.pop("words", None)
                            adjusted.append(t_item)

            # Em seguida, mapeia as legendas do corpo principal (deslocadas pelo teaser_dur)
            for s in segments:
                if s["end"] > start and s["start"] < clip_max_end:
                    if is_jump_cut:
                        c_start = _remap_time_for_jump_cuts(float(s["start"]), body_intervals) + teaser_dur
                        c_end = _remap_time_for_jump_cuts(float(s["end"]), body_intervals) + teaser_dur
                    else:
                        c_start = max(0.0, s["start"] - start) + teaser_dur
                        c_end = max(0.0, s["end"] - start) + teaser_dur

                    if c_end > c_start:
                        item = {**s, "start": c_start, "end": c_end}
                        if "words" in s and s["words"]:
                            mapped_words = []
                            for w in s["words"]:
                                w_raw_end = float(w.get("end", s["end"]))
                                w_raw_start = float(w.get("start", s["start"]))
                                if w_raw_end > start and w_raw_start < clip_max_end:
                                    if is_jump_cut:
                                        w_st = _remap_time_for_jump_cuts(w_raw_start, body_intervals) + teaser_dur
                                        w_en = _remap_time_for_jump_cuts(w_raw_end, body_intervals) + teaser_dur
                                    else:
                                        w_st = max(0.0, w_raw_start - start) + teaser_dur
                                        w_en = max(0.0, w_raw_end - start) + teaser_dur
                                    if w_en > w_st:
                                        mapped_words.append({**w, "start": w_st, "end": w_en})
                            if mapped_words:
                                item["words"] = mapped_words
                            else:
                                item.pop("words", None)
                        adjusted.append(item)

        clean_hook = hook_text.strip() if has_hook else None
        clean_headline = headline_text.strip() if has_headline else None
        clean_watermark = watermark_text.strip() if has_watermark else None
        clean_cta = resolved_cta.strip() if has_cta else None
        cta_dur = float(getattr(settings, "CTA_DURATION", 3.0))

        if subtitle_style == "karaoke" and adjusted:
            generate_ass_karaoke(adjusted, sub_path, hook_text=clean_hook, headline_text=clean_headline, watermark_text=clean_watermark, total_duration=final_target_duration, middle_align=is_split, cta_text=clean_cta, cta_duration=cta_dur, theme=subtitle_theme)
        elif subtitle_style == "simple" and adjusted:
            generate_ass_simple(adjusted, sub_path, hook_text=clean_hook, headline_text=clean_headline, watermark_text=clean_watermark, total_duration=final_target_duration, middle_align=is_split, cta_text=clean_cta, cta_duration=cta_dur, theme=subtitle_theme)
        elif clean_hook or clean_headline or clean_watermark or clean_cta:
            generate_ass_hook_only(sub_path, hook_text=clean_hook, headline_text=clean_headline, watermark_text=clean_watermark, total_duration=final_target_duration, middle_align=is_split, cta_text=clean_cta, cta_duration=cta_dur, theme=subtitle_theme)
        elif adjusted:
            generate_ass_simple(adjusted, sub_path, headline_text=clean_headline, watermark_text=clean_watermark, total_duration=final_target_duration, middle_align=is_split, cta_text=clean_cta, cta_duration=cta_dur, theme=subtitle_theme)
        else:
            sub_path = None

        if sub_path and sub_path.exists():
            escaped_sub = str(sub_path).replace("\\", "/").replace(":", "\\:")
            sub_filter = f"ass='{escaped_sub}'"

    # 3. Constrói filter_complex conforme o enquadramento escolhido e jump-cuts
    pre_filter = ""
    v_src = "[0:v]"
    a_cut_label = None

    if is_jump_cut:
        # relative intervals devem cobrir todo o escopo de intervals (sem capar em duration original)
        rel_intervals = []
        for s, e in intervals:
            s_rel = max(0.0, s - start)
            e_rel = e - start
            if e_rel > s_rel + 0.05:
                rel_intervals.append((s_rel, e_rel))

        if not rel_intervals:
            is_jump_cut = False
            intervals = [(start, end)]
            final_target_duration = duration

    if is_jump_cut:
        trim_lines = []
        if has_audio:
            for idx, (s_rel, e_rel) in enumerate(rel_intervals):
                trim_lines.append(f"[0:v]trim=start={s_rel:.3f}:end={e_rel:.3f},setpts=PTS-STARTPTS[v{idx}];")
                trim_lines.append(f"[0:a]atrim=start={s_rel:.3f}:end={e_rel:.3f},asetpts=PTS-STARTPTS[a{idx}];")
            concat_inputs = "".join(f"[v{i}][a{i}]" for i in range(len(rel_intervals)))
            trim_lines.append(f"{concat_inputs}concat=n={len(rel_intervals)}:v=1:a=1[v_cut][a_cut];")
            a_cut_label = "[a_cut]"
        else:
            for idx, (s_rel, e_rel) in enumerate(rel_intervals):
                trim_lines.append(f"[0:v]trim=start={s_rel:.3f}:end={e_rel:.3f},setpts=PTS-STARTPTS[v{idx}];")
            concat_inputs = "".join(f"[v{i}]" for i in range(len(rel_intervals)))
            trim_lines.append(f"{concat_inputs}concat=n={len(rel_intervals)}:v=1:a=0[v_cut];")

        pre_filter = "".join(trim_lines)
        v_src = "[v_cut]"

    dynamic_split_filter = None
    if effective_aspect_mode in ("split", "smart_split") and not is_jump_cut:
        try:
            dynamic_split_filter = build_dynamic_split_filter(video_path, start, duration, W, H, v_src=v_src)
        except Exception as e:
            log.warning("video_processor.dynamic_split_failed", error=str(e))
            dynamic_split_filter = None

    if effective_aspect_mode in SPORT_ASPECT_MODES:
        sport_orig_w, sport_orig_h = _probe_dimensions(video_path)
        sport_src = v_src
        sport_lb = detect_letterbox_crop(video_path, start, duration)
        if sport_lb:
            lb_w, lb_h, lb_x, lb_y = sport_lb
            sport_src = f"{v_src}crop={lb_w}:{lb_h}:{lb_x}:{lb_y},"
            sport_orig_w, sport_orig_h = lb_w, lb_h
        sport_points = None
        if effective_aspect_mode == "sport_follow" and not is_jump_cut:
            sport_points = detect_action_track(video_path, start, duration)
        vf_base = pre_filter + build_sport_filter(
            sport_src, effective_aspect_mode, W, H, sport_orig_w, sport_orig_h, sport_points, enhance=True
        )
    elif effective_aspect_mode == "blur":
        bg_filter = (
            f"{v_src}scale=270:480:flags=fast_bilinear:force_original_aspect_ratio=increase,"
            f"crop=270:480,boxblur=10:2,scale={W}:{H}:flags=fast_bilinear[bg];"
        )
        main_filter = (
            f"{v_src}scale={W}:{H}:force_original_aspect_ratio=decrease,setsar=1[main];"
        )
        vf_base = f"{pre_filter}{bg_filter}{main_filter}[bg][main]overlay=(W-w)/2:(H-h)/2[v_base];"
    elif dynamic_split_filter is not None:
        # Modo Opus Clip: Auto-Reframe Dinâmico Corte a Corte (Split em planos abertos, 9:16 vertical em close-ups)
        vf_base = f"{pre_filter}{dynamic_split_filter}"
    elif effective_aspect_mode in ("split", "smart_split") and dual_faces is not None:
        # Modo Podcast / Duas Câmeras Empilhadas Genuíno (Host em cima, Convidado embaixo)
        orig_w, orig_h = _probe_dimensions(video_path)
        split_h = H // 2

        crop_h = orig_h
        crop_w = int(orig_h * (W / split_h))
        if crop_w > orig_w:
            crop_w = orig_w
            crop_h = int(crop_w * (split_h / W))

        # Garante dimensões pares para compatibilidade estrita do codec x264
        crop_w = (crop_w // 2) * 2
        crop_h = (crop_h // 2) * 2

        left_x, right_x = dual_faces

        ideal_c1 = int(left_x * orig_w)
        crop_x1 = max(0, min(orig_w - crop_w, ideal_c1 - (crop_w // 2)))
        crop_x1 = (crop_x1 // 2) * 2

        ideal_c2 = int(right_x * orig_w)
        crop_x2 = max(0, min(orig_w - crop_w, ideal_c2 - (crop_w // 2)))
        crop_x2 = (crop_x2 // 2) * 2

        crop_y = max(0, (orig_h - crop_h) // 2)
        crop_y = (crop_y // 2) * 2

        split_filter = (
            f"{v_src}split=2[v_top_in][v_bot_in];"
            f"[v_top_in]crop={crop_w}:{crop_h}:{crop_x1}:{crop_y},scale={W}:{split_h},setsar=1[top];"
            f"[v_bot_in]crop={crop_w}:{crop_h}:{crop_x2}:{crop_y},scale={W}:{split_h},setsar=1[bottom];"
            f"[top][bottom]vstack=inputs=2,drawbox=x=0:y={split_h - 2}:w={W}:h=4:color=black@0.9:t=fill[v_base];"
        )
        vf_base = f"{pre_filter}{split_filter}"
    elif effective_aspect_mode in ("screen_cam", "split"):
        # Layout Estilo Opus Clip: Tela/Gráfico no Topo (1080x960) + Câmera/Falante na Base (1080x960)
        orig_w, orig_h = _probe_dimensions(video_path)
        split_h = H // 2

        # 1. Detecta layout da apresentação e webcam usando visão computacional
        layout = screencam_layout or detect_screen_and_webcam_layout(video_path, sample_time=start + (duration / 2.0))
        webcam_side = layout.get("webcam_side", "left")
        w_box = layout.get("webcam_box", [130, 0, 870, 333])
        s_box = layout.get("screen_box", [130, 333, 870, 1000])

        # Coordenadas normalizadas 0.0 a 1.0
        w_ymin, w_xmin, w_ymax, w_xmax = [v / 1000.0 for v in w_box]
        s_ymin, s_xmin, s_ymax, s_xmax = [v / 1000.0 for v in s_box]

        # 2. TOPO: O Gráfico / Apresentação (Proporção W : split_h = 9:8)
        # Queremos enquadrar a tela do gráfico sem cortar e sem pegar a webcam
        crop_h_top = orig_h
        crop_w_top = int(orig_h * (W / split_h))
        if crop_w_top > orig_w:
            crop_w_top = orig_w
            crop_h_top = int(crop_w_top * (split_h / W))
        crop_w_top = (crop_w_top // 2) * 2
        crop_h_top = (crop_h_top // 2) * 2

        if webcam_side == "left":
            # Webcam está à esquerda -> o gráfico está à direita!
            crop_x_top = max(0, orig_w - crop_w_top)
        else:
            # Webcam está à direita -> o gráfico está à esquerda!
            crop_x_top = 0
        crop_x_top = (crop_x_top // 2) * 2
        crop_y_top = 0

        # 3. BASE: A Câmera do Falante (Rafael) ampliada e centralizada dentro do box da webcam
        w_center_x = int(((w_xmin + w_xmax) / 2.0) * orig_w)
        w_center_y = int(((w_ymin + w_ymax) / 2.0) * orig_h)
        w_px_width = int((w_xmax - w_xmin) * orig_w)
        w_px_height = int((w_ymax - w_ymin) * orig_h)

        # A largura do recorte da câmera não pode vazar para fora do box da webcam
        max_w = min(orig_w, w_px_width)
        crop_w_bot = int(max_w * 0.82) if max_w < orig_w * 0.5 else int(orig_h * 0.55 * (W / split_h))
        crop_h_bot = int(crop_w_bot * (split_h / W))
        if crop_h_bot > orig_h:
            crop_h_bot = orig_h
            crop_w_bot = int(crop_h_bot * (W / split_h))

        crop_w_bot = (crop_w_bot // 2) * 2
        crop_h_bot = (crop_h_bot // 2) * 2

        w_box_x_min = int(w_xmin * orig_w)
        crop_x_bot = w_box_x_min + max(0, (max_w - crop_w_bot) // 2)
        crop_x_bot = (crop_x_bot // 2) * 2

        crop_y_bot = max(0, min(orig_h - crop_h_bot, w_center_y - (crop_h_bot // 2)))
        crop_y_bot = (crop_y_bot // 2) * 2

        screencam_filter = (
            f"{v_src}split=2[v_top_in][v_bot_in];"
            f"[v_top_in]crop={crop_w_top}:{crop_h_top}:{crop_x_top}:{crop_y_top},scale={W}:{split_h},setsar=1[top];"
            f"[v_bot_in]crop={crop_w_bot}:{crop_h_bot}:{crop_x_bot}:{crop_y_bot},scale={W}:{split_h},setsar=1[bottom];"
            f"[top][bottom]vstack=inputs=2,drawbox=x=0:y={split_h - 2}:w={W}:h=4:color=black@0.9:t=fill[v_base];"
        )
        vf_base = f"{pre_filter}{screencam_filter}"
    else:
        # Preenchimento total 100% com reframe inteligente de rosto (se disponível)
        orig_w, orig_h = _probe_dimensions(video_path)

        # Remove tarja preta embutida (letterbox) antes do reframe
        lb_crop = detect_letterbox_crop(video_path, start, duration)
        if lb_crop:
            lb_w, lb_h, lb_x, lb_y = lb_crop
            v_src = f"{v_src}crop={lb_w}:{lb_h}:{lb_x}:{lb_y},"
            orig_w, orig_h = lb_w, lb_h

        # Se o vídeo de entrada JÁ É vertical 9:16 (ex: 2160x3840 ou 1080x1920), faz downscale direto
        is_already_vertical = orig_h > orig_w and abs((orig_w / orig_h) - (W / H)) < 0.05
        if is_already_vertical:
            scale_crop = f"{v_src}scale={W}:{H},setsar=1"
        else:
            scale_w = int(orig_w * (H / orig_h)) if orig_h > 0 else W
            pan_range = max(0, scale_w - W)

            face_x = None
            if pan_range > 0:
                face_x = detect_speaker_face_x(video_path, start, duration)

            if face_x is not None and pan_range > 0:
                ideal_center = int(face_x * scale_w)
                crop_x = max(0, min(pan_range, ideal_center - (W // 2)))
                scale_crop = f"{v_src}scale={scale_w}:{H},crop={W}:{H}:{crop_x}:0,setsar=1"
            else:
                scale_crop = (
                    f"{v_src}scale={W}:{H}:force_original_aspect_ratio=increase,"
                    f"crop={W}:{H},setsar=1"
                )
        vf_base = f"{pre_filter}{scale_crop}[v_base];"

    # 4. Processamento de áudio (speed_boost e amix com BGM) e inputs adicionais
    bgm_path = None
    campaign_audio_active = False
    campaign_offset = 0.0
    if campaign_audio and Path(campaign_audio).exists():
        bgm_path = Path(campaign_audio)
        campaign_audio_active = True
        if campaign_audio_offset is not None:
            campaign_offset = max(0.0, float(campaign_audio_offset))
        else:
            try:
                import random as _rnd
                track_dur = _probe_duration(bgm_path)
                if track_dur and track_dur > 75.0:
                    campaign_offset = _rnd.uniform(0.0, track_dur - 60.0)
            except Exception:
                campaign_offset = 0.0
    elif enable_bgm:
        from services.audio_manager import get_random_bgm
        bgm_path = get_random_bgm()

    extra_inputs = []
    teaser_input_idx = None
    if valid_teaser:
        t_s, t_e = valid_teaser
        teaser_input_idx = len(extra_inputs) + 1
        extra_inputs.append(["-ss", f"{t_s:.3f}", "-t", f"{teaser_dur:.3f}", "-i", str(video_path)])

    bgm_input_idx = None
    if bgm_path and bgm_path.exists():
        bgm_input_idx = len(extra_inputs) + 1
        if campaign_audio_active and campaign_offset > 0:
            extra_inputs.append(["-stream_loop", "-1", "-ss", f"{campaign_offset:.2f}", "-i", str(bgm_path)])
        else:
            extra_inputs.append(["-stream_loop", "-1", "-i", str(bgm_path)])

    motion_input_idx = None
    if motion_overlay and Path(motion_overlay).exists():
        motion_input_idx = len(extra_inputs) + 1
        extra_inputs.append(["-i", str(motion_overlay)])

    frame_input_idx = None
    if frame_overlay and Path(frame_overlay).exists():
        frame_input_idx = len(extra_inputs) + 1
        extra_inputs.append(["-i", str(frame_overlay)])

    # Se houver teaser invertido (gancho de clímax no segundo zero), costura como input independente
    teaser_line = ""
    v_base_label = "[v_base]"
    a_in_label = a_cut_label if is_jump_cut else "[0:a]"

    if teaser_input_idx is not None:
        if has_audio:
            teaser_line = (
                f"[{teaser_input_idx}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1[vt];"
                f"[{teaser_input_idx}:a]aresample=async=1[at];"
                f"[vt][at][v_base]{a_in_label}concat=n=2:v=1:a=1[v_cat][a_cat];"
            )
            v_base_label = "[v_cat]"
            a_in_label = "[a_cat]"
        else:
            teaser_line = (
                f"[{teaser_input_idx}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1[vt];"
                f"[vt][v_base]concat=n=2:v=1:a=0[v_cat];"
            )
            v_base_label = "[v_cat]"

    # Aplica espelhamento horizontal (hflip) se solicitado, ANTES das legendas
    if horizontal_flip:
        flip_line = f"{v_base_label}hflip[v_flipped];"
        v_target = "[v_flipped]"
    else:
        flip_line = ""
        v_target = v_base_label

    # Aplica punch-in dinâmico (zoom 108% alternado a cada 4s) para quebra de padrão visual
    # Ativo apenas nos modos 'fill' e 'blur' (preserva layouts compostos como screen_cam e split)
    # Normaliza primeiro para fps=30 para impedir que vídeos de 60fps entrem em slow-motion no zoompan
    punch_line = ""
    if punch_in and effective_aspect_mode in ("fill", "blur"):
        punch_line = (
            f"{v_target}fps=30,zoompan=z='if(between(mod(time,4),2,4),1.08,1.0)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps=30[v_punched];"
        )
        v_target = "[v_punched]"

    # Aplica overlay de motion gráfico (tarja) se presente (ex: AchismosTV 16s ou Sicoob 10s, ambos 1080x238).
    # A tarja original é 1080x238 sobre canvas 1080x1920 (y=1580). Escala proporcional ao canvas real
    # e exibe uma única vez a partir de t=1s até 1s + duração do motion.
    if motion_input_idx is not None:
        motion_w = int(W)
        motion_y = int(round(H * 1580 / 1920))
        motion_dur = _probe_duration(Path(motion_overlay)) or 10.0
        motion_end = round(1.0 + motion_dur, 2)
        motion_line = (
            f"[{motion_input_idx}:v]scale={motion_w}:-2,setpts=PTS-STARTPTS+1/TB[mot];"
            f"{v_target}[mot]overlay=0:{motion_y}:eof_action=pass:enable='between(t,1,{motion_end})'[v_motion];"
        )
        v_target = "[v_motion]"
    else:
        motion_line = ""

    # Aplica overlay PNG de template com canal alpha real (ex: LukAI Cortes 1080x1920)
    if frame_input_idx is not None:
        frame_line = (
            f"[{frame_input_idx}:v]scale={W}:{H},format=rgba[tpl];"
            f"{v_target}[tpl]overlay=0:0:format=auto[v_tpl];"
        )
        v_target = "[v_tpl]"
    else:
        frame_line = ""

    if sub_filter:
        sub_line = f"{v_target}{sub_filter}[v_framed]"
    else:
        sub_line = f"{v_target}null[v_framed]"

    vf_core = f"{vf_base}{teaser_line}{flip_line}{punch_line}{motion_line}{frame_line}{sub_line}"

    # Aplica speed_boost de vídeo
    speed_factor = max(1.0, min(1.25, float(speed_boost))) if speed_boost else 1.0
    if abs(speed_factor - 1.0) > 0.005:
        vf_full = f"{vf_core};[v_framed]setpts=PTS/{speed_factor:.4f}[outv]"
    else:
        vf_full = f"{vf_core};[v_framed]null[outv]"

    filter_chains = [vf_full]
    a_out_label = None

    if has_audio:
        a_in = a_in_label
        if abs(speed_factor - 1.0) > 0.005:
            filter_chains.append(f"{a_in}atempo={speed_factor:.4f}[maina]")
        else:
            filter_chains.append(f"{a_in}aresample=async=1[maina]")

        if bgm_input_idx is not None and campaign_audio_active:
            # amix divide por 2: compensa dobrando o volume; alimiter evita clipping
            orig_vol = max(0.0, min(1.0, float(original_audio_volume))) * 2.0
            camp_vol = max(0.1, min(1.5, float(campaign_audio_volume))) * 2.0
            filter_chains.append(f"[maina]volume={orig_vol:.3f}[maina_v]")
            filter_chains.append(f"[{bgm_input_idx}:a]volume={camp_vol:.3f}[bgma]")
            filter_chains.append("[maina_v][bgma]amix=inputs=2:duration=first:dropout_transition=0,alimiter=limit=0.95[outa]")
            a_out_label = "[outa]"
        elif bgm_input_idx is not None:
            bgm_vol = max(0.01, min(0.35, float(bgm_volume)))
            filter_chains.append(f"[{bgm_input_idx}:a]volume={bgm_vol:.3f}[bgma]")
            filter_chains.append(f"[maina][bgma]amix=inputs=2:duration=first:dropout_transition=2[outa]")
            a_out_label = "[outa]"
        else:
            filter_chains.append(f"[maina]anull[outa]")
            a_out_label = "[outa]"
    elif bgm_input_idx is not None:
        if campaign_audio_active:
            bgm_vol = max(0.1, min(1.5, float(campaign_audio_volume)))
        else:
            bgm_vol = max(0.01, min(0.35, float(bgm_volume)))
        filter_chains.append(f"[{bgm_input_idx}:a]volume={bgm_vol:.3f}[outa]")
        a_out_label = "[outa]"

    final_filter_complex = ";".join(filter_chains)

    # 5. Execução do FFmpeg
    output_duration = final_target_duration / speed_factor
    enc_preset = getattr(settings, "FFMPEG_PRESET", "veryfast")
    enc_threads = str(getattr(settings, "FFMPEG_THREADS", 2))

    cmd = [
        "ffmpeg", "-y",
        "-threads", enc_threads,
        "-ss", str(start),
        "-i", str(video_path),
    ]

    for inp in extra_inputs:
        cmd.extend(inp)

    cmd.extend([
        "-filter_complex", final_filter_complex,
        "-map", "[outv]",
    ])

    if a_out_label:
        cmd.extend(["-map", a_out_label, "-c:a", "aac", "-b:a", "128k"])
    else:
        cmd.append("-an")

    cmd.extend([
        "-t", f"{output_duration:.3f}",
        "-c:v", "libx264",
        "-preset", enc_preset,
        "-crf", "22",
        "-maxrate", "7.5M",
        "-bufsize", "15M",
        "-movflags", "+faststart",
        str(out),
    ])

    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        err_msg = e.stderr.decode("utf-8", errors="replace") if e.stderr else str(e)
        # Se falhou com jump cut (ex: vídeo sem trilha de áudio), tenta fallback contínuo
        if is_jump_cut:
            log.warning("video_processor.jump_cut_fallback", error=err_msg[-400:])
            return cut_and_convert_to_vertical(
                video_path, start, end, output_path,
                segments=segments, subtitle_style=subtitle_style,
                aspect_mode=aspect_mode, hook_text=hook_text,
                headline_text=headline_text, jump_cut=False,
                enable_bgm=enable_bgm, bgm_volume=bgm_volume,
                campaign_audio=campaign_audio,
                campaign_audio_offset=campaign_audio_offset,
                campaign_audio_volume=campaign_audio_volume,
                original_audio_volume=original_audio_volume,
                speed_boost=speed_boost, horizontal_flip=horizontal_flip,
                watermark_text=watermark_text,
                cta_text=cta_text,
                motion_overlay=motion_overlay,
                teaser_interval=teaser_interval,
                punch_in=punch_in,
                subtitle_theme=subtitle_theme,
                frame_overlay=frame_overlay,
            )
        raise RuntimeError(f"FFmpeg falhou ao processar vídeo: {err_msg[-500:]}")
    return out


def _detect_scenes_in_window(video_path: Path, min_cut: float, max_cut: float) -> list[float]:
    """Detecta cortes de cena na janela temporal via PySceneDetect ou FFmpeg scene filter."""
    if not video_path or not video_path.exists() or (max_cut - min_cut) <= 0.2:
        return []

    # 1. PySceneDetect
    try:
        from scenedetect import detect, ContentDetector
        scenes = detect(str(video_path), ContentDetector(threshold=27.0), start_time=min_cut, end_time=max_cut)
        cuts = [s[0].get_seconds() for s in scenes if min_cut <= s[0].get_seconds() <= max_cut]
        if cuts:
            return cuts
    except Exception:
        pass

    # 2. Fallback via FFmpeg scene filter (rápido, ~0.2s)
    try:
        cmd = [
            "ffmpeg", "-v", "quiet",
            "-ss", str(min_cut), "-to", str(max_cut),
            "-i", str(video_path),
            "-filter_complex", "select='gt(scene,0.30)',metadata=print:file=-",
            "-f", "null", "-",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        found = []
        for line in res.stdout.splitlines():
            if "pts_time:" in line:
                val = float(line.split("pts_time:")[1].strip())
                found.append(round(min_cut + val, 2))
        return found
    except Exception:
        return []


def _find_best_cut_point(
    target_end: float,
    segments: list[dict] | None,
    total_duration: float,
    window_back: float = 6.0,
    window_forward: float = 8.0,
    video_path: Path | None = None,
    distance_penalty: float = 0.35,
) -> float:
    """
    Encontra o ponto de corte ideal próximo a target_end baseado no fim de falas (VAD/Whisper),
    continuidade gramatical e cortes de cena (PySceneDetect/FFmpeg).
    Garante contexto sem cortar palavras ou pensamentos no meio.
    """
    if not segments:
        return min(target_end, total_duration)

    min_cut = max(0.0, target_end - window_back)
    max_cut = min(total_duration, target_end + window_forward)

    # Detecção de cortes de cena na janela
    scene_cuts = _detect_scenes_in_window(video_path, min_cut, max_cut) if video_path else []

    candidates = []
    for i, s in enumerate(segments):
        s_end = float(s.get("end", 0.0))
        if min_cut <= s_end <= max_cut:
            text = (s.get("text") or "").strip()
            score = 0.0
            has_strong_punct = text.endswith((".", "!", "?", "…"))

            # Pontuação forte (fim de frase completo)
            if has_strong_punct:
                score += 9.0
            elif text.endswith((",", ";", ":", "-")):
                score += 1.5
            else:
                # Frase sem pontuação final (possível continuação direta de pensamento)
                score -= 2.5

            # Pausa de silêncio / VAD e continuidade gramatical após o segmento
            silence = 0.0
            if i + 1 < len(segments):
                next_seg = segments[i + 1]
                next_start = float(next_seg.get("start", s_end))
                next_text = (next_seg.get("text") or "").strip()
                silence = max(0.0, next_start - s_end)

                if silence >= 0.8:
                    score += 7.0
                elif silence >= 0.5:
                    score += 5.0
                elif silence >= 0.25:
                    score += 2.5
                elif silence < 0.15:
                    score -= 4.5

                # Penalidade severa se o próximo segmento continua diretamente a mesma frase
                if not has_strong_punct and (silence < 0.3 or (next_text and next_text[0].islower())):
                    score -= 8.0
            else:
                # Último segmento do vídeo: fim natural
                score += 6.0

            # Bônus se houver corte de cena próximo à pausa de fala (transição de vídeo perfeita)
            for sc in scene_cuts:
                if abs(sc - s_end) <= 0.45:
                    score += 4.0
                    break

            # Penalidade moderada pela distância do tempo alvo para priorizar conclusão da fala
            diff = abs(s_end - target_end)
            score -= (diff * distance_penalty)

            # Adiciona pequeno respiro natural de áudio (lead-out) após a última palavra
            safe_cut = min(total_duration, s_end + (0.25 if silence >= 0.3 else min(0.15, silence / 2.0)))
            candidates.append((score, safe_cut, s_end))

    # Cortes de cena só são considerados se caírem fora de qualquer fala ativa (silêncio)
    for sc in scene_cuts:
        in_speech = any(float(s.get("start", 0.0)) - 0.15 <= sc <= float(s.get("end", 0.0)) + 0.15 for s in segments)
        if not in_speech:
            diff = abs(sc - target_end)
            candidates.append((2.0 - (diff * distance_penalty), sc, sc))

    if candidates:
        candidates.sort(key=lambda c: c[0], reverse=True)
        return round(candidates[0][1], 2)

    return min(target_end, total_duration)


_PT_STOPWORDS = {
    "para", "como", "mais", "muito", "isso", "esse", "essa", "este", "esta", "aqui",
    "entao", "então", "porque", "porquê", "quando", "onde", "quem", "qual", "quais",
    "tudo", "todo", "toda", "todos", "todas", "pode", "fazer", "feito", "sendo",
    "sobre", "entre", "ainda", "tambem", "também", "mesmo", "mesma", "voce", "você",
    "voces", "vocês", "gente", "agora", "depois", "antes", "sempre", "nunca", "nada",
    "coisa", "coisas", "forma", "jeito", "lado", "vezes", "cara", "olha", "tipo",
    "assim", "disso", "desse", "dessa", "nesse", "nessa", "pelo", "pela", "pelos",
    "pelas", "numa", "numas", "unos", "umas", "estava", "estou", "estar", "tinha",
    "tenho", "ter", "vai", "vamos", "foram", "foi", "era", "sao", "são", "tem",
}


def _extract_keywords(text: str) -> set[str]:
    words = re.findall(r"[a-zA-ZÀ-ÿ]{4,}", (text or "").lower())
    return {w for w in words if w not in _PT_STOPWORDS}


def _find_best_start_point(
    target_start: float,
    segments: list[dict] | None,
    total_duration: float,
    window_back: float = 4.0,
    window_forward: float = 4.0,
) -> float:
    """Alinha o início do corte ao começo de uma frase/ideia para não cortar a primeira palavra."""
    if not segments:
        return max(0.0, min(target_start, total_duration))

    min_s = max(0.0, target_start - window_back)
    max_s = min(total_duration, target_start + window_forward)

    # Verifica se target_start cai dentro de um segmento ativo
    for idx, seg in enumerate(segments):
        s_start = float(seg.get("start", 0.0))
        s_end = float(seg.get("end", 0.0))
        if s_start <= target_start < s_end:
            # Se já está bem no começo do segmento, mantém
            if (target_start - s_start) <= 0.35:
                return max(0.0, round(s_start - 0.12, 2))
            # Tenta recuar para o início do segmento ou frase se estiver na janela
            chosen_idx = idx
            while chosen_idx > 0:
                prev_seg = segments[chosen_idx - 1]
                prev_text = (prev_seg.get("text") or "").strip()
                prev_end = float(prev_seg.get("end", 0.0))
                curr_start = float(segments[chosen_idx].get("start", 0.0))
                curr_text = (segments[chosen_idx].get("text") or "").strip()
                gap = curr_start - prev_end
                # Para se há pausa clara ou pontuação final no segmento anterior
                if prev_text.endswith((".", "!", "?", "…")) or gap >= 0.45:
                    break
                if prev_seg.get("start", 0.0) >= min_s and (curr_text and curr_text[0].islower() or gap < 0.25):
                    chosen_idx -= 1
                else:
                    break
            cand = float(segments[chosen_idx].get("start", target_start))
            if cand >= min_s:
                return max(0.0, round(cand - 0.12, 2))
            break

    # Se target_start caiu em silêncio antes de uma fala, avança para o início da próxima fala na janela
    for seg in segments:
        s_start = float(seg.get("start", 0.0))
        if target_start <= s_start <= max_s:
            return max(0.0, round(s_start - 0.12, 2))

    return max(0.0, round(target_start, 2))


def _trim_topic_drift(
    start: float,
    end: float,
    segments: list[dict] | None,
    soft_min: float,
) -> tuple[float, bool]:
    """
    Detecta mudança brusca de tema na cauda do clipe (após soft_min) e encurta
    no último fechamento coerente de pensamento para não ir além do assunto.
    """
    if not segments or (end - start) < (soft_min + 8.0):
        return end, False

    clip_segs = [s for s in segments if float(s.get("end", 0.0)) > start and float(s.get("start", 0.0)) < end]
    if len(clip_segs) < 5:
        return end, False

    # Procura um ponto de ruptura após soft_min com pausa longa e vocabulário desconexo até o fim
    for i in range(1, len(clip_segs) - 1):
        seg = clip_segs[i]
        seg_end = float(seg.get("end", 0.0))
        if (seg_end - start) < soft_min:
            continue
        text = (seg.get("text") or "").strip()
        if not text.endswith((".", "!", "?", "…")):
            continue
        next_start = float(clip_segs[i + 1].get("start", seg_end))
        silence = next_start - seg_end
        if silence < 0.75:
            continue

        core_kw = _extract_keywords(" ".join((s.get("text") or "") for s in clip_segs[:i + 1]))
        if len(core_kw) < 4:
            continue

        tail_segs = clip_segs[i + 1:]
        tail_kw = _extract_keywords(" ".join((s.get("text") or "") for s in tail_segs))
        if len(tail_segs) >= 2 and len(tail_kw) >= 3 and len(core_kw & tail_kw) == 0:
            return round(min(end, seg_end + 0.2), 2), True

    return end, False


def refine_clip_bounds(
    start: float,
    end: float,
    segments: list[dict] | None,
    total_duration: float,
    target_duration: float = 72.0,
    soft_min: float | None = None,
    soft_max: float | None = None,
    hard_max: float | None = None,
    video_path: Path | None = None,
) -> tuple[float, float, str]:
    """
    Ajusta início e fim do corte pela transcrição/cena para evitar cortar no meio
    do pensamento final ou estender além do tema, respeitando o teto de 180s (Shorts).
    """
    h_min = float(getattr(settings, "CLIP_HARD_MIN_SEC", 20.0))
    h_max = float(hard_max if hard_max is not None else getattr(settings, "CLIP_HARD_MAX_SEC", 180.0))
    min_ratio = float(getattr(settings, "CLIP_MIN_RATIO", 0.5))
    max_ratio = float(getattr(settings, "CLIP_MAX_RATIO", 1.35))

    s_min = max(h_min, float(soft_min if soft_min is not None else target_duration * min_ratio))
    s_max = min(h_max, float(soft_max if soft_max is not None else max(target_duration, target_duration * max_ratio)))
    s_max = max(s_min, s_max)

    orig_s = max(0.0, float(start))
    orig_e = min(total_duration, float(end))
    if orig_e <= orig_s + 3.0:
        return round(orig_s, 2), round(orig_e, 2), "invalid_short"

    if not getattr(settings, "CLIP_ADAPTIVE_ENABLED", True) or not segments:
        capped_e = min(orig_e, orig_s + h_max, total_duration)
        return round(orig_s, 2), round(capped_e, 2), "passthrough"

    # 1. Alinha início à borda da frase
    new_s = _find_best_start_point(orig_s, segments, total_duration, window_back=4.0, window_forward=3.0)
    if orig_e - new_s > h_max:
        new_s = orig_s

    # 2. Define janela ampla para o fim: pode encurtar até s_min ou estender até s_max
    back_cfg = float(getattr(settings, "CLIP_END_BACK_SEC", 12.0))
    fwd_cfg = float(getattr(settings, "CLIP_END_EXTEND_SEC", 20.0))
    curr_dur = orig_e - new_s
    win_back = min(back_cfg, max(3.0, curr_dur - s_min))
    win_fwd = min(fwd_cfg, max(0.0, (new_s + s_max) - orig_e))

    new_e = _find_best_cut_point(
        orig_e,
        segments,
        total_duration,
        window_back=win_back,
        window_forward=win_fwd,
        video_path=video_path,
        distance_penalty=0.25,
    )

    reason = "thought_end_snap"

    # 3. Se passou do teto permitido, puxa para o melhor corte dentro de [s_min, s_max]
    if (new_e - new_s) > s_max:
        cap_target = min(total_duration, new_s + s_max)
        new_e = _find_best_cut_point(
            cap_target,
            segments,
            total_duration,
            window_back=min(15.0, max(4.0, s_max - s_min)),
            window_forward=0.0,
            video_path=video_path,
            distance_penalty=0.2,
        )
        new_e = min(new_e, new_s + s_max, total_duration)
        reason = "capped_soft_max"

    # 4. Se o tema derivou na cauda, encurta antes da mudança de assunto
    trimmed_e, did_trim = _trim_topic_drift(new_s, new_e, segments, s_min)
    if did_trim:
        new_e = trimmed_e
        reason = "trimmed_topic_drift"

    # 5. Garante limites rígidos finais (nunca > 180s nem <= new_s)
    new_e = min(total_duration, new_e, new_s + h_max)
    if new_e <= new_s + 3.0:
        new_s, new_e = orig_s, min(total_duration, orig_e, orig_s + h_max)
        reason = "fallback_original"

    return round(new_s, 2), round(new_e, 2), reason


def plan_part_intervals(
    total_duration: float,
    part_duration: int = 60,
    segments: list[dict] | None = None,
    max_parts: int | None = None,
    video_path: Path | None = None,
) -> list[tuple[float, float, int]]:
    """
    Calcula os intervalos (start, end, part_index) de corte.
    Aplica snapping inteligente de bordas próximo a pausas/pontuação e cortes de cena.
    """
    intervals = []
    start = 0.0
    idx = 1

    adaptive = getattr(settings, "CLIP_ADAPTIVE_ENABLED", True)
    hard_max = float(getattr(settings, "CLIP_HARD_MAX_SEC", 180.0))
    win_back = min(15.0, max(6.0, part_duration * 0.25)) if adaptive else 6.0
    win_fwd = min(22.0, max(8.0, part_duration * 0.30)) if adaptive else 8.0

    while start < total_duration:
        if max_parts is not None and max_parts > 0 and idx > max_parts:
            break

        target_end = start + part_duration
        if target_end >= total_duration and (total_duration - start) <= hard_max:
            end = total_duration
        else:
            max_allowed_end = min(total_duration, start + hard_max)
            capped_fwd = min(win_fwd, max(0.0, max_allowed_end - target_end))
            end = _find_best_cut_point(
                min(target_end, max_allowed_end),
                segments,
                max_allowed_end,
                window_back=win_back,
                window_forward=capped_fwd,
                video_path=video_path,
                distance_penalty=0.25 if adaptive else 1.0,
            )
            # Se a sobra final for ínfima (< 8s) e couber no teto de 180s, absorve na última parte
            if (total_duration - end) < 8.0 and (total_duration - start) <= hard_max:
                end = total_duration

        if end <= start:
            end = min(start + part_duration, total_duration, start + hard_max)

        intervals.append((round(start, 2), round(end, 2), idx))
        start = end
        idx += 1

    return intervals


def split_into_parts(
    video_path: Path,
    job_id: str,
    part_duration: int = 60,
    segments: list[dict] | None = None,
    subtitle_style: str = "none",
    aspect_mode: str = "fill",
    hook_text: str | None = None,
    hook_texts: list[str] | None = None,
    headline_text: str | None = None,
    headline_texts: list[str] | None = None,
    enable_bgm: bool = True,
    bgm_volume: float = 0.08,
    speed_boost: float = 1.03,
    horizontal_flip: bool = False,
    watermark_text: str | None = None,
    max_parts: int | None = None,
    jump_cut: bool = True,
    cta_text: str | None = None,
    motion_overlay: str | None = None,
    punch_in: bool = True,
    subtitle_theme: str | None = None,
    campaign_audio: str | None = None,
    niche_preset: str | None = None,
    frame_overlay: str | None = None,
) -> list[Path]:
    """Divide o vídeo em partes com corte inteligente nas falas e converte cada uma para 9:16."""
    total = _probe_duration(video_path)
    # Pré-detecta letterbox do vídeo uma única vez para reaproveitar em todas as partes
    detect_letterbox_crop(video_path, 0.0, min(total, 60.0))
    intervals = plan_part_intervals(total, part_duration, segments, max_parts, video_path=video_path)
    outputs = []

    for start, end, idx in intervals:
        out = OUT / f"{job_id}_part{idx:03d}.mp4"

        # Filtra segmentos Whisper relevantes para esta parte (ou sincroniza letra oficial da campanha)
        part_segs = None
        part_camp_offset = None
        if niche_preset and "rafa_junior" in niche_preset.lower():
            from services.audio_manager import (
                build_synced_lyrics_segments,
                detect_campaign_audio_offset,
                pick_campaign_vocal_offset,
            )
            p_dur = max(1.0, end - start)
            if campaign_audio:
                part_camp_offset = pick_campaign_vocal_offset(niche_preset, p_dur)
                part_segs = build_synced_lyrics_segments(niche_preset, part_camp_offset, start, p_dur)
            else:
                det_off, _ = detect_campaign_audio_offset(video_path, niche_preset, clip_start=start, clip_duration=p_dur)
                if det_off is not None:
                    part_segs = build_synced_lyrics_segments(niche_preset, det_off, start, p_dur)
        if part_segs is None and segments:
            part_segs = [s for s in segments if s["end"] > start and s["start"] < end]

        if hook_texts and (idx - 1) < len(hook_texts) and hook_texts[idx - 1] is not None:
            part_hook = hook_texts[idx - 1] if hook_texts[idx - 1] is not False else None
        elif hook_text is False:
            part_hook = None
        else:
            part_hook = hook_text or f"PARTE {idx} 🔥"

        # Headline text persistente por parte ou global
        if headline_texts and (idx - 1) < len(headline_texts) and headline_texts[idx - 1]:
            part_headline = headline_texts[idx - 1]
        else:
            part_headline = headline_text

        cut_and_convert_to_vertical(
            video_path, start, end, str(out),
            segments=part_segs,
            subtitle_style=subtitle_style,
            aspect_mode=aspect_mode,
            hook_text=part_hook,
            headline_text=part_headline,
            jump_cut=jump_cut,
            enable_bgm=enable_bgm,
            bgm_volume=bgm_volume,
            speed_boost=speed_boost,
            horizontal_flip=horizontal_flip,
            watermark_text=watermark_text,
            cta_text=cta_text,
            motion_overlay=motion_overlay,
            punch_in=punch_in,
            subtitle_theme=subtitle_theme,
            campaign_audio=campaign_audio,
            campaign_audio_offset=part_camp_offset,
            frame_overlay=frame_overlay,
        )
        outputs.append(out)

    return outputs


def apply_frame_overlay_and_subs(
    base_video_path: Path,
    frame_overlay: str,
    output_path: Path,
    sub_path: Path | None = None,
) -> Path:
    """
    Compõe um template PNG RGBA (1080x1920) e opcionalmente legendas ASS sobre um corte base já renderizado.
    Permite gerar variantes por plataforma (YouTube, Instagram, TikTok) sem reprocessar face-tracking/BGM.
    """
    tpl = Path(frame_overlay)
    if not tpl.exists():
        raise FileNotFoundError(f"Template PNG não encontrado: {frame_overlay}")

    W, H = get_render_dimensions()
    enc_preset = getattr(settings, "FFMPEG_PRESET", "veryfast")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fc = f"[1:v]scale={W}:{H},format=rgba[tpl];[0:v][tpl]overlay=0:0:format=auto[v_tpl]"
    if sub_path and sub_path.exists():
        escaped_sub = str(sub_path).replace("\\", "/").replace(":", "\\:")
        fc += f";[v_tpl]subtitles='{escaped_sub}'[outv]"
    else:
        fc += ";[v_tpl]null[outv]"

    has_audio = _probe_has_audio(base_video_path)
    cmd = [
        "ffmpeg", "-y",
        "-i", str(base_video_path),
        "-i", str(tpl),
        "-filter_complex", fc,
        "-map", "[outv]",
    ]
    if has_audio:
        cmd.extend(["-map", "0:a", "-c:a", "copy"])
    else:
        cmd.append("-an")
    cmd.extend([
        "-c:v", "libx264",
        "-preset", enc_preset,
        "-crf", "22",
        "-maxrate", "7.5M",
        "-bufsize", "15M",
        "-movflags", "+faststart",
        str(output_path),
    ])
    subprocess.run(cmd, check=True, capture_output=True)
    return output_path

