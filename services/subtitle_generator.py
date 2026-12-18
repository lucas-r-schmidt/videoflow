"""
subtitle_generator.py
Gera legendas a partir de segmentos Whisper e queima no vídeo via FFmpeg.

Estilos:
  simple   — linha por linha, texto branco + fundo semi-transparente
  karaoke  — palavra por palavra destacada (amarelo bold), estilo TikTok viral
"""

import re
import subprocess
from pathlib import Path
from dataclasses import dataclass


@dataclass
class Word:
    text:  str
    start: float  # segundos
    end:   float


# ── 1. Helpers de tempo ───────────────────────────────────────

def _srt_time(seconds: float) -> str:
    """Converte segundos → HH:MM:SS,mmm (formato SRT)."""
    h  = int(seconds // 3600)
    m  = int((seconds % 3600) // 60)
    s  = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _ass_time(seconds: float) -> str:
    """Converte segundos → H:MM:SS.cc (formato ASS)."""
    h  = int(seconds // 3600)
    m  = int((seconds % 3600) // 60)
    s  = int(seconds % 60)
    cs = int((seconds % 1) * 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


# ── 1.1 Filtro de Termos Sensíveis para Redes Sociais ─────────
TIKTOK_PROFANITY_MASKS = {
    r"\bporra\b": "p***a",
    r"\bcaralho\b": "c*****o",
    r"\bfoder\b": "f***r",
    r"\bfudeu\b": "f***u",
    r"\bfudendo\b": "f******o",
    r"\bmerda\b": "m***a",
    r"\bputa\b": "p***a",
    r"\bputaria\b": "p*****a",
    r"\bbosta\b": "b***a",
    r"\bviado\b": "v***o",
    r"\bdesgraça\b": "d******a",
    r"\bcu\b": "c*",
}


def mask_sensitive_words(text: str) -> str:
    """Mascara palavrões para evitar penalizações de Diretrizes da Comunidade no TikTok e Instagram."""
    if not text:
        return ""
    out = text
    for pattern, replacement in TIKTOK_PROFANITY_MASKS.items():
        out = re.sub(pattern, replacement, out, flags=re.IGNORECASE)
    return out


# ── 2. Extrai palavras com timestamps do Whisper ──────────────

def extract_words(segments: list[dict]) -> list[Word]:
    """
    Tenta usar word-level timestamps do Whisper (whisper-timestamped).
    Fallback: divide o texto do segmento proporcionalmente pelo tempo.
    Aplica deduplicação defensiva para evitar palavras repetidas na junção de segmentos.
    """
    words = []
    for seg in segments:
        if "words" in seg:
            # whisper-timestamped ou Whisper large-v3 com word_timestamps=True
            for w in seg["words"]:
                cleaned = mask_sensitive_words(w.get("word", w.get("text", "")).strip())
                if cleaned:
                    words.append(Word(
                        text  = cleaned,
                        start = float(w["start"]),
                        end   = float(w["end"]),
                    ))
        else:
            # Fallback: divide palavras proporcionalmente
            raw   = mask_sensitive_words(seg["text"].strip())
            parts = raw.split()
            if not parts:
                continue
            # Distribui o tempo proporcional ao tamanho de cada palavra (mais fiel que fatias iguais)
            total_w = sum(len(p) + 1 for p in parts)
            seg_dur = seg["end"] - seg["start"]
            cursor  = seg["start"]
            for p in parts:
                w_dur = seg_dur * (len(p) + 1) / total_w
                words.append(Word(text=p, start=cursor, end=cursor + w_dur))
                cursor += w_dur

    if not words:
        return []

    # Deduplicação defensiva de palavras consecutivas idênticas com sobreposição de tempo
    dedup = []
    for w in words:
        if dedup:
            prev = dedup[-1]
            same_text = prev.text.strip().lower() == w.text.strip().lower()
            overlap = (w.start <= prev.end + 0.10) and (w.end >= prev.start - 0.10)
            if same_text and overlap:
                # Mantém a maior janela temporal sem duplicar a palavra
                prev.end = max(prev.end, w.end)
                continue
        dedup.append(w)

    return dedup


# ── 3. Gera SRT (estilo simple) ───────────────────────────────

def generate_srt(segments: list[dict], output_path: Path, max_chars: int = 42) -> Path:
    """
    Gera arquivo .srt agrupando palavras em linhas de até max_chars caracteres.
    Ideal para legendas simples linha a linha.
    """
    words  = extract_words(segments)
    blocks = []
    buf    = []
    buf_start = buf_end = 0.0

    for w in words:
        candidate = " ".join([x.text for x in buf] + [w.text])
        if buf and len(candidate) > max_chars:
            blocks.append((buf_start, buf_end, " ".join(x.text for x in buf)))
            buf = []
        if not buf:
            buf_start = w.start
        buf.append(w)
        buf_end = w.end

    if buf:
        blocks.append((buf_start, buf_end, " ".join(x.text for x in buf)))

    srt_lines = []
    for i, (start, end, text) in enumerate(blocks, 1):
        srt_lines.append(
            f"{i}\n{_srt_time(start)} --> {_srt_time(end)}\n{text}\n"
        )

    output_path.write_text("\n".join(srt_lines), encoding="utf-8")
    return output_path


# ── 4. Gera ASS (estilo karaoke — palavra por palavra + gancho) ─

def get_ass_header(middle_align: bool = False, theme: str | None = None) -> str:
    """
    Gera cabeçalho ASS.
    Se middle_align=True (ex: split-screen / podcast), posiciona a legenda no centro vertical (Alignment 5)
    para não cobrir o rosto da pessoa de baixo.
    """
    default_align = 5 if middle_align else 2
    default_margin_v = 0 if middle_align else 480
    hook_margin_v = 220 if middle_align else 320
    headline_margin_v = 140
    cta_margin_v = 360

    is_sicoob = (theme or "").lower() == "sicoob"
    is_lukai = (theme or "").lower() == "lukai"

    if is_lukai:
        # Caixa reservada de legendas LukAI fica em y=1355..1543 (x=142..936) em 1080x1920
        default_align = 2
        default_margin_v = 415
        default_margin_h = 170
        default_font_size = 52
        default_back = "&H00000000"
        default_outline = 3
        default_shadow = 1
        hook_margin_v = 380
    else:
        default_margin_h = 60
        default_font_size = 66
        default_back = "&H99000000"
        default_outline = 4
        default_shadow = 2

    # Sicoob proíbe amarelo/roxo/azul/vermelho/laranja; usa Turquesa oficial #00AE9D (ASS BGR: 9DAE00)
    # LukAI usa ciano elétrico #00D4FF (ASS BGR: FFD400)
    if is_sicoob:
        hook_color = "&H009DAE00"
        headline_bg = "&HCC9DAE00"
        cta_bg = "&HCC9DAE00"
    elif is_lukai:
        hook_color = "&H00FFD400"
        headline_bg = "&HCC111827"
        cta_bg = "&HCC111827"
    else:
        hook_color = "&H0000FFFF"
        headline_bg = "&HCC111827"
        cta_bg = "&HCC111827"

    return (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n"
        "WrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,Arial,{default_font_size},&H00FFFFFF,&H000000FF,&H00000000,{default_back},-1,0,0,0,100,100,2,0,1,{default_outline},{default_shadow},{default_align},{default_margin_h},{default_margin_h},{default_margin_v},1\n"
        f"Style: Hook,Arial,58,{hook_color},&H000000FF,&H00000000,&HAA000000,-1,0,0,0,100,100,2,0,3,16,0,8,70,70,{hook_margin_v},1\n"
        f"Style: Headline,Arial,50,&H00FFFFFF,&H000000FF,&H00000000,{headline_bg},-1,0,0,0,100,100,2,0,3,16,0,8,60,60,{headline_margin_v},1\n"
        f"Style: CTA,Arial,54,&H00FFFFFF,&H000000FF,&H00000000,{cta_bg},-1,0,0,0,100,100,2,0,3,16,0,2,60,60,{cta_margin_v},1\n"
        f"Style: Watermark,Arial,36,&H55FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,1,0,1,2,1,3,45,45,115,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

_ASS_HEADER = get_ass_header(False)


def format_hook_text(text: str, max_chars_per_line: int = 24) -> str:
    """Formata o texto do gancho em caixa alta e quebra em até 2 linhas usando \\N."""
    try:
        from services.ai_analyzer import sanitize_ptbr_text
        text = sanitize_ptbr_text(text)
    except Exception:
        pass
    text = mask_sensitive_words(text)
    # Remove hashtags residuais (ex: #Shorts) e emojis (evita quadrado tofu [] no libass)
    text = re.sub(r"#[\w\d_]+", "", text)
    text = re.sub(r"[\U00010000-\U0010ffff]", "", text)
    # Remove caracteres de controle de injeção ASS e quebras de linha
    safe = re.sub(r"[\r\n\{\}\\]+", " ", text).strip()
    clean = re.sub(r"\s+", " ", safe).upper()
    if len(clean) <= max_chars_per_line:
        return clean
    words = clean.split()
    lines = []
    curr = []
    curr_len = 0
    for w in words:
        if curr and (curr_len + 1 + len(w)) > max_chars_per_line and len(lines) < 2:
            lines.append(" ".join(curr))
            curr = [w]
            curr_len = len(w)
        else:
            curr.append(w)
            curr_len += len(w) + (1 if curr else 0)
    if curr:
        lines.append(" ".join(curr))
    return "\\N".join(lines[:3])


def create_hook_event(hook_text: str, duration: float = 4.5) -> str:
    """Gera a linha Dialogue ASS para o gancho com fade suave nos primeiros segundos."""
    formatted = format_hook_text(hook_text)
    end_str = _ass_time(duration)
    return f"Dialogue: 1,0:00:00.00,{end_str},Hook,,0,0,0,,{{\\fad(250,300)}}{formatted}"


def create_headline_event(headline_text: str, duration: float = 60.0, start_time: float = 0.0) -> str:
    """Gera a linha Dialogue ASS para o banner fixo superior. Se start_time > 0, aguarda o gancho finalizar com fade-in suave."""
    formatted = format_hook_text(headline_text, max_chars_per_line=28)
    start_str = _ass_time(start_time)
    end_str = _ass_time(duration)
    fade = "{\\fad(350,0)}" if start_time > 0 else ""
    return f"Dialogue: 2,{start_str},{end_str},Headline,,0,0,0,,{fade}{formatted}"


def create_watermark_event(watermark_text: str, duration: float = 60.0) -> str:
    """Gera a linha Dialogue ASS para a marca d'água no canto inferior direito."""
    safe = re.sub(r"[\r\n\{\}\\]+", "", watermark_text).strip()
    end_str = _ass_time(duration)
    return f"Dialogue: 0,0:00:00.00,{end_str},Watermark,,0,0,0,,{safe}"


def create_cta_event(cta_text: str, total_duration: float = 60.0, cta_duration: float = 3.0) -> str:
    """Gera a linha Dialogue ASS para o CTA de engajamento nos últimos segundos."""
    formatted = format_hook_text(cta_text, max_chars_per_line=24)
    start_time = max(0.0, total_duration - cta_duration)
    start_str = _ass_time(start_time)
    end_str = _ass_time(total_duration)
    return f"Dialogue: 3,{start_str},{end_str},CTA,,0,0,0,,{{\\fad(250,200)}}{formatted}"


def generate_ass_hook_only(
    output_path: Path,
    hook_text: str,
    duration: float = 4.5,
    middle_align: bool = False,
    headline_text: str | None = None,
    watermark_text: str | None = None,
    total_duration: float = 60.0,
    cta_text: str | None = None,
    cta_duration: float = 3.0,
    theme: str | None = None,
) -> Path:
    """Gera arquivo .ass contendo apenas o gancho visual, banner superior, marca d'água ou CTA."""
    events = []
    has_hook = bool(hook_text and hook_text.strip())
    headline_start = duration if has_hook else 0.0

    if watermark_text and watermark_text.strip():
        events.append(create_watermark_event(watermark_text.strip(), total_duration))
    if headline_text and headline_text.strip():
        events.append(create_headline_event(headline_text.strip(), total_duration, start_time=headline_start))
    if has_hook:
        events.append(create_hook_event(hook_text.strip(), duration))
    if cta_text and cta_text.strip():
        events.append(create_cta_event(cta_text.strip(), total_duration=total_duration, cta_duration=cta_duration))
    header = get_ass_header(middle_align, theme=theme)
    output_path.write_text(header + "\n".join(events), encoding="utf-8")
    return output_path


def generate_ass_simple(
    segments: list[dict],
    output_path: Path,
    max_chars: int = 42,
    hook_text: str | None = None,
    hook_duration: float = 4.5,
    middle_align: bool = False,
    headline_text: str | None = None,
    watermark_text: str | None = None,
    total_duration: float = 60.0,
    cta_text: str | None = None,
    cta_duration: float = 3.0,
    theme: str | None = None,
) -> Path:
    """Gera arquivo .ass para legendas simples linha a linha, com gancho, headline, watermark e CTA opcionais."""
    words  = extract_words(segments)
    blocks = []
    buf    = []
    buf_start = buf_end = 0.0

    for w in words:
        candidate = " ".join([x.text for x in buf] + [w.text])
        if buf and len(candidate) > max_chars:
            blocks.append((buf_start, buf_end, " ".join(x.text for x in buf)))
            buf = []
        if not buf:
            buf_start = w.start
        buf.append(w)
        buf_end = w.end

    if buf:
        blocks.append((buf_start, buf_end, " ".join(x.text for x in buf)))

    events = []
    has_hook = bool(hook_text and hook_text.strip())
    headline_start = hook_duration if has_hook else 0.0

    if watermark_text and watermark_text.strip():
        events.append(create_watermark_event(watermark_text.strip(), total_duration))
    if headline_text and headline_text.strip():
        events.append(create_headline_event(headline_text.strip(), total_duration, start_time=headline_start))
    if has_hook:
        events.append(create_hook_event(hook_text.strip(), hook_duration))
    if cta_text and cta_text.strip():
        events.append(create_cta_event(cta_text.strip(), total_duration=total_duration, cta_duration=cta_duration))

    for idx_b, (start, end, text) in enumerate(blocks):
        next_start = blocks[idx_b + 1][0] if (idx_b + 1) < len(blocks) else total_duration
        held_end = min(end + 1.2, next_start - 0.05) if next_start > end else end
        events.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(held_end)},Default,,0,0,0,,{text}"
        )

    header = get_ass_header(middle_align, theme=theme)
    output_path.write_text(header + "\n".join(events), encoding="utf-8")
    return output_path


def generate_ass_karaoke(
    segments: list[dict],
    output_path: Path,
    words_per_line: int = 4,
    hook_text: str | None = None,
    hook_duration: float = 4.5,
    middle_align: bool = False,
    headline_text: str | None = None,
    watermark_text: str | None = None,
    total_duration: float = 60.0,
    cta_text: str | None = None,
    cta_duration: float = 3.0,
    theme: str | None = None,
) -> Path:
    """
    Gera arquivo .ass com efeito karaoke:
    linha com N palavras visíveis, palavra ativa em amarelo bold,
    mais gancho no topo, banner superior, marca d'água e CTA se fornecidos.
    """
    words  = extract_words(segments)
    events = []
    has_hook = bool(hook_text and hook_text.strip())
    headline_start = hook_duration if has_hook else 0.0

    if watermark_text and watermark_text.strip():
        events.append(create_watermark_event(watermark_text.strip(), total_duration))
    if headline_text and headline_text.strip():
        events.append(create_headline_event(headline_text.strip(), total_duration, start_time=headline_start))
    if has_hook:
        events.append(create_hook_event(hook_text.strip(), hook_duration))
    if cta_text and cta_text.strip():
        events.append(create_cta_event(cta_text.strip(), total_duration=total_duration, cta_duration=cta_duration))

    # Agrupa em janelas de words_per_line
    for i in range(0, len(words), words_per_line):
        group = words[i: i + words_per_line]
        if not group:
            continue

        for active_idx, active in enumerate(group):
            # Monta linha: palavras antes (branco), ativa (destaque bold), depois (branco dim)
            t_low = (theme or "").lower()
            if t_low == "sicoob":
                active_color = "&H009DAE00&"
            elif t_low == "lukai":
                active_color = "&H00FFD400&"
            else:
                active_color = "&H00FFFF&"
            parts = []
            for j, w in enumerate(group):
                if j < active_idx:
                    parts.append(f"{{\\c&H00FFFFFF&}}{w.text}")
                elif j == active_idx:
                    parts.append(f"{{\\c{active_color}\\b1}}{w.text}{{\\b0}}")
                else:
                    parts.append(f"{{\\c&H88FFFFFF&}}{w.text}")
            line_text = " ".join(parts)

            # Para a última palavra do grupo, mantém a linha na tela por até 1.2s ou até a próxima fala começar
            ev_end = active.end
            if active_idx == len(group) - 1:
                next_word_idx = i + words_per_line
                next_start = words[next_word_idx].start if next_word_idx < len(words) else total_duration
                if next_start > active.end:
                    ev_end = min(active.end + 1.2, next_start - 0.05)

            events.append(
                f"Dialogue: 0,{_ass_time(active.start)},{_ass_time(ev_end)},"
                f"Default,,0,0,0,,{line_text}"
            )

    header = get_ass_header(middle_align, theme=theme)
    output_path.write_text(header + "\n".join(events), encoding="utf-8")
    return output_path


# ── 5. Queima legenda no vídeo ────────────────────────────────

def burn_subtitles(
    video_path: Path,
    subtitle_path: Path,
    output_path: Path,
    style: str = "simple",   # "simple" | "karaoke"
    clip_start: float = 0.0, # offset para sincronizar com o corte
) -> Path:
    """
    Queima as legendas no vídeo usando FFmpeg.
    clip_start: quando o segmento não começa em 0s, subtrai o offset do .srt/.ass.
    """
    sub_ext = subtitle_path.suffix.lower()

    if sub_ext == ".srt":
        # Estilo simples: força fonte grande, contorno preto, fundo semi-transparente
        sub_filter = (
            f"subtitles={str(subtitle_path).replace(chr(92), '/')}:"
            f"force_style='FontName=Arial,FontSize=68,PrimaryColour=&H00FFFFFF,"
            f"OutlineColour=&H00000000,Outline=3,Shadow=1,"
            f"Alignment=2,MarginV=480,Bold=1'"
        )
    else:
        # ASS: já tem estilos embutidos
        sub_filter = f"ass={str(subtitle_path).replace(chr(92), '/')}"

    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vf", sub_filter,
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "copy",
        "-movflags", "+faststart",
        str(output_path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return output_path
