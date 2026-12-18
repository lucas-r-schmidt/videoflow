from pathlib import Path
import structlog
from celery import Task
from sqlalchemy.orm import Session

from workers.celery_app import celery_app
from models.database import Job, JobStatus, AsyncSessionLocal
from services.downloader import download_youtube, download_google_drive
from services.ai_analyzer import transcribe_video, find_highlights_by_energy
from services.video_processor import (
    cut_and_convert_to_vertical,
    split_into_parts,
    plan_part_intervals,
    apply_frame_overlay_and_subs,
    _probe_duration,
)
from services.publishers.buffer_gateway import publish_buffer_gateway
from config import settings

logger = structlog.get_logger()
OUTPUT_DIR = settings.VIDEO_OUTPUT_DIR


def _is_cinematic_or_biblical(niche: str | None) -> bool:
    n = (niche or "").lower()
    return any(k in n for k in (
        "biblico", "faith", "chosen", "religioso", "jesus", "gospel",
        "series", "serie", "mentalista", "cinema", "filme", "suspense", "drama"
    ))


def _resolve_motion_overlay(niche: str | None) -> str | None:
    """Retorna o caminho do motion gráfico oficial obrigatório da campanha, se houver."""
    n = (niche or "").lower()
    if "sicoob" in n:
        p = Path("assets/motions/sicoob_motion.mp4")
        return str(p) if p.exists() else None
    if "achismos" in n:
        p = Path("assets/motions/achismos_motion.mp4")
        return str(p) if p.exists() else None
    return None


def _resolve_campaign_audio(niche: str | None, enable_bgm: bool = True) -> str | None:
    """Faixa oficial obrigatória da campanha (ex: Rafa & Junior), se disponível e não desativada (ex: vídeo JÁ COM ÁUDIO)."""
    if not enable_bgm:
        return None
    from services.audio_manager import get_campaign_audio
    p = get_campaign_audio(niche)
    return str(p) if p else None


def _resolve_clip_lyrics_and_offset(
    niche: str | None,
    video_path: Path,
    clip_start: float,
    clip_end: float,
    campaign_audio: str | None,
    fallback_segments: list[dict] | None,
) -> tuple[list[dict] | None, float | None]:
    """
    Para campanhas musicais com letra curada (ex: Rafa & Junior — A Sua Vez Passou),
    projeta os versos cantados sincronizados palavra por palavra na legenda queimada (karaoke):
    - Se a música oficial está sendo mixada pelo pipeline (`campaign_audio` ativo): sorteia início de verso
      e retorna `(lyrics_segments, track_offset)`.
    - Se o vídeo já traz a música embutida (ex: pasta 'JÁ COM ÁUDIO'): alinha via correlação espectral
      contra o WAV oficial para achar o segundo exato da música e projetar a letra sem alucinações.
    """
    from services.audio_manager import (
        build_synced_lyrics_segments,
        detect_campaign_audio_offset,
        load_campaign_lyrics,
        pick_campaign_vocal_offset,
    )
    if not load_campaign_lyrics(niche):
        return fallback_segments, None

    clip_dur = max(1.0, float(clip_end) - float(clip_start))
    if campaign_audio:
        offset = pick_campaign_vocal_offset(niche, clip_dur)
        lyric_segs = build_synced_lyrics_segments(niche, offset, clip_start, clip_dur)
        return (lyric_segs or fallback_segments), offset

    det_offset, _score = detect_campaign_audio_offset(
        Path(video_path),
        niche,
        clip_start=clip_start,
        clip_duration=clip_dur,
    )
    if det_offset is not None:
        lyric_segs = build_synced_lyrics_segments(niche, det_offset, clip_start, clip_dur)
        if lyric_segs:
            return lyric_segs, None
    return fallback_segments, None


def _should_include_part_numbers(job) -> bool:
    """Indica se o job deve adicionar 'PARTE 1 de N' na legenda, título e gancho."""
    val = getattr(job, "include_part_numbers", True)
    return True if val is None else bool(val)


def _resolve_aspect_mode(niche: str | None, aspect_mode: str | None) -> str:
    """Para futebol (Rafa & Junior e Lances de Futebol), evita zoom excessivo de 'fill' usando 'sport_fit' por padrão."""
    mode = (aspect_mode or "fill").strip().lower()
    if any(k in (niche or "").lower() for k in ("rafa_junior", "futebol_lances")) and mode == "fill":
        return "sport_fit"
    return mode


def _min_clip_seconds(niche: str | None) -> float:
    """Duração mínima exigida pela campanha (Rafa & Junior / Robozinho19 / Kiko Chicabana / Perfeitos Mentirosos = 15s)."""
    n = (niche or "").lower()
    return 15.0 if ("rafa_junior" in n or "robozinho" in n or "kiko" in n or "chicabana" in n or "perfeitos_mentirosos" in n or "perfeitosmentirosos" in n) else 3.0


def _resolve_subtitle_theme(niche: str | None, buffer_profile: str | None = None) -> str | None:
    """Retorna o tema visual das legendas ASS para campanhas/canais com paleta dedicada."""
    n = (niche or "").lower()
    bp = (buffer_profile or "").lower()
    if "sicoob" in n:
        return "sicoob"
    if "lukai" in n or "lukai" in bp:
        return "lukai"
    return None


def _is_lukai_channel(niche: str | None, buffer_profile: str | None = None) -> bool:
    return "lukai" in (niche or "").lower() or "lukai" in (buffer_profile or "").lower()


def _resolve_lukai_templates(niche: str | None, buffer_profile: str | None = None) -> dict[str, str] | None:
    """Retorna mapa {plataforma: caminho_png} quando o job pertence ao canal LukAI Cortes."""
    if not _is_lukai_channel(niche, buffer_profile):
        return None
    fb_tpl = Path("assets/templates/lukai/lukai_facebook_reels.png")
    mapping = {
        "youtube": Path("assets/templates/lukai/lukai_youtube_shorts.png"),
        "instagram": Path("assets/templates/lukai/lukai_instagram_reels.png"),
        "tiktok": Path("assets/templates/lukai/lukai_tiktok.png"),
        "facebook": fb_tpl if fb_tpl.exists() else Path("assets/templates/lukai/lukai_instagram_reels.png"),
    }
    available = {k: str(v) for k, v in mapping.items() if v.exists()}
    return available or None


def _adjust_segments_for_clip(
    segments: list[dict] | None,
    clip_start: float,
    clip_end: float,
    speed_boost: float = 1.0,
) -> list[dict]:
    """Recorta e relativiza timestamps de segmentos Whisper para [0, duração/speed_boost]."""
    if not segments:
        return []
    spd = max(1.0, min(1.25, float(speed_boost or 1.0)))
    adjusted = []
    for seg in segments:
        s0, s1 = float(seg["start"]), float(seg["end"])
        if s1 <= clip_start or s0 >= clip_end:
            continue
        ns0 = max(0.0, s0 - clip_start) / spd
        ns1 = max(ns0 + 0.05, min(clip_end - clip_start, s1 - clip_start) / spd)
        item = {"start": ns0, "end": ns1, "text": seg.get("text", "")}
        if "words" in seg:
            words_adj = []
            for w in seg["words"]:
                ws0, ws1 = float(w["start"]), float(w["end"])
                if ws1 <= clip_start or ws0 >= clip_end:
                    continue
                nws0 = max(0.0, ws0 - clip_start) / spd
                nws1 = max(nws0 + 0.02, min(clip_end - clip_start, ws1 - clip_start) / spd)
                words_adj.append({"word": w.get("word", w.get("text", "")), "start": nws0, "end": nws1})
            if words_adj:
                item["words"] = words_adj
        adjusted.append(item)
    return adjusted


