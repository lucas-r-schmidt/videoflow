"""
Gerenciador de áudio, BGM (Background Music) e detecção de riscos sonoros.
- Provê biblioteca de trilhas sonoras royalty-free (ambient, lo-fi, suspense)
- Gera automaticamente loops harmônicos sintéticos se nenhuma faixa for fornecida
- Detecta tags de música do Whisper para evitar trechos com copyright
"""

import os
import re
import random
import subprocess
import logging
from pathlib import Path

try:
    import structlog
    logger = structlog.get_logger("audio_manager")
except ImportError:
    logger = logging.getLogger("audio_manager")

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets" / "bgm"


def ensure_bgm_library() -> list[Path]:
    """
    Garante a existência do diretório assets/bgm e de ao menos 3 faixas livres de royalties.
    Caso o diretório esteja vazio, sintetiza faixas harmônicas estéreis via FFmpeg.
    """
    try:
        ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        logger.warning("audio_manager.mkdir_failed", path=str(ASSETS_DIR), error=str(e))

    existing = list(ASSETS_DIR.glob("*.mp3")) + list(ASSETS_DIR.glob("*.wav")) if ASSETS_DIR.exists() else []
    if existing:
        return existing

    # Sintetiza loops neutros de ambientação caso não haja MP3s carregados
    default_tracks = [
        ("lofi_ambient.mp3", "sine=frequency=130:duration=40[b1]; sine=frequency=196:duration=40[b2]; sine=frequency=261.6:duration=40[b3]; [b1][b2][b3]amix=inputs=3,volume=0.25,lowpass=f=450"),
        ("tension_subtle.mp3", "sine=frequency=82.4:duration=40[b1]; sine=frequency=123.5:duration=40[b2]; [b1][b2]amix=inputs=2,volume=0.22,lowpass=f=350"),
        ("focus_drift.mp3", "sine=frequency=146.8:duration=40[b1]; sine=frequency=220:duration=40[b2]; sine=frequency=293.7:duration=40[b3]; [b1][b2][b3]amix=inputs=3,volume=0.25,lowpass=f=500"),
    ]

    created = []
    for filename, synth_filter in default_tracks:
        out_file = ASSETS_DIR / filename
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi",
            "-i", synth_filter,
            "-c:a", "libmp3lame",
            "-b:a", "128k",
            str(out_file),
        ]
        try:
            subprocess.run(cmd, capture_output=True, check=True)
            created.append(out_file)
            logger.info("audio_manager.bgm_synth_created", file=str(out_file))
        except Exception as e:
            logger.warning("audio_manager.bgm_synth_failed", file=filename, error=str(e))

    return created or list(ASSETS_DIR.glob("*.mp3"))


def get_random_bgm() -> Path | None:
    """Retorna uma faixa BGM aleatória da biblioteca."""
    tracks = ensure_bgm_library()
    if not tracks:
        return None
    return random.choice(tracks)


CAMPAIGN_AUDIO_DIR = BASE_DIR / "assets" / "campaign"
CAMPAIGN_LYRICS_DIR = BASE_DIR / "assets" / "lyrics"
CAMPAIGN_AUDIO_FILES = {
    "rafa_junior": CAMPAIGN_AUDIO_DIR / "rafa_junior" / "a_sua_vez_passou.wav",
}
CAMPAIGN_LYRICS_FILES = {
    "rafa_junior": CAMPAIGN_LYRICS_DIR / "rafa_junior_a_sua_vez_passou.json",
}
_SPECTRAL_REF_CACHE: dict[str, "object"] = {}


def get_campaign_audio(niche_preset: str | None) -> Path | None:
    """Retorna a faixa oficial obrigatória da campanha (ex: Rafa & Junior) se existir."""
    n = (niche_preset or "").lower()
    for key, path in CAMPAIGN_AUDIO_FILES.items():
        if key in n:
            if path.exists():
                return path
            logger.warning("audio_manager.campaign_audio_missing", preset=key, path=str(path))
            return None
    return None


def load_campaign_lyrics(niche_preset: str | None) -> dict | None:
    """Carrega o mapa JSON curado de letra e timestamps palavra por palavra da campanha."""
    import json
    n = (niche_preset or "").lower()
    for key, path in CAMPAIGN_LYRICS_FILES.items():
        if key in n and path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:
                logger.warning("audio_manager.lyrics_load_failed", preset=key, error=str(exc))
    return None


