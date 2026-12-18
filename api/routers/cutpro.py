from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
import httpx

from api.jwt_auth import get_current_user
from models.user import User
from services.cutpro_client import analyze_cutpro_video_info, get_cutpro_overview

router = APIRouter(prefix="/api/v1/cutpro", tags=["Cut.Pro"])


class VideoInfoRequest(BaseModel):
    url: str


@router.get("/overview")
async def cutpro_overview(current_user: User = Depends(get_current_user)):
    """Retorna saldo, workspace, extrato, conexões e templates da conta Cut.Pro (0 créditos)."""
    try:
        return await get_cutpro_overview()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=f"Cut.Pro API retornou {exc.response.status_code}: {exc.response.text[:200]}",
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Falha ao consultar Cut.Pro: {str(exc)[:200]}")


@router.post("/videos/info")
async def cutpro_video_info(
    payload: VideoInfoRequest,
    current_user: User = Depends(get_current_user),
):
    """Pré-análise gratuita (0 créditos) de um link no Cut.Pro (metadados e estimativa de créditos)."""
    try:
        return await analyze_cutpro_video_info(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail=f"Cut.Pro API retornou {exc.response.status_code}: {exc.response.text[:200]}",
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Falha na pré-análise Cut.Pro: {str(exc)[:200]}")
