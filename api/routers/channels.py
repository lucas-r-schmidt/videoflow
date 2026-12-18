import asyncio
import sys
import shutil
import subprocess
import json
import uuid
from datetime import datetime
from pathlib import Path
import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from models.database import AuthorizedChannel, get_session
from models.user import User
from api.jwt_auth import get_current_user, require_admin

logger = structlog.get_logger("channels")
router = APIRouter(prefix="/api/v1/channels", tags=["authorized-channels"])


class ChannelCreate(BaseModel):
    name: str
    channel_id: str | None = None
    handle: str | None = None
    channel_url: str | None = None
    policy_notes: str | None = None
    min_delay_hours: int = 24
    credit_template: str | None = None
    category: str | None = "podcast_oficial" # podcast_oficial | campanha_clipador | livre_cc
    license_type: str | None = "standard_with_rules" # standard_with_rules | clipper_campaign | creative_commons | public_domain
    proof_url: str | None = None
    default_niche_preset: str | None = "podcast_mesa"
    is_active: bool = True
    auto_watch: bool = True


class ChannelUpdate(BaseModel):
    name: str | None = None
    handle: str | None = None
    channel_url: str | None = None
    policy_notes: str | None = None
    min_delay_hours: int | None = None
    credit_template: str | None = None
    category: str | None = None
    license_type: str | None = None
    proof_url: str | None = None
    default_niche_preset: str | None = None
    is_active: bool | None = None
    auto_watch: bool | None = None


class ChannelResponse(BaseModel):
    id: str
    name: str
    channel_id: str | None = None
    handle: str | None = None
    channel_url: str | None = None
    policy_notes: str | None = None
    min_delay_hours: int = 24
    credit_template: str | None = None
    category: str | None = "podcast_oficial"
    license_type: str | None = "standard_with_rules"
    proof_url: str | None = None
    default_niche_preset: str | None = "podcast_mesa"
    is_active: bool = True
    auto_watch: bool = True
    last_checked_at: str | None = None
    last_video_id: str | None = None
    created_at: str | None = None


def _serialize(ch: AuthorizedChannel) -> ChannelResponse:
    created_str = ch.created_at.isoformat() if ch.created_at else None
    checked_str = ch.last_checked_at.isoformat() if getattr(ch, "last_checked_at", None) else None
    return ChannelResponse(
        id=ch.id,
        name=ch.name,
        channel_id=ch.channel_id or ch.id,
        handle=ch.handle,
        channel_url=ch.channel_url,
        policy_notes=ch.policy_notes,
        min_delay_hours=ch.min_delay_hours,
        credit_template=ch.credit_template,
        category=getattr(ch, "category", "podcast_oficial") or "podcast_oficial",
        license_type=getattr(ch, "license_type", "standard_with_rules") or "standard_with_rules",
        proof_url=getattr(ch, "proof_url", None),
        default_niche_preset=getattr(ch, "default_niche_preset", "podcast_mesa") or "podcast_mesa",
        is_active=ch.is_active,
        auto_watch=getattr(ch, "auto_watch", True) if getattr(ch, "auto_watch", None) is not None else True,
        last_checked_at=checked_str,
        last_video_id=getattr(ch, "last_video_id", None),
        created_at=created_str,
    )


@router.get("", response_model=list[ChannelResponse])
@router.get("/", response_model=list[ChannelResponse])
async def list_authorized_channels(
    active_only: bool = False,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(get_current_user),
):
    query = select(AuthorizedChannel).order_by(AuthorizedChannel.name.asc())
    if active_only:
        query = query.where(AuthorizedChannel.is_active == True)
    res = await session.execute(query)
    channels = res.scalars().all()
    return [_serialize(c) for c in channels]


