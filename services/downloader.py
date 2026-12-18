import re
import json
import httpx
import subprocess
from datetime import datetime
from pathlib import Path
import structlog

import sys
import shutil

from config import settings
from sqlalchemy import select
from models.database import AuthorizedChannel

logger = structlog.get_logger("downloader")

TMP = Path(settings.VIDEO_TMP_DIR)
TMP.mkdir(parents=True, exist_ok=True)


def _get_js_runtime_args() -> list[str]:
    """Seleciona o melhor runtime JS disponível (deno > node > quickjs) para resolver o n-challenge do YouTube."""
    for name, candidates in (
        ("deno", [shutil.which("deno"), "/usr/local/bin/deno", "/home/appuser/.deno/bin/deno"]),
        ("node", [shutil.which("node"), "/usr/bin/node", "/usr/local/bin/node"]),
        ("quickjs", [shutil.which("qjs"), "/usr/bin/qjs", "/usr/local/bin/qjs"]),
    ):
        for cand in candidates:
            if cand and Path(cand).exists():
                return ["--js-runtimes", f"{name}:{cand}", "--remote-components", "ejs:github"]
    return ["--remote-components", "ejs:github"]


_TIME_TOKEN_RE = re.compile(r"^(?:(\d{1,2}):)?(\d{1,2}):(\d{2})$")


def _parse_time_to_seconds(tok: str) -> int | None:
    m = _TIME_TOKEN_RE.match((tok or "").strip())
    if not m:
        return None
    h = int(m.group(1) or 0)
    mins = int(m.group(2))
    secs = int(m.group(3))
    if mins >= 60 or secs >= 60:
        return None
    return h * 3600 + mins * 60 + secs


def _split_url_and_section(raw_url: str) -> tuple[str, str | None]:
    """Separa URL base e intervalo opcional '#section=MM:SS-MM:SS' (ou HH:MM:SS)."""
    clean = (raw_url or "").strip()
    m = re.search(r"#section=([0-9:]+)-([0-9:]+|inf)$", clean, flags=re.IGNORECASE)
    if not m:
        base = clean.split("#", 1)[0].strip()
        return base, None
    base = clean[: m.start()].strip()
    start_tok, end_tok = m.group(1), m.group(2).lower()
    s_sec = _parse_time_to_seconds(start_tok)
    if s_sec is None:
        raise ValueError("Tempo inicial do trecho inválido. Use MM:SS ou HH:MM:SS (ex: 10:00).")
    if end_tok != "inf":
        e_sec = _parse_time_to_seconds(end_tok)
        if e_sec is None:
            raise ValueError("Tempo final do trecho inválido. Use MM:SS ou HH:MM:SS (ex: 25:00).")
        if e_sec <= s_sec:
            raise ValueError("O tempo final do trecho deve ser maior que o tempo inicial.")
        if (e_sec - s_sec) < 15:
            raise ValueError("O trecho selecionado deve ter pelo menos 15 segundos.")
    return base, f"{start_tok}-{end_tok}"


def _is_kick_url(url: str) -> bool:
    return bool(re.match(r"^https?://([a-zA-Z0-9-]+\.)?kick\.com/.+", (url or "").strip(), re.IGNORECASE))


def _extract_kick_channel_slug(url: str) -> str:
    m = re.match(r"^https?://(?:[a-zA-Z0-9-]+\.)?kick\.com/([a-zA-Z0-9_.-]+)", (url or "").strip(), re.IGNORECASE)
    if not m:
        return ""
    slug = m.group(1)
    if slug.lower() in ("video", "videos", "categories", "api", "clips", "stream"):
        return ""
    return slug