def _render_lukai_platform_variants(
    base_video_path: Path,
    templates: dict[str, str],
    platforms: list[str],
    segments: list[dict] | None,
    subtitle_style: str,
    speed_boost: float,
    hook_text: str | None = None,
) -> Path:
    """
    A partir de um corte base 9:16 sem moldura/legenda, gera `<stem>_<plataforma>.mp4`
    com o template PNG oficial de cada rede e legendas ASS posicionadas na caixa reservada.
    Retorna o caminho do arquivo principal (`<stem>.mp4`) para prévia na galeria.
    """
    import shutil
    from services.subtitle_generator import generate_ass_karaoke, generate_ass_simple, generate_ass_hook_only

    target_plats = [p.lower() for p in (platforms or ["tiktok", "instagram", "youtube"]) if p.lower() in templates]
    if not target_plats:
        target_plats = list(templates.keys())

    sub_path: Path | None = None
    dur = _probe_duration(base_video_path) or 60.0
    has_sub = subtitle_style != "none" and bool(segments)
    clean_hook = hook_text.strip() if (hook_text and isinstance(hook_text, str) and hook_text.strip()) else None

    if has_sub or clean_hook:
        sub_path = base_video_path.with_suffix(".lukai.ass")
        if subtitle_style == "karaoke" and segments:
            generate_ass_karaoke(
                segments, sub_path,
                hook_text=clean_hook,
                total_duration=dur,
                theme="lukai",
            )
        elif segments and has_sub:
            generate_ass_simple(
                segments, sub_path,
                hook_text=clean_hook,
                total_duration=dur,
                theme="lukai",
            )
        elif clean_hook:
            generate_ass_hook_only(
                sub_path, hook_text=clean_hook,
                total_duration=dur,
                theme="lukai",
            )

    final_main = base_video_path.parent / f"{base_video_path.stem.replace('_base', '')}.mp4"
    first_variant: Path | None = None

    for plat in target_plats:
        variant_out = final_main.with_name(f"{final_main.stem}_{plat}.mp4")
        apply_frame_overlay_and_subs(
            base_video_path=base_video_path,
            frame_overlay=templates[plat],
            output_path=variant_out,
            sub_path=sub_path,
        )
        if first_variant is None:
            first_variant = variant_out

    if first_variant and first_variant.exists():
        shutil.copy2(first_variant, final_main)

    if sub_path and sub_path.exists():
        sub_path.unlink(missing_ok=True)
    if base_video_path != final_main and base_video_path.exists():
        base_video_path.unlink(missing_ok=True)

    return final_main


def _resolve_job_cta_text(niche: str | None, enable_cta: bool, custom_cta: str | None):
    n = (niche or "").lower()
    if "jon_vlogs" in n or "jonvlogs" in n or "jonvlog" in n:
        return "kick.com/jonvlogs"
    if "robozinho" in n:
        return "kick.com/robozinho19"
    if "kiko" in n or "chicabana" in n:
        # Campanha proíbe CTAs para outras plataformas ou links externos na tela
        return False
    if not enable_cta:
        return False
    if custom_cta and str(custom_cta).strip():
        return custom_cta
    if "sicoob" in n:
        return "ASSISTA O VÍDEO COMPLETO NO CANAL DO SICOOB"
    return None


def _resolve_job_watermark_text(niche: str | None, custom_watermark: str | None) -> str | None:
    """Garante marcação obrigatória em tela para campanhas que exigem texto fixo (ex: Jon Vlogs, Robozinho19)."""
    n = (niche or "").lower()
    wm = (custom_watermark or "").strip()
    if "jon_vlogs" in n or "jonvlogs" in n or "jonvlog" in n:
        required = "kick.com/jonvlogs"
        if not wm:
            return required
        if required not in wm.lower():
            return f"{wm} | {required}"
        return wm
    if "robozinho" in n:
        required = "kick.com/robozinho19"
        if not wm:
            return required
        if required not in wm.lower():
            return f"{wm} | {required}"
        return wm
    if "kiko" in n or "chicabana" in n:
        # Campanha proíbe marca d'água de clipador ou plataforma na tela
        return None
    return wm or None


@celery_app.task(
    name="workers.pipeline_task.run_pipeline",
    bind=True,
    max_retries=2,
    default_retry_delay=60,
    soft_time_limit=3600,
    time_limit=4200,
)
def run_pipeline(self, job_id: str):
    """Pipeline síncrono — Celery worker roda em thread, não async."""
    import asyncio
    asyncio.run(_run(self, job_id))