@router.post("", response_model=ChannelResponse, status_code=201)
@router.post("/", response_model=ChannelResponse, status_code=201)
async def create_authorized_channel(
    payload: ChannelCreate,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(require_admin),
):
    channel_id = (payload.channel_id or "").strip()
    handle = (payload.handle or "").strip()
    if handle and not handle.startswith("@"):
        handle = f"@{handle}"

    # Se channel_id não foi informado, mas há channel_url, tenta resolver via yt-dlp
    if not channel_id and payload.channel_url:
        try:
            from services.downloader import probe_youtube_metadata
            meta = await asyncio.to_thread(probe_youtube_metadata, payload.channel_url)
            channel_id = meta.get("channel_id") or channel_id
            if not handle:
                handle = meta.get("channel_handle") or handle
        except Exception as e:
            logger.warning("channels.auto_resolve_failed", error=str(e))

    if not channel_id:
        channel_id = handle or f"UC_{uuid.uuid4().hex[:16]}"

    # Verifica se já existe
    existing = await session.scalar(
        select(AuthorizedChannel).where(AuthorizedChannel.channel_id == channel_id)
    )
    if existing:
        raise HTTPException(status_code=400, detail=f"Canal com ID '{channel_id}' já está cadastrado.")

    ch = AuthorizedChannel(
        name=payload.name.strip(),
        channel_id=channel_id,
        handle=handle or None,
        channel_url=payload.channel_url,
        policy_notes=payload.policy_notes,
        min_delay_hours=payload.min_delay_hours,
        credit_template=payload.credit_template,
        category=payload.category or "podcast_oficial",
        license_type=payload.license_type or "standard_with_rules",
        proof_url=payload.proof_url,
        default_niche_preset=payload.default_niche_preset or "podcast_mesa",
        is_active=payload.is_active,
        auto_watch=payload.auto_watch,
    )
    session.add(ch)
    await session.commit()
    await session.refresh(ch)
    return _serialize(ch)