def probe_youtube_metadata(url: str) -> dict:
    """
    Extrai metadados do vídeo do YouTube ou Kick (canal, data de upload, título) sem fazer download.
    Rápido (1-2s), usado para validação preventiva de whitelist e carência.
    """
    clean_url, section_spec = _split_url_and_section(url)
    _validate_youtube_url(clean_url)
    is_kick = _is_kick_url(clean_url)
    ytdlp_bin = shutil.which("yt-dlp")
    base_cmd = [ytdlp_bin] if ytdlp_bin else [sys.executable, "-m", "yt_dlp"]
    cmd = base_cmd + [
        "--dump-single-json",
        "--skip-download",
        "--no-playlist",
        "--no-warnings",
        "--ignore-no-formats-error",
        "--socket-timeout", "20",
    ]

    if not is_kick:
        cmd.extend(_get_js_runtime_args())

        for c_path in [Path("/app/cookies.txt"), Path("cookies.txt"), Path("/home/ubuntu/videoflow/cookies.txt")]:
            try:
                if c_path.exists() and c_path.stat().st_size > 0:
                    cmd.extend(["--cookies", str(c_path)])
                    break
            except (PermissionError, OSError):
                continue

        # Usa clientes padrão do yt-dlp (evita restrição a web_embedded/web em sessões SABR-only)

    cmd.extend(["--", clean_url])
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=30)
        data = json.loads(proc.stdout)
        kick_slug = _extract_kick_channel_slug(clean_url) if is_kick else ""
        uploader_id = data.get("uploader_id") or kick_slug or ""
        handle = uploader_id if uploader_id.startswith("@") else (f"@{uploader_id}" if uploader_id else "")
        raw_title = data.get("title") or ""
        if section_spec and raw_title:
            raw_title = f"{raw_title} [Trecho {section_spec}]"
        return {
            "channel_id": data.get("channel_id") or uploader_id or "",
            "channel_name": data.get("channel") or data.get("uploader") or kick_slug or "Canal Desconhecido",
            "channel_handle": handle or f"@{data.get('uploader') or kick_slug or 'criador'}",
            "channel_url": data.get("channel_url") or data.get("uploader_url") or (f"https://kick.com/{kick_slug}" if kick_slug else ""),
            "upload_date": data.get("upload_date"), # formato YYYYMMDD
            "timestamp": data.get("timestamp"),     # epoch seconds
            "title": raw_title,
            "duration": data.get("duration") or 0,
            "license": data.get("license") or "",
            "is_live": bool(data.get("is_live")),
            "was_live": bool(data.get("was_live")),
        }
    except Exception as e:
        logger.warning("downloader.probe_failed", error=str(e), url=clean_url)
        src_label = "Kick" if is_kick else "YouTube"
        raise RuntimeError(f"Não foi possível obter informações do vídeo/canal ({src_label}): {str(e)[:180]}")


def _clean_str(val: str | None) -> str:
    if not val:
        return ""
    import unicodedata
    nfkd = unicodedata.normalize("NFKD", str(val).strip().lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c)).replace("?", "")


