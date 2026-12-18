from pathlib import Path
import httpx
import structlog
from config import settings

from services.publishers.compliance import format_compliance_caption

logger = structlog.get_logger("buffer_gateway")


async def publish_buffer_gateway(
    file_path: str,
    job,
    part_index: int | None = None,
    total_parts: int | None = None,
    part_title: str | None = None,
    part_caption: str | None = None,
) -> dict:
    """
    Envia o corte final gerado para o Buffer Gateway (FastAPI).
    O Gateway cuida do upload para o Cloudinary CDN e disparo para a API GraphQL do Buffer.
    """
    log = logger.bind(job_id=getattr(job, "id", None), file=file_path)
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de vídeo não encontrado: {file_path}")

    raw_caption = part_caption or getattr(job, "generated_caption", None) or getattr(job, "caption", None)
    job_niche = (getattr(job, "niche_preset", "") or "").lower()
    is_nobre = "nobre" in job_niche
    is_befitway = "befitway" in job_niche
    is_rafa_junior = "rafa_junior" in job_niche
    is_sicoob = "sicoob" in job_niche
    is_podpah_realoficial = "podpah_realoficial" in job_niche or "realoficial" in job_niche
    is_ai_predictions = "ai_predictions" in job_niche or "augmented" in job_niche
    is_jon_vlogs = "jon_vlogs" in job_niche or "jonvlogs" in job_niche or "jonvlog" in job_niche
    is_robozinho = "robozinho" in job_niche
    is_perfeitos_mentirosos = "perfeitos_mentirosos" in job_niche or "perfeitosmentirosos" in job_niche

    if is_perfeitos_mentirosos:
        resolved_category = "campanha_perfeitos_mentirosos"
    elif is_robozinho:
        resolved_category = "campanha_robozinho19"
    elif is_jon_vlogs:
        resolved_category = "campanha_jon_vlogs"
    elif is_ai_predictions:
        resolved_category = "campanha_ai_predictions_2027"
    elif is_podpah_realoficial:
        resolved_category = "campanha_podpah_realoficial"
    elif is_sicoob:
        resolved_category = "campanha_sicoob"
    elif is_nobre:
        resolved_category = "campanha_nobre_investidor"
    elif is_befitway:
        resolved_category = "campanha_befitway"
    elif is_rafa_junior:
        resolved_category = "campanha_rafa_junior"
    elif "achismos" in job_niche:
        resolved_category = "campanha_achismos"
    elif any(k in job_niche for k in ("toguro", "slimex", "shape_inexplicavel")):
        resolved_category = "campanha_autoclipper"
    else:
        resolved_category = getattr(job, "category", "podcast_oficial")

    def _make_caption(svc: str | None = None) -> str:
        return format_compliance_caption(
            base_caption=raw_caption,
            channel_name=getattr(job, "channel_name", None),
            channel_handle=getattr(job, "channel_handle", None),
            source_url=getattr(job, "source_url", None),
            part_index=part_index,
            total_parts=total_parts,
            include_urls=True,
            category=resolved_category,
            niche_preset=job_niche,
            target_service=svc,
        )

    video_title = part_title or getattr(job, "generated_title", None) or "Clipe que Vale #Shorts"
    if part_index:
        part_tag = f" - Parte {part_index}" + (f"/{total_parts}" if total_parts else "")
        if f"Parte {part_index}" not in video_title:
            video_title = f"{video_title}{part_tag}"
    if is_robozinho and "#publi" not in video_title.lower():
        video_title = f"#publi {video_title}".strip()

    base_gateway_url = settings.BUFFER_GATEWAY_URL.rstrip("/")
    url_file = f"{base_gateway_url}/api/v1/publish-file"
    url_json = f"{base_gateway_url}/api/v1/publish"

    headers = {
        "X-API-Key": settings.BUFFER_GATEWAY_API_KEY,
    }

    profile_name = getattr(job, "buffer_profile", None) or getattr(settings, "BUFFER_GATEWAY_PROFILE", "clipe-que-vale")
    publish_mode = getattr(job, "publish_mode", None) or getattr(settings, "BUFFER_GATEWAY_MODE", "shareNow")
    due_at = getattr(job, "due_at", None)
    if publish_mode in ("scheduled", "customScheduled") or due_at:
        mode_val = "customScheduled"
    elif publish_mode == "addToQueue":
        mode_val = "addToQueue"
    else:
        mode_val = "shareNow"

    target_services = getattr(settings, "BUFFER_GATEWAY_DEFAULT_SERVICES", "tiktok,instagram,youtube")
    # Campanha Nobre Investidor foca nas 2 redes oficiais da campanha (Instagram e YouTube)
    if is_nobre:
        target_services = "instagram,youtube"
    # Copa dos Cortes do Robozinho19 (Cut.Pro): exclusivamente TikTok e YouTube Shorts
    elif is_robozinho:
        target_services = "tiktok,youtube"
    # Campeonato Podpah 4.0 / AI Predictions (Real Oficial) / Jon Vlogs (Cut.Pro) / Perfeitos Mentirosos (AutoClipper): TikTok, Instagram e YouTube
    elif is_podpah_realoficial or is_ai_predictions or is_jon_vlogs or is_perfeitos_mentirosos:
        target_services = "tiktok,instagram,youtube"
    # Séries, cinema e conteúdo bíblico (The Chosen) focam exclusivamente em TikTok e Instagram
    elif any(k in job_niche for k in ("series", "serie", "mentalista", "cinema", "filme", "suspense", "drama", "biblico", "chosen", "faith", "religioso", "jesus", "gospel")):
        target_services = "tiktok,instagram"

    job_plats = getattr(job, "platforms", None)
    if job_plats:
        valid_services = [s.lower() for s in job_plats if s.lower() in ("tiktok", "instagram", "youtube", "facebook")]
        if valid_services:
            target_services = ",".join(valid_services)

    enable_cover = getattr(job, "enable_cover", True) if getattr(job, "enable_cover", None) is not None else True

    # Campanhas com @ diferente entre YouTube e Instagram/TikTok:
    # - Nobre Investidor: @umnobreinvestidor (IG) vs @nobreinvestidor (YT)
    # - BeFitWay: @befitway (IG/TikTok) vs @BeFitWay (YT)
    # - Rafa & Junior: @rafaejunioroficial (IG/TikTok) vs @RafaeJunior (YT)
    # - Robozinho19 (Cut.Pro): @michael19robozinho (TikTok) vs @m19robozinho (YT)
    # - Perfeitos Mentirosos (Prime Video): @primevideobr (TikTok/IG) vs @PrimeVideoBR (YT)
    # Quando ambas as redes estiverem ativas, faz upload único do arquivo no 1º disparo e reutiliza media_url no 2º.
    ai_disclosure_flag = not is_perfeitos_mentirosos
    svc_list = [s.strip().lower() for s in target_services.split(",") if s.strip()]
    if (is_nobre or is_befitway or is_rafa_junior or is_robozinho or is_perfeitos_mentirosos) and "youtube" in svc_list and any(s != "youtube" for s in svc_list):
        non_yt_group = [s for s in svc_list if s != "youtube"]
        yt_group = ["youtube"]
        non_yt_key = "tiktok" if is_robozinho else "instagram"
        dispatch_groups = [
            (non_yt_key, non_yt_group, _make_caption(non_yt_key)),
            ("youtube", yt_group, _make_caption("youtube")),
        ]
        combined_results = []
        total_dispatched = 0
        shared_media_url = None
        last_provider = None
        all_success = True

        async with httpx.AsyncClient(timeout=180.0) as client:
            for idx_grp, (grp_key, grp_svcs, grp_caption) in enumerate(dispatch_groups):
                log.info(
                    "buffer_gateway.upload.start",
                    url=url_file if (idx_grp == 0 or not shared_media_url) else url_json,
                    profile=profile_name,
                    title=video_title,
                    services=",".join(grp_svcs),
                    campaign_group=grp_key,
                    publish_mode=publish_mode,
                    due_at=due_at,
                )

                if idx_grp == 0 or not shared_media_url:
                    form_data = {
                        "text": grp_caption,
                        "title": video_title,
                        "project_id": profile_name,
                        "profile": profile_name,
                        "services": ",".join(grp_svcs),
                        "mode": mode_val,
                        "ai_disclosure": "true" if ai_disclosure_flag else "false",
                        "compress": "true",
                    }
                    if enable_cover:
                        form_data["thumbnail_offset"] = str(getattr(settings, "COVER_OFFSET_MS", 1000))
                    if due_at:
                        form_data["due_at"] = str(due_at)
                        form_data["mode"] = "customScheduled"

                    with open(path, "rb") as f:
                        files = {"file": (path.name, f, "video/mp4")}
                        resp = await client.post(url_file, headers=headers, data=form_data, files=files)
                else:
                    json_payload = {
                        "text": grp_caption,
                        "title": video_title,
                        "project_id": profile_name,
                        "profile": profile_name,
                        "services": grp_svcs,
                        "media_url": shared_media_url,
                        "media_type": "video",
                        "mode": "customScheduled" if due_at else mode_val,
                        "ai_disclosure": ai_disclosure_flag,
                    }
                    if enable_cover:
                        json_payload["thumbnail_offset"] = int(getattr(settings, "COVER_OFFSET_MS", 1000))
                    if due_at:
                        json_payload["due_at"] = str(due_at)

                    resp = await client.post(url_json, headers=headers, json=json_payload)

                if resp.status_code >= 400:
                    log.error(
                        "buffer_gateway.upload.failed",
                        status=resp.status_code,
                        campaign_group=grp_key,
                        response=resp.text,
                    )
                    resp.raise_for_status()

                grp_res = resp.json()
                if not shared_media_url and grp_res.get("media_url"):
                    shared_media_url = grp_res.get("media_url")
                last_provider = grp_res.get("provider") or last_provider
                all_success = all_success and bool(grp_res.get("success", True))
                total_dispatched += int(grp_res.get("channels_dispatched", 0) or 0)
                if isinstance(grp_res.get("results"), list):
                    combined_results.extend(grp_res["results"])

        merged_result = {
            "success": all_success,
            "media_url": shared_media_url,
            "channels_dispatched": total_dispatched,
            "results": combined_results,
            "message": f"{total_dispatched} canal(is) disparado(s) com marcações por rede.",
            "provider": last_provider,
        }
        log.info("buffer_gateway.upload.success", result=merged_result)
        return merged_result

    # Disparo por variante de plataforma (ex: LukAI Cortes com template CTA específico por rede)
    svc_list = [s.strip().lower() for s in target_services.split(",") if s.strip()]
    platform_variants = {
        svc: path.with_name(f"{path.stem}_{svc}{path.suffix}")
        for svc in svc_list
        if path.with_name(f"{path.stem}_{svc}{path.suffix}").exists()
    }
    if len(svc_list) > 1 and platform_variants:
        combined_results = []
        total_dispatched = 0
        last_provider = None
        all_success = True
        last_media_url = None
        async with httpx.AsyncClient(timeout=180.0) as client:
            for svc in svc_list:
                svc_path = platform_variants.get(svc, path)
                svc_caption = _make_caption(svc)
                form_data = {
                    "text": svc_caption,
                    "title": video_title,
                    "project_id": profile_name,
                    "profile": profile_name,
                    "services": svc,
                    "mode": mode_val,
                    "ai_disclosure": "true" if ai_disclosure_flag else "false",
                    "compress": "true",
                }
                if enable_cover:
                    form_data["thumbnail_offset"] = str(getattr(settings, "COVER_OFFSET_MS", 1000))
                if due_at:
                    form_data["due_at"] = str(due_at)
                    form_data["mode"] = "customScheduled"

                log.info(
                    "buffer_gateway.upload.start",
                    url=url_file,
                    profile=profile_name,
                    services=svc,
                    variant_file=svc_path.name,
                )
                with open(svc_path, "rb") as f:
                    files = {"file": (svc_path.name, f, "video/mp4")}
                    resp = await client.post(url_file, headers=headers, data=form_data, files=files)
                if resp.status_code >= 400:
                    log.error("buffer_gateway.upload.failed", status=resp.status_code, service=svc, response=resp.text)
                    resp.raise_for_status()
                svc_res = resp.json()
                last_media_url = svc_res.get("media_url") or last_media_url
                last_provider = svc_res.get("provider") or last_provider
                all_success = all_success and bool(svc_res.get("success", True))
                total_dispatched += int(svc_res.get("channels_dispatched", 0) or 0)
                if isinstance(svc_res.get("results"), list):
                    combined_results.extend(svc_res["results"])

        merged = {
            "success": all_success,
            "media_url": last_media_url,
            "channels_dispatched": total_dispatched,
            "results": combined_results,
            "message": f"{total_dispatched} canal(is) disparado(s) com template dedicado por rede.",
            "provider": last_provider,
        }
        log.info("buffer_gateway.upload.success", result=merged)
        return merged

    # Disparo padrão (rede única ou redes com a mesma legenda)
    single_svc = svc_list[0] if len(svc_list) == 1 else None
    caption = _make_caption(single_svc)

    data = {
        "text": caption,
        "title": video_title,
        "project_id": profile_name,
        "profile": profile_name,
        "services": target_services,
        "mode": mode_val,
        "ai_disclosure": "true" if ai_disclosure_flag else "false",
        "compress": "true",
    }
    if enable_cover:
        data["thumbnail_offset"] = str(getattr(settings, "COVER_OFFSET_MS", 1000))
    if due_at:
        data["due_at"] = str(due_at)
        data["mode"] = "customScheduled"

    log.info(
        "buffer_gateway.upload.start",
        url=url_file,
        profile=profile_name,
        title=video_title,
        publish_mode=publish_mode,
        due_at=due_at,
    )

    async with httpx.AsyncClient(timeout=180.0) as client:
        with open(path, "rb") as f:
            files = {
                "file": (path.name, f, "video/mp4"),
            }
            resp = await client.post(url_file, headers=headers, data=data, files=files)

        if resp.status_code >= 400:
            log.error(
                "buffer_gateway.upload.failed",
                status=resp.status_code,
                response=resp.text,
            )
            resp.raise_for_status()

        result = resp.json()
        log.info("buffer_gateway.upload.success", result=result)
        return result