def pick_campaign_vocal_offset(niche_preset: str | None, clip_duration: float) -> float:
    """
    Sorteia um ponto de entrada na música oficial que caia exatamente no início de um verso cantado
    (evitando intervalos instrumentais vazios) e cubra o máximo de vocais durante o corte.
    """
    data = load_campaign_lyrics(niche_preset)
    if not data or not data.get("segments"):
        return 0.0
    segs = data["segments"]
    track_dur = float(data.get("duration", 150.48))
    dur = max(15.0, float(clip_duration))

    candidates: list[float] = []
    for s in segs:
        st = max(0.0, float(s["start"]) - 0.35)
        if st + min(dur, 25.0) > track_dur - 2.0:
            continue
        # Exige boa densidade de palavras cantadas nos primeiros 15s do corte
        win_end = st + min(dur, 18.0)
        vocal_words = sum(
            len(x.get("words", []))
            for x in segs
            if float(x["end"]) > st and float(x["start"]) < win_end
        )
        if vocal_words >= 12:
            candidates.append(round(st, 2))

    if not candidates:
        return 0.0
    return random.choice(candidates)


def build_synced_lyrics_segments(
    niche_preset: str | None,
    track_offset: float,
    clip_start: float,
    clip_duration: float,
) -> list[dict]:
    """
    Projeta os segmentos e palavras da letra oficial para a linha do tempo do vídeo [clip_start, clip_start + clip_duration],
    suportando loop contínuo (-stream_loop -1) caso o corte ultrapasse o final da faixa.
    """
    data = load_campaign_lyrics(niche_preset)
    if not data or not data.get("segments"):
        return []
    raw_segs = data["segments"]
    track_dur = max(1.0, float(data.get("duration", 150.48)))
    dur = max(1.0, float(clip_duration))
    offset = float(track_offset) % track_dur

    max_loops = int((offset + dur) // track_dur) + 2
    projected: list[dict] = []

    for loop_idx in range(max_loops):
        shift = (loop_idx * track_dur) - offset
        for s in raw_segs:
            rel_s = float(s["start"]) + shift
            rel_e = float(s["end"]) + shift
            if rel_e <= 0.05 or rel_s >= dur - 0.05:
                continue
            words_out = []
            for w in s.get("words", []):
                ws = float(w["start"]) + shift
                we = float(w["end"]) + shift
                if we <= 0.02 or ws >= dur - 0.02:
                    continue
                ws_clamped = max(0.0, ws)
                we_clamped = min(dur, we)
                if we_clamped > ws_clamped + 0.02:
                    words_out.append({
                        "word": w["word"],
                        "start": round(clip_start + ws_clamped, 3),
                        "end": round(clip_start + we_clamped, 3),
                    })
            if not words_out:
                continue
            projected.append({
                "start": words_out[0]["start"],
                "end": words_out[-1]["end"],
                "text": " ".join(x["word"] for x in words_out),
                "words": words_out,
            })

    projected.sort(key=lambda x: x["start"])
    return projected


def _compute_log_spectral_bands(media_path: Path, start: float = 0.0, duration: float | None = None):
    """Extrai matriz leve de 8 bandas log-espectrais (200Hz–4kHz, 50 fps) via FFmpeg + NumPy."""
    import numpy as np
    cmd = ["ffmpeg", "-v", "error"]
    if start > 0:
        cmd.extend(["-ss", f"{start:.3f}"])
    if duration is not None and duration > 0:
        cmd.extend(["-t", f"{duration:.3f}"])
    cmd.extend(["-i", str(media_path), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"])
    raw = subprocess.check_output(cmd, timeout=30)
    x = np.frombuffer(raw, dtype=np.float32)
    if len(x) < 1600:
        return None
    win = np.hanning(640).astype(np.float32)
    hop = 320  # 20ms (50 Hz)
    n_frames = (len(x) - 640) // hop
    if n_frames < 20:
        return None
    strides = (x.strides[0] * hop, x.strides[0])
    frames = np.lib.stride_tricks.as_strided(x, shape=(n_frames, 640), strides=strides)
    spec = np.abs(np.fft.rfft(frames * win, axis=1)) ** 2
    bins = (8, 12, 18, 26, 38, 56, 84, 124, 160)
    bands = np.stack([np.log1p(np.mean(spec[:, bins[j]:bins[j + 1]], axis=1) * 1e4) for j in range(len(bins) - 1)], axis=1)
    bands -= np.mean(bands, axis=0, keepdims=True)
    return bands.astype(np.float32)


def detect_campaign_audio_offset(
    video_path: Path,
    niche_preset: str | None,
    clip_start: float = 0.0,
    clip_duration: float | None = None,
    min_confidence: float = 0.42,
) -> tuple[float | None, float]:
    """
    Para vídeos que JÁ vêm com a música oficial embutida (ex: pasta 'JÁ COM ÁUDIO' do Drive),
    encontra via correlação espectral em qual segundo exato da faixa oficial o vídeo começa.
    Retorna (offset_segundos | None, confianca).
    """
    import numpy as np
    ref_audio = get_campaign_audio(niche_preset)
    if not ref_audio or not Path(video_path).exists():
        return None, 0.0

    cache_key = str(ref_audio)
    try:
        ref_feat = _SPECTRAL_REF_CACHE.get(cache_key)
        if ref_feat is None:
            ref_feat = _compute_log_spectral_bands(ref_audio)
            if ref_feat is None:
                return None, 0.0
            _SPECTRAL_REF_CACHE[cache_key] = ref_feat

        probe_dur = min(float(clip_duration), 35.0) if clip_duration else 35.0
        qry_feat = _compute_log_spectral_bands(Path(video_path), start=clip_start, duration=probe_dur)
        if qry_feat is None or len(qry_feat) >= len(ref_feat):
            return None, 0.0

        q_len = len(qry_feat)
        q_norm = float(np.linalg.norm(qry_feat))
        if q_norm < 1e-6:
            return None, 0.0

        # Correlação cruzada acelerada por FFT nas 8 bandas simultaneamente
        n_fft = 1 << (len(ref_feat) + q_len - 1).bit_length()
        valid_len = len(ref_feat) - q_len + 1
        corr_sum = np.zeros(valid_len, dtype=np.float64)
        for b in range(ref_feat.shape[1]):
            r_f = np.fft.rfft(ref_feat[:, b], n_fft)
            q_f = np.fft.rfft(qry_feat[:, b], n_fft)
            corr_sum += np.fft.irfft(r_f * np.conj(q_f), n_fft)[:valid_len]

        ref_sq = np.cumsum(np.concatenate(([0.0], np.sum(ref_feat.astype(np.float64) ** 2, axis=1))))
        win_norm = np.sqrt(np.maximum(1e-12, ref_sq[q_len:] - ref_sq[:-q_len]))
        ncorr = corr_sum / (win_norm * q_norm)

        best_idx = int(np.argmax(ncorr))
        best_score = float(ncorr[best_idx])
        offset_sec = round(best_idx * 0.02, 2)
        logger.info("audio_manager.offset_detected", offset=offset_sec, score=round(best_score, 3), clip_start=clip_start)
        if best_score >= min_confidence:
            return offset_sec, best_score
        return None, best_score
    except Exception as exc:
        logger.warning("audio_manager.offset_detect_failed", error=str(exc)[:160])
        return None, 0.0


def detect_music_risk(segments: list[dict], start: float, end: float) -> dict:
    """
    Analisa se o trecho [start, end] contém marcações de música que possam gerar strike por Content ID.
    Retorna flag de risco, contagem de tags e aviso.
    """
    if not segments:
        return {"has_music": False, "score_penalty": 0.0, "warning": None}

    music_patterns = [
        r"\[m[uú]sica\]",
        r"\(m[uú]sica\)",
        r"\[music\]",
        r"\(music\)",
        r"♪",
        r"🎵",
        r"🎶",
        r"\[can[cç][aã]o\]",
        r"\[tocando m[uú]sica\]",
    ]
    regex = re.compile("|".join(music_patterns), re.IGNORECASE)

    relevant = [s for s in segments if s.get("end", 0) > start and s.get("start", 0) < end]
    music_segs = 0
    total_segs = max(1, len(relevant))

    for s in relevant:
        txt = s.get("text", "")
        if regex.search(txt):
            music_segs += 1

    ratio = music_segs / total_segs
    has_risk = ratio > 0.25 or music_segs >= 3

    warning = None
    if has_risk:
        warning = f"Aviso de Copyright: Detectado áudio musical em {music_segs} segmentos deste trecho. Risco de Content ID."
        logger.warning("audio_manager.music_risk_detected", start=start, end=end, music_segments=music_segs, ratio=ratio)

    return {
        "has_music": has_risk,
        "music_ratio": ratio,
        "music_segments": music_segs,
        "warning": warning,
    }