@router.patch("/{channel_id}", response_model=ChannelResponse)
async def update_authorized_channel(
    channel_id: str,
    payload: ChannelUpdate,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(require_admin),
):
    ch = await session.get(AuthorizedChannel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Canal não encontrado.")

    data = payload.model_dump(exclude_unset=True)
    if "handle" in data and data["handle"]:
        h = data["handle"].strip()
        data["handle"] = h if h.startswith("@") else f"@{h}"

    for k, v in data.items():
        setattr(ch, k, v)

    await session.commit()
    await session.refresh(ch)
    return _serialize(ch)


@router.delete("/{channel_id}", status_code=204)
async def delete_authorized_channel(
    channel_id: str,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(require_admin),
):
    ch = await session.get(AuthorizedChannel, channel_id)
    if not ch:
        raise HTTPException(status_code=404, detail="Canal não encontrado.")

    await session.delete(ch)
    await session.commit()
    return None


@router.post("/check-all", response_model=dict)
async def check_all_channels_now(
    session: AsyncSession = Depends(get_session),
    user: User = Depends(require_admin),
):
    """
    Dispara manualmente a verificação de vídeos novos em todos os canais autorizados ativos.
    """
    try:
        from services.channel_watcher import run_channel_watcher
        enqueued = await run_channel_watcher(session)
        return {
            "status": "success",
            "enqueued_count": len(enqueued),
            "enqueued_job_ids": enqueued,
            "message": f"{len(enqueued)} novo(s) vídeo(s) identificado(s) e enfileirado(s)."
        }
    except Exception as e:
        logger.error("channels.check_all.error", error=str(e))
        raise HTTPException(status_code=500, detail=f"Erro ao verificar canais: {str(e)[:200]}")


@router.get("/discover-cc", response_model=list[dict])
async def discover_creative_commons_videos(
    q: str = Query(..., min_length=2, description="Termo de busca para vídeos Creative Commons"),
    limit: int = Query(6, ge=1, le=15),
    user: User = Depends(get_current_user),
):
    """
    Busca vídeos no YouTube com filtro oficial Creative Commons (sp=EgIwAQ%3D%3D).
    Retorna apenas vídeos públicos com licença aberta CC para corte com zero risco.
    """
    ytdlp_bin = shutil.which("yt-dlp")
    base_cmd = [ytdlp_bin] if ytdlp_bin else [sys.executable, "-m", "yt_dlp"]

    # sp=EgIwAQ%3D%3D é o parâmetro oficial do YouTube para filtro "Creative Commons"
    search_query = f"ytsearch{limit}:{q.strip()} creative commons"

    cmd = base_cmd + [
        "--flat-playlist",
        "--dump-single-json",
        "--skip-download",
        "--no-warnings",
        "--socket-timeout", "15",
        search_query
    ]

    for c_path in [Path("/app/cookies.txt"), Path("cookies.txt")]:
        try:
            if c_path.exists() and c_path.stat().st_size > 0:
                cmd.extend(["--cookies", str(c_path)])
                break
        except Exception:
            pass

    try:
        proc = await asyncio.to_thread(
            subprocess.run, cmd, capture_output=True, text=True, check=True, timeout=30
        )
        data = json.loads(proc.stdout)
        entries = data.get("entries") or []
        results = []
        for e in entries:
            v_id = e.get("id")
            if not v_id:
                continue
            uploader = e.get("uploader") or e.get("channel") or "Autor CC"
            results.append({
                "id": v_id,
                "title": e.get("title") or "Vídeo Creative Commons",
                "url": f"https://www.youtube.com/watch?v={v_id}",
                "uploader": uploader,
                "duration": e.get("duration") or 0,
                "license": "Creative Commons",
                "category": "livre_cc",
                "recommended_preset": "educativo_cc",
            })
        return results
    except Exception as e:
        logger.warning("channels.discover_cc.failed", error=str(e)[:160], query=q)
        return []


@router.get("/latest-videos", response_model=list[dict])
async def list_channel_latest_videos(
    handle: str = Query(..., min_length=2, description="Handle do canal no YouTube (ex: @nobreinvestidor)"),
    limit_videos: int = Query(20, ge=1, le=40),
    limit_streams: int = Query(15, ge=0, le=30),
    limit_shorts: int = Query(0, ge=0, le=50),
    user: User = Depends(get_current_user),
):
    """
    Lista vídeos e lives gravadas mais recentes de um canal oficial no YouTube (títulos em PT-BR).
    Usado pelo seletor de vídeos de campanha no Dashboard.
    """
    clean_handle = handle.strip().lstrip("@")
    if not clean_handle:
        raise HTTPException(status_code=400, detail="Handle inválido.")

    ytdlp_bin = shutil.which("yt-dlp")
    base_cmd = [ytdlp_bin] if ytdlp_bin else [sys.executable, "-m", "yt_dlp"]

    def _probe_tab(tab: str, limit: int, item_type: str) -> list[dict]:
        if limit <= 0:
            return []
        target_url = f"https://www.youtube.com/@{clean_handle}/{tab}"
        cmd = base_cmd + [
            "--flat-playlist",
            "--dump-single-json",
            "--skip-download",
            "--no-warnings",
            "--socket-timeout", "15",
            "--playlist-items", f"1:{limit}",
            "--extractor-args", "youtube:lang=pt",
            target_url,
        ]
        for c_path in [Path("/app/cookies.txt"), Path("cookies.txt")]:
            try:
                if c_path.exists() and c_path.stat().st_size > 0:
                    cmd.extend(["--cookies", str(c_path)])
                    break
            except Exception:
                pass
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=30)
            data = json.loads(proc.stdout)
            out = []
            min_dur = 10 if tab == "shorts" else 90
            for e in data.get("entries") or []:
                vid = e.get("id")
                title = (e.get("title") or "").strip()
                dur = e.get("duration")
                if not vid or not title:
                    continue
                if tab != "shorts" and (not dur or float(dur) < min_dur):
                    continue
                if dur and float(dur) >= 1:
                    if float(dur) < min_dur:
                        continue
                    m, s = divmod(int(dur), 60)
                    h, m = divmod(m, 60)
                    dur_str = f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
                    dur_int = int(dur)
                else:
                    dur_str = "Short"
                    dur_int = 0
                out.append({
                    "id": vid,
                    "title": f"{title} ({dur_str})",
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "type": item_type,
                    "duration": dur_int,
                })
            return out
        except Exception as exc:
            logger.warning("channels.latest_videos.tab_failed", handle=clean_handle, tab=tab, error=str(exc)[:140])
            return []

    videos, streams, shorts = await asyncio.gather(
        asyncio.to_thread(_probe_tab, "videos", limit_videos, "video"),
        asyncio.to_thread(_probe_tab, "streams", limit_streams, "live"),
        asyncio.to_thread(_probe_tab, "shorts", limit_shorts, "short"),
    )
    return videos + streams + shorts