async def delete_buffer_gateway_post(post_id: str) -> bool:
    """Solicita remoção imediata do post via Buffer Gateway (Kill Switch)."""
    if not post_id or not settings.BUFFER_GATEWAY_URL:
        return False

    url = f"{settings.BUFFER_GATEWAY_URL.rstrip('/')}/api/v1/posts/{post_id}"
    headers = {
        "X-API-Key": settings.BUFFER_GATEWAY_API_KEY,
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.delete(url, headers=headers)
            if resp.status_code in (200, 204, 404):
                logger.info("buffer_gateway.delete.success", post_id=post_id)
                return True
            logger.warning("buffer_gateway.delete.warn", post_id=post_id, status=resp.status_code)
            return False
    except Exception as e:
        logger.error("buffer_gateway.delete.error", post_id=post_id, error=str(e))
        return False


def _build_caption(job, part_index: int | None = None, total_parts: int | None = None) -> str:
    """Gera legenda e hashtags adequadas para o corte viral."""
    custom_caption = getattr(job, "caption", None)
    if custom_caption:
        base = custom_caption
    else:
        tags = ["#cortes", "#viral", "#reels", "#shorts", "#tiktok"]
        if part_index:
            tags.append(f"#parte{part_index}")
        base = f"Assista até o final! 🎬🔥\n\n{' '.join(tags)}"

    if part_index:
        part_tag = f"PARTE {part_index}" + (f" de {total_parts}" if total_parts else "") + " 🎬🔥\n\n"
        if f"PARTE {part_index}" not in base:
            return f"{part_tag}{base}"
    return base