async def _run(task: Task, job_id: str):
    from models.database import engine, AsyncSessionLocal
    try:
        async with AsyncSessionLocal() as session:
            job = await session.get(Job, job_id)
            if not job:
                logger.warning("pipeline.job.not_found", job_id=job_id)
                return
            log = logger.bind(job_id=job_id)

            try:
                # ── 1. Download ───────────────────────────────────
                await _set_status(session, job, JobStatus.downloading)
                log.info("pipeline.download.start")

                if job.source_type == "upload":
                    video_path = Path(job.source_url)
                    if not video_path.exists():
                        raise FileNotFoundError(f"Arquivo de upload não encontrado: {video_path}")
                elif job.source_type == "youtube":
                    video_path = download_youtube(job.source_url, job_id)
                else:
                    video_path = download_google_drive(job.drive_file_id or job.source_url, job_id)

                log.info("pipeline.download.done", path=str(video_path))

                # ── 2. Análise / Corte ────────────────────────────
                await _set_status(session, job, JobStatus.analyzing)

                cut_mode_str = (job.cut_mode or "highlights").lower()
                is_highlights = "highlight" in cut_mode_str or "melhor" in cut_mode_str or cut_mode_str in ("", "highlights")
                auto_split_long = ("single" not in cut_mode_str)
                part_metadata = {}
                enable_cta_job = getattr(job, "enable_cta", True) if getattr(job, "enable_cta", None) is not None else True
                job_cta_text = getattr(job, "cta_text", None) if enable_cta_job else False

                if is_highlights:
                    # Busca intervalos já cortados anteriormente para o mesmo vídeo (anti-repetição)
                    excluded_intervals: list[tuple[float, float]] = []
                    try:
                        import re as _re
                        from sqlalchemy import select as _select
                        src_u = (job.source_url or "").strip()
                        yt_m = _re.search(r"(?:v=|shorts/)([a-zA-Z0-9_-]{11})", src_u)
                        q_prev = _select(Job.clip_intervals).where(
                            Job.id != job.id,
                            Job.status == JobStatus.done,
                            Job.clip_intervals.isnot(None),
                        )
                        if yt_m:
                            q_prev = q_prev.where(Job.source_url.contains(yt_m.group(1)))
                        elif src_u:
                            q_prev = q_prev.where(Job.source_url == src_u)
                        else:
                            q_prev = None
                        if q_prev is not None:
                            prev_rows = (await session.execute(q_prev)).scalars().all()
                            for iv_list in prev_rows:
                                if isinstance(iv_list, list):
                                    for iv in iv_list:
                                        if isinstance(iv, dict) and "start" in iv and "end" in iv:
                                            excluded_intervals.append((float(iv["start"]), float(iv["end"])))
                        if excluded_intervals:
                            log.info("pipeline.excluded_intervals.loaded", count=len(excluded_intervals))
                    except Exception as e_excl:
                        log.warning("pipeline.excluded_intervals.load_failed", error=str(e_excl)[:120])

                    log.info("pipeline.analysis.transcribe.start")
                    segments = transcribe_video(str(video_path))
                    if segments:
                        try:
                            from services.ai_analyzer import translate_segments_to_pt
                            segments = translate_segments_to_pt(segments)
                        except Exception as te:
                            log.warning("pipeline.translate_segments.failed", error=str(te)[:120])

                    niche = getattr(job, "niche_preset", "general") or "general"
                    user_custom_hook = getattr(job, "hook_text", None)
                    if segments:
                        # 1. Ranking multimodal com Gemini (ouve entonação/clímax); fallback LLM texto; fallback energia de áudio
                        best = None
                        if getattr(settings, "GEMINI_API_KEY", None):
                            try:
                                from services.ai_analyzer import rank_segments_gemini_multimodal
                                best = rank_segments_gemini_multimodal(
                                    str(video_path),
                                    job.max_clip_duration,
                                    getattr(job, "max_clips", 3),
                                    niche_preset=niche,
                                    excluded_intervals=excluded_intervals,
                                )
                                if best:
                                    log.info("pipeline.gemini_multimodal.success", clips=len(best))
                            except Exception as me:
                                log.warning("pipeline.gemini_multimodal.failed", error=str(me))

                        if not best:
                            try:
                                from services.ai_analyzer import rank_segments_ai
                                best = rank_segments_ai(
                                    segments,
                                    job.max_clip_duration,
                                    getattr(job, "max_clips", 3),
                                    niche_preset=niche,
                                    excluded_intervals=excluded_intervals,
                                )
                            except Exception as e:
                                log.warning("pipeline.ai_ranking.failed", error=str(e))
                                best = None

                        if not best:
                            log.info("pipeline.fallback_to_energy_highlights", reason="ai_ranking_empty_or_failed")
                            req_c = getattr(job, "max_clips", 3) or 3
                            energy_cands = find_highlights_by_energy(
                                str(video_path),
                                job.max_clip_duration,
                                req_c * 4 if excluded_intervals else req_c,
                            )
                            if excluded_intervals:
                                from services.ai_analyzer import _filter_excluded_clips
                                fresh_energy = _filter_excluded_clips(energy_cands, excluded_intervals)
                                best = (fresh_energy or energy_cands)[:req_c]
                            else:
                                best = energy_cands

                        if not best:
                            clip_dur = float(getattr(job, "max_clip_duration", 60) or 60)
                            best = [{"start": 0.0, "end": clip_dur, "score": 10.0}]

                        # 2. Gera copy viral (gancho, legenda, CTA e título) a partir do trecho ESCOLHIDO
                        try:
                            from services.ai_analyzer import generate_viral_copy
                            if best:
                                top_clip = best[0]
                                c_segs = [s for s in segments if s["end"] >= top_clip["start"] and s["start"] <= top_clip["end"]]
                                clip_text = " ".join(s.get("text", "") for s in c_segs)
                                top_s, top_e = float(top_clip["start"]), float(top_clip["end"])
                            else:
                                clip_text = " ".join(s.get("text", "") for s in segments)
                                top_s, top_e = None, None

                            copy_res = generate_viral_copy(
                                clip_text,
                                niche_preset=niche,
                                source_title=getattr(job, "source_title", None),
                                video_path=str(video_path),
                                clip_start=top_s,
                                clip_end=top_e,
                            )
                            job.generated_caption = copy_res.get("caption")
                            job.generated_title = copy_res.get("title")
                            if getattr(job, "enable_hook", True) and not user_custom_hook:
                                job.hook_text = copy_res.get("hook")
                            if getattr(job, "enable_cta", True) and not getattr(job, "cta_text", None):
                                job.cta_text = copy_res.get("cta")
                            log.info("pipeline.viral_copy.done", title=job.generated_title, hook=job.hook_text, cta=job.cta_text)
                        except Exception as e:
                            log.warning("pipeline.viral_copy.failed", error=str(e))
                    else:
                        best = find_highlights_by_energy(str(video_path), job.max_clip_duration, getattr(job, "max_clips", 3))

                    # Fallback de segurança garantindo que título e legenda nunca fiquem vazios
                    if not job.generated_title or not job.generated_caption:
                        from services.ai_analyzer import _get_niche_instructions
                        n_info = _get_niche_instructions(niche)
                        if not job.generated_title:
                            job.generated_title = n_info.get("default_title", "Cortes Virais #Shorts")
                        if not job.generated_caption:
                            job.generated_caption = n_info.get("default_caption", "#cortes #viral #shorts")
                        if not job.hook_text and getattr(job, "enable_hook", True):
                            job.hook_text = n_info.get("default_hook", "PRESTE ATENÇÃO NISSO! 👀")
                        if not getattr(job, "cta_text", None) and getattr(job, "enable_cta", True):
                            job.cta_text = getattr(settings, "CTA_TEXT", "CURTE E SIGA PARA MAIS! 🔥")

                    await _set_status(session, job, JobStatus.processing)
                    asp_mode = _resolve_aspect_mode(niche, getattr(job, "aspect_mode", "fill"))
                    sub_style = getattr(job, "subtitle_style", "none")
                    hook = job.hook_text if getattr(job, "enable_hook", True) else None

                    from services.video_processor import _find_best_cut_point, refine_clip_bounds

                    output_files = []
                    rendered_intervals = []
                    clip_counter = 0

                    max_c = getattr(job, "max_clips", 3)
                    if max_c == 0:
                        selected_clips = [c for c in best if float(c.get("score", 0)) >= 7.0][:12]
                        if not selected_clips and best:
                            selected_clips = best[:3]
                    else:
                        selected_clips = best[:max_c]

                    # Se a IA retornou menos clipes que o max_c solicitado, suplementa com picos de energia adicionais
                    if max_c > 0 and len(selected_clips) < max_c:
                        try:
                            t_dur = float(getattr(job, "max_clip_duration", 72) or 72)
                            extra_cands = find_highlights_by_energy(str(video_path), int(t_dur), max_clips=max_c * 2)
                            for ec in extra_cands:
                                ec_s, ec_e = float(ec["start"]), float(ec["end"])
                                overlap = any(not (ec_e <= float(sc["start"]) or ec_s >= float(sc["end"])) for sc in selected_clips)
                                if not overlap:
                                    selected_clips.append(ec)
                                    if len(selected_clips) >= max_c:
                                        break
                        except Exception as e_sup:
                            log.warning("pipeline.supplement_clips.failed", error=str(e_sup)[:120])

                    # Reordena os melhores clipes cronologicamente pelo tempo do vídeo original (start)
                    # Garante que a sequência clip0, clip1, clip2... siga o desenrolar natural dos fatos
                    selected_clips = sorted(selected_clips, key=lambda c: float(c.get("start", 0.0)))

                    total_dur = _probe_duration(video_path)
                    min_clip_sec_pre = _min_clip_seconds(niche)

                    # Vídeos curtos de acervo (ex: 15s–45s do Drive da campanha): preserva o clipe inteiro sem descartar por margem de 8s
                    if total_dur <= 45.0 and total_dur >= min_clip_sec_pre:
                        valid_clips = [{"start": 0.0, "end": total_dur, "score": 10.0}]
                    else:
                        # Filtra candidatos no início do vídeo que sejam apenas título/vinheta seguidos de silêncio
                        valid_clips = []
                        for c in selected_clips:
                            c_s = float(c.get("start", 0.0))
                            c_e = float(c.get("end", 0.0))
                            # Descarta clipes com timestamps fora da duração real do vídeo (alucinação de LLM)
                            if c_s < 0.0 or c_s >= total_dur - 8.0 or c_e <= c_s + 3.0:
                                log.warning("pipeline.skip_out_of_bounds_clip", clip_start=c_s, clip_end=c_e, total_dur=total_dur)
                                continue
                            if c_e > total_dur:
                                c["end"] = total_dur
                                c_e = total_dur
                            # Se começa nos primeiros 25s e logo em seguida há um vácuo de fala > 4s, é logo/vinheta de abertura
                            fol_segs = [s for s in (segments or []) if float(s.get("start", 0.0)) >= c_e]
                            if c_s < 25.0 and fol_segs:
                                gap_after = float(fol_segs[0].get("start", 0.0)) - c_e
                                if gap_after > 4.0:
                                    log.info("pipeline.skip_intro_vignette", clip_start=c_s, clip_end=c_e, gap_after=gap_after)
                                    continue
                            valid_clips.append(c)
                    if valid_clips:
                        selected_clips = valid_clips
                    else:
                        log.warning("pipeline.all_clips_out_of_bounds_fallback_energy", total_dur=total_dur)
                        t_dur = int(float(getattr(job, "max_clip_duration", 72) or 72))
                        fb_clips = find_highlights_by_energy(str(video_path), t_dur, max_clips=(max_c if max_c > 0 else 3))
                        if not fb_clips and total_dur >= min_clip_sec_pre:
                            s0 = 5.0 if total_dur > (min_clip_sec_pre + 10.0) else 0.0
                            fb_clips = [{"start": s0, "end": min(total_dur, s0 + float(t_dur))}]
                        selected_clips = fb_clips

                    jump_cut_enabled = getattr(job, "jump_cut", True)
                    if jump_cut_enabled is None:
                        jump_cut_enabled = True
                    enable_punch_in = getattr(job, "enable_punch_in", True)
                    if enable_punch_in is None:
                        enable_punch_in = getattr(settings, "ENABLE_PUNCH_IN", True)
                    enable_bgm = getattr(job, "enable_bgm", True)
                    speed_boost = float(getattr(job, "speed_boost", 1.03) or 1.03)
                    enable_headline = getattr(job, "enable_headline", True)
                    horizontal_flip = getattr(job, "horizontal_flip", False)
                    enable_cta_job = getattr(job, "enable_cta", True) if getattr(job, "enable_cta", None) is not None else True
                    job_cta_text = _resolve_job_cta_text(niche, enable_cta_job, getattr(job, "cta_text", None))
                    if _is_cinematic_or_biblical(niche):
                        jump_cut_enabled = False  # preserva sincronia fala/legenda e timing dramático em séries e cinema
                    watermark_text = _resolve_job_watermark_text(niche, getattr(job, "watermark_text", None))

                    job_buffer_profile = getattr(job, "buffer_profile", None)
                    lukai_templates = _resolve_lukai_templates(niche, job_buffer_profile)
                    if lukai_templates:
                        job_cta_text = False
                        watermark_text = None
                        enable_headline = False
                    job_motion_overlay = _resolve_motion_overlay(niche)
                    job_subtitle_theme = _resolve_subtitle_theme(niche, job_buffer_profile)
                    job_campaign_audio = _resolve_campaign_audio(niche, enable_bgm=bool(enable_bgm))
                    min_clip_sec = _min_clip_seconds(niche)

                    target_clip_len = float(getattr(job, "max_clip_duration", 72) or 72)
                    is_monetize_target = target_clip_len >= 65.0
                    adaptive_cut = getattr(settings, "CLIP_ADAPTIVE_ENABLED", True)
                    hard_max_sec = float(getattr(settings, "CLIP_HARD_MAX_SEC", 180.0))

                    for i, seg in enumerate(selected_clips):
                        s_start = max(0.0, float(seg["start"]))
                        s_end = min(total_dur, float(seg["end"]))
                        if s_start >= total_dur - 5.0 or s_end <= s_start + 3.0:
                            log.warning("pipeline.skip_invalid_interval", s_start=s_start, s_end=s_end, total_dur=total_dur)
                            continue
                        clip_teaser = seg.get("teaser") if getattr(job, "enable_teaser", False) else None

                        if total_dur <= 45.0 and total_dur >= min_clip_sec:
                            # Vídeo curto de acervo (15s–45s): preserva integralmente sem cortar início/fim
                            s_start = 0.0
                            s_end = total_dur
                            dur = total_dur
                        elif adaptive_cut:
                            orig_s, orig_e = s_start, s_end
                            s_start, s_end, refine_reason = refine_clip_bounds(
                                s_start,
                                s_end,
                                segments,
                                total_dur,
                                target_duration=target_clip_len,
                                hard_max=hard_max_sec,
                                video_path=video_path,
                            )
                            dur = s_end - s_start
                            log.info(
                                "pipeline.clip_refined",
                                clip_index=i,
                                orig_start=round(orig_s, 2),
                                orig_end=round(orig_e, 2),
                                new_start=s_start,
                                new_end=s_end,
                                duration=round(dur, 2),
                                reason=refine_reason,
                            )
                        else:
                            # Snapping inteligente inicial de s_end caso o trecho termine no meio de uma frase
                            if segments:
                                s_end = min(total_dur, _find_best_cut_point(s_end, segments, total_dur, window_back=5.0, window_forward=8.0, video_path=video_path))

                            dur = s_end - s_start

                            effective_target = target_clip_len if is_monetize_target else max(30.0, target_clip_len)
                            if dur < effective_target:
                                needed = effective_target - dur

                                # Detecta se há vácuo de fala antes de s_start (música tema, abertura, etc.)
                                prior_segs = [s for s in (segments or []) if float(s.get("end", 0.0)) <= s_start + 0.3]
                                if prior_segs:
                                    last_prior = prior_segs[-1]
                                    gap_before = s_start - float(last_prior.get("end", 0.0))
                                    last_prior_start = float(last_prior.get("start", 0.0))
                                else:
                                    gap_before = s_start
                                    last_prior_start = 0.0

                                # Se gap_before > 2.5s: há vácuo/música/abertura antes. NÃO recua para trás!
                                if gap_before > 2.5:
                                    s_start = max(0.0, s_start - min(0.5, gap_before / 2.0))
                                    ideal_end = min(total_dur, s_start + effective_target)
                                    snapped_end = _find_best_cut_point(ideal_end, segments, total_dur, window_back=6.0, window_forward=10.0, video_path=video_path)
                                    s_end = snapped_end if (snapped_end > s_start + 45.0) else ideal_end
                                else:
                                    back_expand = min(needed / 2.0, max(0.0, s_start - last_prior_start))
                                    s_start = max(0.0, s_start - back_expand)

                                    remaining = effective_target - (s_end - s_start)
                                    if remaining > 0:
                                        ideal_end = min(total_dur, s_end + remaining)
                                        snapped_end = _find_best_cut_point(ideal_end, segments, total_dur, window_back=6.0, window_forward=10.0, video_path=video_path)
                                        s_end = snapped_end if (snapped_end > s_start + 45.0) else ideal_end

                                s_end = min(total_dur, s_end)
                                if s_end <= s_start + 3.0:
                                    s_start = max(0.0, s_end - effective_target)
                                dur = s_end - s_start

                        if dur <= 3.0 or dur < min_clip_sec:
                            log.warning("pipeline.skip_short_or_negative_clip", s_start=s_start, s_end=s_end, dur=dur)
                            continue

                        # Com corte adaptativo, só fatia se ultrapassar o teto rígido (180s). No legado, fatia > 90s.
                        split_threshold = hard_max_sec if adaptive_cut else 90.0
                        if auto_split_long and dur > split_threshold:
                            subparts = []
                            if dur < 125.0:
                                # Clipes entre 90s e 125s: mantém como 1 clipe único épico até a pausa de fala nos 88-90s
                                best_single_end = _find_best_cut_point(s_start + 88.0, segments, s_end, video_path=video_path)
                                if best_single_end <= s_start or (best_single_end - s_start) < 64.0:
                                    best_single_end = min(s_start + 89.5, s_end)
                                subparts.append((s_start, best_single_end))
                            else:
                                # Clipes longos (> 125s): fatia em partes equilibradas de ~72s sem gerar sobras nanicas
                                num_parts = max(2, int(round(dur / 72.0)))
                                target_part_len = dur / num_parts
                                c_start = s_start
                                for p_i in range(num_parts):
                                    if p_i == num_parts - 1:
                                        subparts.append((c_start, s_end))
                                    else:
                                        ideal_target = c_start + target_part_len
                                        cut = _find_best_cut_point(ideal_target, segments, s_end, video_path=video_path)
                                        if cut <= c_start or (cut - c_start) < 64.0:
                                            cut = min(c_start + target_part_len, s_end - 64.0)
                                        subparts.append((c_start, cut))
                                        c_start = cut

                            # Fusão de segurança: se a última parte ficou com menos de 64s, funde com a anterior
                            if len(subparts) > 1 and (subparts[-1][1] - subparts[-1][0]) < 64.0:
                                last_s, last_e = subparts.pop()
                                prev_s, _ = subparts.pop()
                                subparts.append((prev_s, last_e))

                            tot_sub = len(subparts)
                            use_parts = _should_include_part_numbers(job)
                            for p_num, (p_start, p_end) in enumerate(subparts, 1):
                                p_hook = hook
                                if getattr(job, "enable_hook", True) and use_parts and tot_sub > 1:
                                    if hook:
                                        p_hook = f"{hook} (PARTE {p_num}/{tot_sub})"
                                    else:
                                        p_hook = f"PARTE {p_num}/{tot_sub} 👀"

                                part_title = f"{job.generated_title} (Parte {p_num}/{tot_sub})" if (job.generated_title and use_parts and tot_sub > 1) else (job.generated_title or p_hook)
                                p_segs, p_camp_offset = _resolve_clip_lyrics_and_offset(
                                    niche, video_path, p_start, p_end, job_campaign_audio, segments
                                )
                                lukai_plats = [p.lower() for p in (getattr(job, "platforms", None) or ["tiktok", "instagram", "youtube"]) if lukai_templates and p.lower() in lukai_templates]
                                if lukai_templates and len(lukai_plats) > 1:
                                    base_out = cut_and_convert_to_vertical(
                                        video_path,
                                        p_start, p_end,
                                        f"{OUTPUT_DIR}/{job_id}_clip{clip_counter}_base.mp4",
                                        segments=None,
                                        subtitle_style="none",
                                        aspect_mode=asp_mode,
                                        hook_text=None,
                                        headline_text=None,
                                        jump_cut=False,
                                        enable_bgm=enable_bgm,
                                        speed_boost=speed_boost,
                                        horizontal_flip=horizontal_flip,
                                        watermark_text=None,
                                        cta_text=False,
                                        motion_overlay=job_motion_overlay,
                                        teaser_interval=None,
                                        punch_in=enable_punch_in,
                                        subtitle_theme=job_subtitle_theme,
                                        campaign_audio=job_campaign_audio,
                                        campaign_audio_offset=p_camp_offset,
                                    )
                                    adj_segs = _adjust_segments_for_clip(p_segs, p_start, p_end, speed_boost)
                                    out_file = str(_render_lukai_platform_variants(
                                        base_out, lukai_templates, lukai_plats, adj_segs, sub_style, speed_boost, hook_text=p_hook
                                    ))
                                else:
                                    single_tpl = lukai_templates[lukai_plats[0]] if (lukai_templates and lukai_plats) else None
                                    out_file = str(cut_and_convert_to_vertical(
                                        video_path,
                                        p_start, p_end,
                                        f"{OUTPUT_DIR}/{job_id}_clip{clip_counter}.mp4",
                                        segments=p_segs,
                                        subtitle_style=sub_style,
                                        aspect_mode=asp_mode,
                                        hook_text=p_hook,
                                        headline_text=part_title if enable_headline else None,
                                        jump_cut=jump_cut_enabled,
                                        enable_bgm=enable_bgm,
                                        speed_boost=speed_boost,
                                        horizontal_flip=horizontal_flip,
                                        watermark_text=watermark_text,
                                        cta_text=job_cta_text,
                                        motion_overlay=job_motion_overlay,
                                        teaser_interval=(clip_teaser if p_num == 1 else None),
                                        punch_in=enable_punch_in,
                                        subtitle_theme=job_subtitle_theme,
                                        campaign_audio=job_campaign_audio,
                                        campaign_audio_offset=p_camp_offset,
                                        frame_overlay=single_tpl,
                                    ))
                                output_files.append(out_file)
                                rendered_intervals.append({"start": round(float(p_start), 2), "end": round(float(p_end), 2)})
                                clip_counter += 1

                                if job.generated_title:
                                    part_metadata[clip_counter] = {
                                        "title": part_title,
                                        "caption": job.generated_caption,
                                    }
                        else:
                            clip_hook = hook
                            clip_title = job.generated_title
                            clip_caption = job.generated_caption
                            is_visual_football = any(k in niche.lower() for k in ("rafa_junior", "futebol_lances"))
                            if (segments or is_visual_football) and getattr(job, "enable_hook", True):
                                # Gera gancho, título e legenda específicos deste corte (inclusive i == 0 após ordenação/refino)
                                if not user_custom_hook:
                                    try:
                                        c_segs = [s for s in (segments or []) if s["end"] >= s_start and s["start"] <= s_end]
                                        c_text = " ".join(s.get("text", "") for s in c_segs)
                                        if c_text.strip() or is_visual_football:
                                            from services.ai_analyzer import generate_viral_copy
                                            c_copy = generate_viral_copy(
                                                c_text,
                                                niche_preset=niche,
                                                source_title=getattr(job, "source_title", None),
                                                video_path=str(video_path),
                                                clip_start=s_start,
                                                clip_end=s_end,
                                            )
                                            if c_copy.get("hook"):
                                                clip_hook = c_copy.get("hook")
                                            if c_copy.get("title"):
                                                clip_title = c_copy.get("title")
                                            if c_copy.get("caption"):
                                                clip_caption = c_copy.get("caption")
                                            if i == 0:
                                                job.hook_text = clip_hook
                                                job.generated_title = clip_title
                                                job.generated_caption = clip_caption
                                    except Exception as e_copy:
                                        log.warning("pipeline.clip_copy_failed", clip_index=i, error=str(e_copy)[:120])
                                        clip_hook = hook

                            headline_val = (clip_title or clip_hook) if enable_headline else None
                            c_render_segs, c_camp_offset = _resolve_clip_lyrics_and_offset(
                                niche, video_path, s_start, s_end, job_campaign_audio, segments
                            )
                            lukai_plats = [p.lower() for p in (getattr(job, "platforms", None) or ["tiktok", "instagram", "youtube"]) if lukai_templates and p.lower() in lukai_templates]
                            if lukai_templates and len(lukai_plats) > 1:
                                base_out = cut_and_convert_to_vertical(
                                    video_path,
                                    s_start, s_end,
                                    f"{OUTPUT_DIR}/{job_id}_clip{clip_counter}_base.mp4",
                                    segments=None,
                                    subtitle_style="none",
                                    aspect_mode=asp_mode,
                                    hook_text=None,
                                    headline_text=None,
                                    jump_cut=False,
                                    enable_bgm=enable_bgm,
                                    speed_boost=speed_boost,
                                    horizontal_flip=horizontal_flip,
                                    watermark_text=None,
                                    cta_text=False,
                                    motion_overlay=job_motion_overlay,
                                    teaser_interval=None,
                                    punch_in=enable_punch_in,
                                    subtitle_theme=job_subtitle_theme,
                                    campaign_audio=job_campaign_audio,
                                    campaign_audio_offset=c_camp_offset,
                                )
                                adj_segs = _adjust_segments_for_clip(c_render_segs, s_start, s_end, speed_boost)
                                out_file = str(_render_lukai_platform_variants(
                                    base_out, lukai_templates, lukai_plats, adj_segs, sub_style, speed_boost, hook_text=clip_hook
                                ))
                            else:
                                single_tpl = lukai_templates[lukai_plats[0]] if (lukai_templates and lukai_plats) else None
                                out_file = str(cut_and_convert_to_vertical(
                                    video_path,
                                    s_start, s_end,
                                    f"{OUTPUT_DIR}/{job_id}_clip{clip_counter}.mp4",
                                    segments=c_render_segs,
                                    subtitle_style=sub_style,
                                    aspect_mode=asp_mode,
                                    hook_text=clip_hook,
                                    headline_text=headline_val,
                                    jump_cut=jump_cut_enabled,
                                    enable_bgm=enable_bgm,
                                    speed_boost=speed_boost,
                                    horizontal_flip=horizontal_flip,
                                    watermark_text=watermark_text,
                                    cta_text=job_cta_text,
                                    motion_overlay=job_motion_overlay,
                                    teaser_interval=clip_teaser,
                                    punch_in=enable_punch_in,
                                    subtitle_theme=job_subtitle_theme,
                                    campaign_audio=job_campaign_audio,
                                    campaign_audio_offset=c_camp_offset,
                                    frame_overlay=single_tpl,
                                ))
                            output_files.append(out_file)
                            rendered_intervals.append({"start": round(float(s_start), 2), "end": round(float(s_end), 2)})
                            clip_counter += 1
                            if clip_title:
                                part_metadata[clip_counter] = {
                                    "title": clip_title,
                                    "caption": clip_caption,
                                }
                else:
                    await _set_status(session, job, JobStatus.processing)
                    sub_style = getattr(job, "subtitle_style", "none")
                    niche_seq = getattr(job, "niche_preset", "general") or "general"
                    asp_mode = _resolve_aspect_mode(niche_seq, getattr(job, "aspect_mode", "fill"))
                    enable_bgm = getattr(job, "enable_bgm", True)
                    speed_boost = float(getattr(job, "speed_boost", 1.03) or 1.03)
                    enable_headline = getattr(job, "enable_headline", True)
                    horizontal_flip = getattr(job, "horizontal_flip", False)
                    enable_punch_in = getattr(job, "enable_punch_in", True)
                    if enable_punch_in is None:
                        enable_punch_in = getattr(settings, "ENABLE_PUNCH_IN", True)
                    niche_seq = getattr(job, "niche_preset", "general") or "general"
                    watermark_text = _resolve_job_watermark_text(niche_seq, getattr(job, "watermark_text", None))
                    enable_cta_job = getattr(job, "enable_cta", True) if getattr(job, "enable_cta", None) is not None else True
                    job_cta_text = _resolve_job_cta_text(niche_seq, enable_cta_job, getattr(job, "cta_text", None))
                    job_buffer_profile = getattr(job, "buffer_profile", None)
                    lukai_templates = _resolve_lukai_templates(niche_seq, job_buffer_profile)
                    if lukai_templates:
                        job_cta_text = False
                        watermark_text = None
                        enable_headline = False
                    job_motion_overlay = _resolve_motion_overlay(niche_seq)
                    job_subtitle_theme = _resolve_subtitle_theme(niche_seq, job_buffer_profile)
                    job_campaign_audio = _resolve_campaign_audio(niche_seq, enable_bgm=bool(enable_bgm))

                    # 1. Transcreve vídeo para snapping inteligente e legendas
                    segs = None
                    try:
                        log.info("pipeline.transcription.start")
                        segs = transcribe_video(str(video_path))
                        if segs:
                            from services.ai_analyzer import translate_segments_to_pt
                            segs = translate_segments_to_pt(segs)
                    except Exception as e:
                        log.warning("pipeline.transcription.failed", error=str(e))

                    # 2. Planeja intervalos com corte inteligente nas falas e cenas
                    total_dur = _probe_duration(video_path)
                    max_p = getattr(job, "max_clips", None)
                    # Hard limit de segurança (máximo 10 partes) se não definido ou 0
                    effective_max = min(int(max_p), 10) if (max_p and int(max_p) > 0) else 10
                    intervals = plan_part_intervals(total_dur, job.part_duration, segments=segs, max_parts=effective_max, video_path=video_path)
                    total_parts = len(intervals)

                    # 3. Copies individuais e ganchos contextuais em lote via IA (1 única chamada)
                    enable_hook = getattr(job, "enable_hook", True)
                    custom_hook = job.hook_text if enable_hook else False

                    parts_info = []
                    if segs and enable_hook and not getattr(job, "hook_text", None):
                        for start, end, idx in intervals:
                            p_segs = [s for s in segs if s["end"] > start and s["start"] < end]
                            p_text = " ".join(s.get("text", "") for s in p_segs)
                            parts_info.append({"idx": idx, "text": p_text})

                    niche = getattr(job, "niche_preset", "general") or "general"
                    from services.ai_analyzer import generate_batch_parts_copy
                    batch_meta = generate_batch_parts_copy(parts_info, niche_preset=niche) if parts_info else {}
                    part_metadata.update(batch_meta)

                    if batch_meta:
                        p1 = batch_meta.get(1, {})
                        if not job.generated_title:
                            job.generated_title = p1.get("title")
                        if not job.hook_text:
                            job.hook_text = p1.get("hook")
                        if not job.generated_caption:
                            if len(batch_meta) > 1:
                                parts_copies = []
                                for idx in sorted(batch_meta.keys()):
                                    p_data = batch_meta[idx]
                                    p_t = p_data.get("title") or f"Parte {idx}"
                                    p_c = p_data.get("caption") or ""
                                    parts_copies.append(f"🎬 [PARTE {idx} — {p_t}]\n{p_c}")
                                job.generated_caption = ("\n\n" + ("=" * 40) + "\n\n").join(parts_copies)
                            else:
                                job.generated_caption = p1.get("caption")

                    use_parts_seq = _should_include_part_numbers(job)
                    part_hooks = []
                    for _, _, idx in intervals:
                        if custom_hook:
                            p_hook = custom_hook
                        elif idx in batch_meta and batch_meta[idx].get("hook"):
                            p_hook = batch_meta[idx]["hook"]
                        else:
                            p_hook = f"PARTE {idx} 🔥" if use_parts_seq else "OLHA ISSO! 🔥"
                        part_hooks.append(p_hook if enable_hook else False)

                    part_headlines = None
                    if enable_headline:
                        part_headlines = [
                            part_metadata.get(idx, {}).get("title") or job.generated_title or (f"PARTE {idx} 🔥" if use_parts_seq else "DESTAQUE 🔥")
                            for _, _, idx in intervals
                        ]

                    # No modo sequencial, desativa jump-cut (preserva fluidez contínua e economiza 50% de CPU)
                    sequential_jump_cut = False

                    lukai_plats = [p.lower() for p in (getattr(job, "platforms", None) or ["tiktok", "instagram", "youtube"]) if lukai_templates and p.lower() in lukai_templates]
                    if lukai_templates and len(lukai_plats) > 1:
                        base_parts = split_into_parts(
                            video_path, f"{job_id}_base", job.part_duration,
                            segments=None,
                            subtitle_style="none",
                            aspect_mode=asp_mode,
                            hook_texts=None,
                            hook_text=False,
                            headline_texts=None,
                            headline_text=None,
                            enable_bgm=enable_bgm,
                            speed_boost=speed_boost,
                            horizontal_flip=horizontal_flip,
                            watermark_text=None,
                            max_parts=effective_max,
                            jump_cut=sequential_jump_cut,
                            cta_text=False,
                            motion_overlay=job_motion_overlay,
                            punch_in=enable_punch_in,
                            subtitle_theme=job_subtitle_theme,
                            campaign_audio=job_campaign_audio,
                            niche_preset=niche_seq,
                        )
                        output_files = []
                        for p_idx_arr, base_p in enumerate(base_parts):
                            iv_s, iv_e, _ = intervals[p_idx_arr]
                            adj_segs = _adjust_segments_for_clip(segs, iv_s, iv_e, speed_boost)
                            p_hook_val = (part_hooks[p_idx_arr] if (enable_hook and p_idx_arr < len(part_hooks)) else None) or None
                            if p_hook_val is False:
                                p_hook_val = None
                            clean_base = base_p.rename(base_p.with_name(f"{job_id}_part{p_idx_arr+1:03d}_base.mp4"))
                            final_p = _render_lukai_platform_variants(
                                clean_base, lukai_templates, lukai_plats, adj_segs, sub_style, speed_boost, hook_text=p_hook_val
                            )
                            output_files.append(str(final_p))
                    else:
                        single_tpl = lukai_templates[lukai_plats[0]] if (lukai_templates and lukai_plats) else None
                        output_files = [str(p) for p in split_into_parts(
                            video_path, job_id, job.part_duration,
                            segments=segs,
                            subtitle_style=sub_style,
                            aspect_mode=asp_mode,
                            hook_texts=part_hooks if enable_hook else None,
                            hook_text=custom_hook,
                            headline_texts=part_headlines,
                            headline_text=job.generated_title if enable_headline else None,
                            enable_bgm=enable_bgm,
                            speed_boost=speed_boost,
                            horizontal_flip=horizontal_flip,
                            watermark_text=watermark_text,
                            max_parts=effective_max,
                            jump_cut=sequential_jump_cut,
                            cta_text=job_cta_text,
                            motion_overlay=job_motion_overlay,
                            punch_in=enable_punch_in,
                            subtitle_theme=job_subtitle_theme,
                            campaign_audio=job_campaign_audio,
                            niche_preset=niche_seq,
                            frame_overlay=single_tpl,
                        )]

                log.info("pipeline.processing.done", clips=len(output_files))
                if is_highlights and rendered_intervals:
                    job.clip_intervals = rendered_intervals
                if not output_files:
                    raise RuntimeError("Nenhum corte pôde ser gerado a partir deste vídeo.")

                # Purge imediato do vídeo fonte bruto (economia de 98% de espaço no disco)
                try:
                    if video_path and video_path.exists() and job.source_type in ("youtube", "url", "google_drive"):
                        freed_mb = round(video_path.stat().st_size / (1024 * 1024), 1)
                        video_path.unlink(missing_ok=True)
                        log.info("pipeline.raw_video_purged", freed_mb=freed_mb)
                except Exception as e:
                    log.warning("pipeline.raw_video_purge_failed", error=str(e))

                # ── 3. Armazenamento e Sincronização dos Cortes ────────
                try:
                    from services.storage import upload_to_r2, is_r2_configured
                    if is_r2_configured():
                        r2_urls = []
                        for f in output_files:
                            url_res = upload_to_r2(f)
                            r2_urls.append(url_res or f)
                        job.output_files = r2_urls
                        log.info("pipeline.storage.r2_synced", count=len(r2_urls))
                    else:
                        job.output_files = output_files
                except Exception as e:
                    log.warning("pipeline.storage.r2_failed", error=str(e))
                    job.output_files = output_files

                # ── 4. Publicação ou Fila de Aprovação (Human-in-the-Loop) ──
                requires_approval = getattr(job, "requires_approval", True)
                approval_status = getattr(job, "approval_status", "pending")
                should_auto_publish = (not requires_approval) or (approval_status == "approved")

                effective_platforms = _resolve_effective_platforms(job.platforms, job)
                if should_auto_publish and effective_platforms:
                    await _set_status(session, job, JobStatus.publishing)
                    total_parts = len(output_files)
                    use_part_numbers = _should_include_part_numbers(job)

                    publish_success_count = 0
                    for platform in effective_platforms:
                        for idx, file_path in enumerate(output_files, 1):
                            part_meta = part_metadata.get(idx)
                            part_no = idx if (use_part_numbers and (not is_highlights or total_parts > 1)) else None
                            tot_no = total_parts if (use_part_numbers and (not is_highlights or total_parts > 1)) else None
                            if part_meta:
                                p_title = part_meta.get("title") or job.generated_title
                                p_caption = part_meta.get("caption") or job.generated_caption
                            else:
                                p_title, p_caption = _extract_part_copy(job.generated_caption, job.generated_title, idx, total_parts)
                            res = await _publish(
                                platform,
                                file_path,
                                job,
                                log,
                                part_index=part_no,
                                total_parts=tot_no,
                                part_title=p_title,
                                part_caption=p_caption,
                            )
                            if res is not None:
                                publish_success_count += 1
                    if publish_success_count > 0:
                        job.approval_status = "published"
                        log.info("pipeline.auto_published", platforms=effective_platforms, success_count=publish_success_count)
                    else:
                        job.approval_status = "pending"
                        job.error_message = "Falha na publicação automática. Tente publicar manualmente após revisar."
                        log.error("pipeline.auto_publish_all_failed", platforms=effective_platforms)
                else:
                    job.approval_status = "pending"
                    log.info("pipeline.awaiting_user_approval", job_id=job.id, clips=len(output_files))

                # ── 5. Concluído ──────────────────────────────────
                session.add(job)
                await session.commit()
                await _set_status(session, job, JobStatus.done)
                log.info("pipeline.done")

                # Limpeza imediata do arquivo bruto temporário para não saturar disco
                try:
                    if video_path and video_path.exists():
                        video_path.unlink(missing_ok=True)
                        log.info("pipeline.cleanup.raw_video_deleted", path=str(video_path))
                except Exception:
                    pass

            except Exception as exc:
                try:
                    await session.refresh(job)
                    if job.status == JobStatus.cancelled:
                        log.info("pipeline.aborted", reason="cancelled_by_user")
                        return
                except Exception:
                    pass
                log.error("pipeline.failed", error=str(exc))
                job.error_message = str(exc)
                await _set_status(session, job, JobStatus.failed)
                task.retry(exc=exc)
    finally:
        await engine.dispose()