@router.get("/gdrive-folder-videos", response_model=list[dict])
async def list_gdrive_folder_videos(
    folder_id: str = Query(..., min_length=10, max_length=120, description="ID ou link de pasta pública do Google Drive"),
    include_subfolders: bool = Query(True),
    user: User = Depends(get_current_user),
):
    """Lista vídeos (.mp4/.mov/.mkv/.webm) de uma pasta pública do Google Drive (e subpastas de 1º nível)."""
    import re
    import html as html_lib
    import httpx

    m = re.search(r"folders/([a-zA-Z0-9_-]{10,100})", folder_id)
    root_id = m.group(1) if m else folder_id.strip()
    if not re.match(r"^[a-zA-Z0-9_-]{10,100}$", root_id):
        raise HTTPException(status_code=400, detail="ID de pasta do Google Drive inválido.")

    video_exts = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
    pattern = re.compile(
        r'href="https://drive\.google\.com/(file/d/|drive/folders/)([a-zA-Z0-9_-]+)[^"]*"[^>]*>.*?'
        r'<div class="flip-entry-title">([^<]+)</div>',
        re.S,
    )

    async def _fetch_entries(fid: str, client: httpx.AsyncClient) -> list[tuple[str, str, str]]:
        target = f"https://drive.google.com/embeddedfolderview?id={fid}#list"
        resp = await client.get(target, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            return []
        return [(kind, eid, html_lib.unescape(raw_title).strip()) for kind, eid, raw_title in pattern.findall(resp.text)]

    items: list[dict] = []
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            root_entries = await _fetch_entries(root_id, client)
            subfolders: list[tuple[str, str]] = []
            root_idx = 0
            for kind, eid, fname in root_entries:
                if kind == "drive/folders/":
                    subfolders.append((eid, fname))
                elif fname.lower().endswith(video_exts):
                    root_idx += 1
                    items.append({
                        "id": eid,
                        "filename": fname,
                        "title": f"Clipe #{root_idx:02d} — {fname}",
                        "url": f"https://drive.google.com/file/d/{eid}/view?usp=sharing",
                        "folder": "acervo_sem_audio",
                        "has_audio": False,
                    })

            if include_subfolders:
                for sub_id, sub_name in subfolders[:5]:
                    sub_entries = await _fetch_entries(sub_id, client)
                    has_aud = "audio" in sub_name.lower() or "áudio" in sub_name.lower()
                    sub_idx = 0
                    for kind, eid, fname in sub_entries:
                        if kind == "file/d/" and fname.lower().endswith(video_exts):
                            sub_idx += 1
                            items.append({
                                "id": eid,
                                "filename": fname,
                                "title": f"[{sub_name}] #{sub_idx:02d} — {fname}",
                                "url": f"https://drive.google.com/file/d/{eid}/view?usp=sharing",
                                "folder": sub_name,
                                "has_audio": has_aud,
                            })
    except Exception as exc:
        logger.warning("channels.gdrive_folder_videos.failed", folder_id=root_id, error=str(exc)[:160])
        return []

    return items
