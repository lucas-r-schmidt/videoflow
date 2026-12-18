"""Cliente assíncrono para leitura gratuita (0 créditos) da API Cut.Pro."""

import asyncio
from typing import Any
import httpx

from config import settings


def _get_headers() -> dict[str, str]:
    api_key = (getattr(settings, "CUTPRO_API_KEY", "") or "").strip()
    if not api_key:
        raise ValueError("CUTPRO_API_KEY não configurada no ambiente.")
    return {
        "X-Api-Key": api_key,
        "Accept": "application/json",
    }


def _base_url() -> str:
    return (getattr(settings, "CUTPRO_API_BASE_URL", "") or "https://api.cut.pro/api/v1").rstrip("/")


async def _safe_get(client: httpx.AsyncClient, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    resp = await client.get(f"{_base_url()}{path}", headers=_get_headers(), params=params)
    resp.raise_for_status()
    return resp.json()


async def get_cutpro_overview() -> dict[str, Any]:
    """
    Consulta endpoints gratuitos (0 créditos) da conta Cut.Pro:
    - /workspace
    - /balance
    - /balance/history
    - /connections
    - /templates
    """
    api_key = (getattr(settings, "CUTPRO_API_KEY", "") or "").strip()
    if not api_key:
        return {
            "configured": False,
            "workspace": None,
            "balance": None,
            "transactions": [],
            "championship_transactions": [],
            "connections": [],
            "templates": [],
            "templates_total": 0,
        }

    async with httpx.AsyncClient(timeout=15.0) as client:
        workspace, balance, history, connections, templates = await asyncio.gather(
            _safe_get(client, "/workspace"),
            _safe_get(client, "/balance"),
            _safe_get(client, "/balance/history", params={"limit": 15}),
            _safe_get(client, "/connections"),
            _safe_get(client, "/templates", params={"limit": 20}),
        )

    txs = history.get("transactions") or []
    champ_txs = [
        t for t in txs
        if "championship" in str(t.get("reference_type") or "").lower()
        or "championship" in str(t.get("type") or "").lower()
    ]

    conns = [
        {
            "id": c.get("id"),
            "platform": c.get("platform"),
            "username": c.get("username"),
            "avatar_url": c.get("avatar_url"),
        }
        for c in (connections.get("connections") or [])
    ]

    tmpl_list = templates.get("templates") or []
    tmpl_total = (templates.get("pagination") or {}).get("total_count", len(tmpl_list))

    return {
        "configured": True,
        "workspace": {
            "id": workspace.get("id"),
            "name": workspace.get("name"),
            "plan_name": workspace.get("plan_name"),
            "plan_is_free": workspace.get("plan_is_free"),
            "status": workspace.get("status"),
        },
        "balance": {
            "credits": balance.get("balance", workspace.get("credits", 0)),
            "unlimited": bool(balance.get("unlimited", False)),
            "unlimited_until": balance.get("unlimited_until"),
        },
        "transactions": txs,
        "championship_transactions": champ_txs,
        "connections": conns,
        "templates": tmpl_list,
        "templates_total": tmpl_total,
    }


async def analyze_cutpro_video_info(url: str) -> dict[str, Any]:
    """Executa pré-análise gratuita (POST /videos/info) de um link no Cut.Pro."""
    target = (url or "").strip()
    if not target:
        raise ValueError("URL obrigatória para pré-análise.")
    headers = {**_get_headers(), "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            f"{_base_url()}/videos/info",
            headers=headers,
            json={"url": target},
        )
        resp.raise_for_status()
        return resp.json()