async def _set_status(session, job: Job, status: JobStatus):
    try:
        from sqlalchemy import select
        res = await session.execute(select(Job.status).where(Job.id == job.id))
        current_status = res.scalar_one_or_none()
        if current_status == JobStatus.cancelled:
            job.status = JobStatus.cancelled
            return
    except Exception:
        pass
    job.status = status
    session.add(job)
    await session.commit()


def _resolve_effective_platforms(platforms: list[str] | None, job: Job) -> list[str]:
    """Retorna sempre 'buffer' se qualquer publicação for solicitada ou job aprovado."""
    if platforms:
        return ["buffer"]
    if getattr(job, "buffer_profile", None) or getattr(job, "approval_status", None) in ("approved", "publishing", "published"):
        return ["buffer"]
    return ["buffer"]


def _extract_part_copy(full_caption: str | None, default_title: str | None, part_idx: int, total_parts: int) -> tuple[str | None, str | None]:
    """
    Extrai o título e a legenda específica da parte part_idx (1-indexed) de um job multi-partes.
    Evita duplicação ou envio do bloco total para todos os cortes.
    """
    if not full_caption:
        return default_title, None
    if total_parts <= 1:
        return default_title, full_caption.strip()

    import re
    blocks = re.split(r'\n*={10,}\n*', full_caption.strip())
    target_block = None
    if len(blocks) >= part_idx:
        target_block = blocks[part_idx - 1].strip()
    else:
        pattern = rf'(?:🎬\s*)?\[PARTE\s*{part_idx}[^\]]*\](.*?)(?=(?:🎬\s*)?\[PARTE\s*\d+|$)'
        m = re.search(pattern, full_caption, flags=re.DOTALL | re.IGNORECASE)
        if m:
            target_block = m.group(0).strip()
        else:
            target_block = full_caption.strip()

    if not target_block:
        return default_title, full_caption.strip()

    part_title = default_title
    title_match = re.search(r'\[PARTE\s*\d+\s*[-—:]\s*([^\]]+)\]', target_block, flags=re.IGNORECASE)
    if title_match:
        part_title = title_match.group(1).strip()

    cleaned_caption = re.sub(r'^(?:🎬\s*)?\[PARTE\s*\d+[^\]]*\]\s*', '', target_block, flags=re.IGNORECASE).strip()
    return part_title, cleaned_caption or target_block