async def check_channel_authorization(metadata: dict, session) -> tuple[bool, str | None, AuthorizedChannel | None]:
    """
    Verifica se o canal de origem está na Whitelist de canais autorizados e se respeita a carência.
    Também permite liberação automática de vídeos sob licença Creative Commons (CC) se configurado.
    """
    # 1. Bloqueio preventivo de transmissões ainda ao vivo
    if metadata.get("is_live"):
        return False, "Esta transmissão ainda está ao vivo. Aguarde a finalização (ou use um VOD/Clip salvo) para gerar cortes.", None

    # 2. Bypass seguro de Creative Commons (Pilar 3: 100% Livre Juridicamente)
    lic_str = (metadata.get("license") or "").lower()
    if getattr(settings, "ALLOW_CREATIVE_COMMONS_BYPASS", True) and "creative commons" in lic_str:
        logger.info("downloader.authorized_via_creative_commons", license=metadata.get("license"), title=metadata.get("title"))
        return True, None, None

    if not getattr(settings, "CHECK_AUTHORIZED_CHANNELS", True):
        return True, None, None

    channel_id = (metadata.get("channel_id") or "").strip()
    channel_handle = _clean_str(metadata.get("channel_handle"))
    channel_name = _clean_str(metadata.get("channel_name"))

    query = select(AuthorizedChannel).where(AuthorizedChannel.is_active == True)
    result = await session.execute(query)
    channels = result.scalars().all()

    matched_channel = None
    for ch in channels:
        if ch.channel_id and ch.channel_id.strip() == channel_id:
            matched_channel = ch
            break
        ch_handle = _clean_str(ch.handle)
        if ch_handle and (ch_handle == channel_handle or ch_handle.lstrip("@") == channel_handle.lstrip("@")):
            matched_channel = ch
            break
        ch_name = _clean_str(ch.name)
        if ch_name and (ch_name == channel_name or ch_name in channel_name or channel_name in ch_name):
            matched_channel = ch
            break

    if not matched_channel:
        err_msg = (
            f"O canal '{metadata.get('channel_name')}' ({metadata.get('channel_handle')}) não está cadastrado "
            "na Whitelist de canais autorizados. Adicione o canal na aba 'Canais Autorizados' para liberar cortes com segurança."
        )
        return False, err_msg, None

    # Validação de carência (Grace period)
    min_delay = matched_channel.min_delay_hours or 0
    if min_delay > 0:
        now = datetime.utcnow()
        timestamp = metadata.get("timestamp")
        upload_date_str = metadata.get("upload_date")
        if timestamp:
            upload_dt = datetime.utcfromtimestamp(timestamp)
            diff_hours = (now - upload_dt).total_seconds() / 3600.0
            if diff_hours < min_delay:
                hours_left = max(0.1, round(min_delay - diff_hours, 1))
                return False, f"Período de carência ativo para '{matched_channel.name}': este vídeo foi publicado recentemente. É necessário aguardar mais {hours_left}h para respeitar o criador original antes de gerar cortes.", matched_channel
        elif upload_date_str and len(str(upload_date_str)) == 8:
            try:
                upload_dt = datetime.strptime(str(upload_date_str), "%Y%m%d")
                diff_hours = (now - upload_dt).total_seconds() / 3600.0
                if diff_hours < min_delay:
                    return False, f"Período de carência ativo para '{matched_channel.name}': aguarde {min_delay}h após o upload original para publicar cortes.", matched_channel
            except Exception:
                pass

    return True, None, matched_channel


def _has_oauth2_cache() -> bool:
    for d in [Path.home() / ".cache" / "yt-dlp", Path("/home/appuser/.cache/yt-dlp")]:
        try:
            if (d / "youtube-oauth2").exists():
                return True
        except (PermissionError, OSError):
            continue
    return False


def _validate_youtube_url(url: str):
    clean, _ = _split_url_and_section(url)
    if not re.match(r"^https?://([a-zA-Z0-9-]+\.)?(youtube\.com|youtu\.be|kick\.com)/.+", clean, re.IGNORECASE):
        raise ValueError("URL inválida. Forneça um link válido do YouTube ou da Kick (VOD/Clip).")