async def _publish(
    platform: str,
    file_path: str,
    job: Job,
    log,
    part_index: int | None = None,
    total_parts: int | None = None,
    part_title: str | None = None,
    part_caption: str | None = None,
):
    log.info("pipeline.publish.start", platform="buffer", file=file_path, part=part_index)
    pub_result = None
    try:
        pub_result = await publish_buffer_gateway(
            file_path, job,
            part_index=part_index, total_parts=total_parts,
            part_title=part_title, part_caption=part_caption,
        )

        if pub_result:
            try:
                import json
                existing = []
                if getattr(job, "platform_post_ids", None):
                    try:
                        existing = json.loads(job.platform_post_ids)
                    except Exception:
                        existing = []

                results_list = pub_result.get("results")
                if isinstance(results_list, list) and results_list:
                    for r in results_list:
                        existing.append({
                            "platform": r.get("service") or "buffer",
                            "post_id": str(r.get("post_id")) if r.get("post_id") else None,
                            "file": file_path,
                            "part_index": part_index,
                        })
                else:
                    post_id = (
                        pub_result.get("id")
                        or pub_result.get("post_id")
                        or pub_result.get("update_id")
                        or (pub_result.get("updates", [{}])[0].get("id") if isinstance(pub_result.get("updates"), list) and pub_result.get("updates") else None)
                    )
                    existing.append({
                        "platform": "buffer",
                        "post_id": str(post_id) if post_id else None,
                        "file": file_path,
                        "part_index": part_index,
                    })
                job.platform_post_ids = json.dumps(existing)
            except Exception as e:
                log.warning("pipeline.publish.record_post_id_error", error=str(e))
    except Exception as e:
        log.error("pipeline.publish.error", platform="buffer", error=str(e))
    return pub_result


@celery_app.task(
    name="workers.pipeline_task.publish_job_task",
    bind=True,
    max_retries=2,
    default_retry_delay=60,
)
def publish_job_task(self, job_id: str, selected_clips: list[int] | None = None):
    """Dispara a publicação de um job previamente aprovado pelo usuário."""
    import asyncio
    asyncio.run(_publish_job_async(self, job_id, selected_clips=selected_clips))


@celery_app.task(
    name="workers.pipeline_task.kill_switch_task",
    bind=True,
    max_retries=1,
)
def kill_switch_task(self, job_id: str, reason: str = "Takedown / Kill Switch acionado"):
    """Exclui postagens remotas no Buffer / Instagram e cancela o Job imediatamente."""
    import asyncio
    asyncio.run(_kill_switch_async(self, job_id, reason))


async def _kill_switch_async(task: Task, job_id: str, reason: str):
    import json
    from models.database import engine, AsyncSessionLocal
    from services.publishers.buffer_gateway import delete_buffer_gateway_post

    log = logger.bind(job_id=job_id)
    log.info("kill_switch.start", reason=reason)

    try:
        async with AsyncSessionLocal() as session:
            job = await session.get(Job, job_id)
            if not job:
                log.warning("kill_switch.job_not_found")
                return

            post_records = []
            if getattr(job, "platform_post_ids", None):
                try:
                    post_records = json.loads(job.platform_post_ids)
                except Exception:
                    post_records = []

            for rec in post_records:
                plat = rec.get("platform", "").lower()
                pid = rec.get("post_id")
                if not pid:
                    continue
                try:
                    await delete_buffer_gateway_post(str(pid))
                    log.info("kill_switch.deleted_remote", platform=plat, post_id=pid)
                except Exception as e:
                    log.error("kill_switch.delete_failed", platform=plat, post_id=pid, error=str(e))

            job.status = JobStatus.cancelled
            job.approval_status = "removed_by_takedown"
            job.error_message = f"Conteúdo removido pelo Kill Switch. Motivo: {reason}"
            await session.commit()
            log.info("kill_switch.completed")
    finally:
        await engine.dispose()