def _download_cobalt(url: str, job_id: str) -> Path | None:
    """Tenta baixar o vídeo via Cobalt API (evita restrições/bloqueios de IP do YouTube)."""
    cobalt_endpoint = getattr(settings, "COBALT_API_URL", None)
    if not cobalt_endpoint:
        return None

    api_url = cobalt_endpoint.rstrip("/")
    payload = {
        "url": url.strip(),
        "videoQuality": "1080",
        "downloadMode": "auto",
    }
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

    try:
        with httpx.Client(timeout=120.0, follow_redirects=True) as client:
            resp = client.post(api_url, json=payload, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                stream_url = data.get("url")
                if stream_url:
                    output = TMP / f"{job_id}.mp4"
                    with client.stream("GET", stream_url) as stream_resp:
                        if stream_resp.status_code == 200:
                            with open(output, "wb") as f:
                                for chunk in stream_resp.iter_bytes(chunk_size=1024 * 1024):
                                    f.write(chunk)
                            if output.exists() and output.stat().st_size > 50_000:
                                return output
                            output.unlink(missing_ok=True)
    except Exception:
        pass
    return None


def download_youtube(url: str, job_id: str) -> Path:
    clean_url, section_spec = _split_url_and_section(url)
    _validate_youtube_url(clean_url)
    is_kick = _is_kick_url(clean_url)

    # 1. Tenta baixar via Cobalt se configurado (apenas vídeo inteiro do YouTube)
    if not is_kick and not section_spec:
        cobalt_file = _download_cobalt(clean_url, job_id)
        if cobalt_file:
            return cobalt_file

    # 2. Fallback / download principal via yt-dlp local
    output = TMP / f"{job_id}.%(ext)s"
    ytdlp_bin = shutil.which("yt-dlp")
    base_cmd = [ytdlp_bin] if ytdlp_bin else [sys.executable, "-m", "yt_dlp"]

    if is_kick:
        is_short_or_section = bool(section_spec) or "/clips/" in clean_url.lower() or "clip=" in clean_url.lower()
        fmt = (
            "best[height<=1080][protocol^=m3u8]/best[height<=1080]/best"
            if is_short_or_section
            else "best[height<=720][protocol^=m3u8]/best[height<=720]/best[height<=1080]/best"
        )
    else:
        fmt = (
            "best[height<=1080][protocol^=m3u8]/"
            "bestvideo[height<=1080][protocol^=m3u8]+bestaudio/"
            "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/"
            "bv*[height<=1080]+ba/b[height<=1080]/b/best"
        )

    cmd = base_cmd + [
        "--format", fmt,
        "--merge-output-format", "mp4",
        "--output", str(output),
        "--no-playlist",
        "--socket-timeout", "30",
    ]

    if is_kick:
        cmd.extend(["--concurrent-fragments", "4"])

    if section_spec:
        cmd.extend(["--download-sections", f"*{section_spec}"])

    if not is_kick:
        # 1. Verifica se há autenticação OAuth2 salva no cache do appuser
        if _has_oauth2_cache():
            cmd.extend(["--username", "oauth2"])

        # 2. Suporte a cookies se fornecido (cookies.txt na raiz)
        cookies_path = Path("/app/cookies.txt")
        try:
            if cookies_path.exists() and cookies_path.stat().st_size > 0:
                cmd.extend(["--cookies", str(cookies_path)])
        except (PermissionError, OSError):
            pass

        # 3. Suporte a runtime JS (deno > node > quickjs) para resolução do 'n challenge' do YouTube
        cmd.extend(_get_js_runtime_args())

        # 4. Suporte a PO Token (Proof of Origin) sem restringir player_clients a web_embedded/web
        #    (web_embedded/web falham quando o YouTube ativa sessão SABR-only)
        po_token = getattr(settings, "YTDLP_PO_TOKEN", "")
        if po_token and po_token.strip():
            cmd.extend(["--extractor-args", f"youtube:po_token=web+{po_token.strip()}"])

        # Evita quebra de formatos SABR / 403 usando fallback resiliente
        cmd.extend(["--compat-options", "no-youtube-unavailable-videos"])

    # Garante que a URL não seja interpretada como flag
    cmd.extend(["--", clean_url])
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        err = e.stderr.decode("utf-8", errors="replace") if e.stderr else str(e)
        if not is_kick and "Requested format is not available" in err:
            logger.warning("downloader.format_fallback_retry", job_id=job_id, url=clean_url)
            fallback_cmd = [
                c for c in cmd
            ]
            fmt_idx = fallback_cmd.index("--format") + 1
            fallback_cmd[fmt_idx] = "bv*+ba/b/best"
            url_sep_idx = fallback_cmd.index("--")
            fallback_cmd.insert(url_sep_idx, "--extractor-args")
            fallback_cmd.insert(url_sep_idx + 1, "youtube:player_client=tv,web_safari")
            try:
                subprocess.run(fallback_cmd, check=True, capture_output=True)
                err = ""
            except subprocess.CalledProcessError as e2:
                err = e2.stderr.decode("utf-8", errors="replace") if e2.stderr else str(e2)

        if err:
            err_lines = [l.strip() for l in err.splitlines() if l.strip()]
            fatal_lines = [l for l in err_lines if l.startswith("ERROR:")]
            summary = " | ".join(fatal_lines[-2:]) if fatal_lines else err[-350:]
            src_label = "Kick" if is_kick else "YouTube"
            raise RuntimeError(f"Falha ao baixar vídeo ({src_label}): {summary[:350]}")

    # yt-dlp substitui %(ext)s → encontra o arquivo gerado
    matches = list(TMP.glob(f"{job_id}.*"))
    if not matches:
        raise FileNotFoundError(f"yt-dlp não gerou arquivo para job {job_id}")
    return matches[0]



def _extract_gdrive_file_id(source: str) -> str:
    """Extrai file_id de links comuns do Google Drive ou valida a string fornecida."""
    match = re.search(r"(?:/file/d/|id=)([a-zA-Z0-9_-]{10,100})", source)
    if match:
        return match.group(1)
    clean = source.strip()
    if not re.match(r"^[a-zA-Z0-9_-]{10,100}$", clean):
        raise ValueError("ID ou link do Google Drive inválido.")
    return clean


def _download_public_gdrive(file_id: str, output_path: Path) -> bool:
    """Tenta baixar arquivo público do Google Drive diretamente via streaming."""
    download_url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"
    try:
        with httpx.Client(follow_redirects=True, timeout=120) as client:
            with client.stream("GET", download_url) as response:
                if response.status_code != 200:
                    return False
                with open(output_path, "wb") as f:
                    for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                        f.write(chunk)

        # Valida se baixou arquivo de vídeo real e não página HTML de erro
        if output_path.exists() and output_path.stat().st_size > 50_000:
            return True
        output_path.unlink(missing_ok=True)
    except Exception:
        output_path.unlink(missing_ok=True)
    return False


def download_google_drive(source: str, job_id: str) -> Path:
    """
    Baixa vídeo do Google Drive:
    - Suporta URL pública de compartilhamento ou file_id direto.
    - Tenta download público primeiro (zero credenciais necessárias).
    - Fallback para API oficial do Google se configurado.
    """
    file_id = _extract_gdrive_file_id(source)
    output_path = TMP / f"{job_id}.mp4"

    # Tentativa 1: Download público direto via streaming
    if _download_public_gdrive(file_id, output_path):
        return output_path

    # Tentativa 2: Fallback via credenciais da Google API
    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaIoBaseDownload
        from google.auth import default

        creds, _ = default(scopes=["https://www.googleapis.com/auth/drive.readonly"])
        service = build("drive", "v3", credentials=creds)
        request = service.files().get_media(fileId=file_id)

        with open(output_path, "wb") as fh:
            downloader = MediaIoBaseDownload(fh, request, chunksize=10 * 1024 * 1024)
            done = False
            while not done:
                _, done = downloader.next_chunk()

        if output_path.exists() and output_path.stat().st_size > 0:
            return output_path
    except Exception as e:
        output_path.unlink(missing_ok=True)
        raise RuntimeError(
            f"Falha ao baixar do Google Drive (ID: {file_id}). "
            f"Verifique se o link está como 'Qualquer pessoa com o link' ou configure as credenciais: {e}"
        )

    raise FileNotFoundError(f"Não foi possível obter o arquivo {file_id} do Google Drive.")