async def _publish_job_async(task: Task, job_id: str, selected_clips: list[int] | None = None):
    from models.database import engine, AsyncSessionLocal
    try:
        async with AsyncSessionLocal() as session:
            job = await session.get(Job, job_id)
            if not job:
                logger.warning("publish_job.not_found", job_id=job_id)
                return

            log = logger.bind(job_id=job_id)
            if not job.output_files:
                log.warning("publish_job.no_output_files")
                return

            effective_platforms = _resolve_effective_platforms(job.platforms, job)
            if not effective_platforms:
                log.warning("publish_job.no_effective_platforms", platforms=job.platforms)
                job.approval_status = "approved"
                job.error_message = "Nenhuma plataforma de publicação configurada ou disponível."
                await _set_status(session, job, JobStatus.failed)
                return

            await _set_status(session, job, JobStatus.publishing)
            if selected_clips is not None:
                files_to_publish = [job.output_files[i] for i in selected_clips if 0 <= i < len(job.output_files)]
                if not files_to_publish:
                    files_to_publish = list(job.output_files)
            else:
                files_to_publish = list(job.output_files)
            total_parts = len(files_to_publish)
            use_part_numbers = _should_include_part_numbers(job)

            success_count = 0
            for platform in effective_platforms:
                for idx, file_path in enumerate(files_to_publish, 1):
                    part_no = idx if (use_part_numbers and total_parts > 1) else None
                    tot_no = total_parts if (use_part_numbers and total_parts > 1) else None
                    p_title, p_caption = _extract_part_copy(
                        job.generated_caption, job.generated_title, idx, total_parts
                    )
                    res = await _publish(
                        platform,
                        file_path,
                        job,
                        log,
                        part_index=part_no,
                        total_parts=tot_no,
                        part_title=p_title,
                        part_caption=p_caption,
                    )
                    if res:
                        success_count += 1

            if success_count > 0:
                job.approval_status = "published"
                job.error_message = None
                await _set_status(session, job, JobStatus.done)
                log.info("publish_job.completed", success_count=success_count)
            else:
                job.approval_status = "approved"
                job.error_message = "Falha ao enviar para o Buffer Gateway (serviço retornou erro)."
                await _set_status(session, job, JobStatus.failed)
                log.error("publish_job.failed_all")
    finally:
        await engine.dispose()


@celery_app.task(
    name="workers.pipeline_task.watch_channels_task",
    bind=True,
    max_retries=1,
)
def watch_channels_task(self):
    """
    Verifica periodicamente se canais autorizados da Whitelist postaram episódios novos.
    Aplica carência mínima e trava de segurança de fila para não lotar o disco.
    """
    import asyncio
    from models.database import engine, AsyncSessionLocal
    from services.channel_watcher import run_channel_watcher

    async def _run():
        try:
            async with AsyncSessionLocal() as session:
                enqueued = await run_channel_watcher(session)
                logger.info("watch_channels_task.finished", count=len(enqueued))
        finally:
            await engine.dispose()

    asyncio.run(_run())


@celery_app.task(
    name="workers.pipeline_task.cleanup_old_files_task",
    bind=True,
    max_retries=1,
)
def cleanup_old_files_task(self):
    """
    Auto-Purge periódico: remove temporários órfãos e arquivos de cortes rejeitados ou antigos (> 7 dias).
    """
    import time
    from pathlib import Path
    from config import settings

    logger.info("cleanup_old_files_task.start")
    freed_bytes = 0

    # 1. Limpa /tmp órfãos com mais de 1 hora e fragmentos com mais de 15 min
    tmp_dir = Path(settings.VIDEO_TMP_DIR)
    if tmp_dir.exists():
        now = time.time()
        for f in tmp_dir.iterdir():
            try:
                if f.is_file():
                    age = now - f.stat().st_mtime
                    is_frag = f.name.endswith(".part") or ".temp" in f.name or "Frag" in f.name
                    if is_frag and age > 900:  # 15 minutos para downloads interrompidos
                        freed_bytes += f.stat().st_size
                        f.unlink(missing_ok=True)
                    elif age > 3600:  # 1 hora para vídeos brutos antigos
                        freed_bytes += f.stat().st_size
                        f.unlink(missing_ok=True)
            except Exception:
                pass

    # 2. Limpa saídas antigas (> 3 dias)
    out_dir = Path(settings.VIDEO_OUTPUT_DIR)
    if out_dir.exists():
        now = time.time()
        for f in out_dir.iterdir():
            try:
                if f.is_file() and (now - f.stat().st_mtime) > (3 * 86400):
                    freed_bytes += f.stat().st_size
                    f.unlink(missing_ok=True)
            except Exception:
                pass

    logger.info("cleanup_old_files_task.finished", freed_mb=round(freed_bytes / (1024 * 1024), 2))


