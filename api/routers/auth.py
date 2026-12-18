import secrets
import hashlib
import hmac
import base64
import time
from datetime import datetime
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from config import settings
from models.database import get_session
from models.user import User
from api.jwt_auth import issue_tokens, decode_token, get_current_user, require_admin, ensure_active

router = APIRouter(prefix="/auth", tags=["auth"])

FRONTEND_URL = getattr(settings, "FRONTEND_URL", "http://localhost:5173").rstrip("/")


def _get_frontend_base(request: Request) -> str:
    return FRONTEND_URL


# ── Senha (PBKDF2) e controle de tentativas ───────────────────

PBKDF2_ITERATIONS = 200_000
MAX_LOGIN_ATTEMPTS = 6
LOCKOUT_WINDOW_SECONDS = 600
_LOGIN_FAILURES: dict[str, list[float]] = {}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or "$" not in stored:
        return False
    try:
        algo, iters, salt, hash_hex = stored.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


def _rate_ok(key: str) -> bool:
    now = time.time()
    attempts = [t for t in _LOGIN_FAILURES.get(key, []) if now - t < LOCKOUT_WINDOW_SECONDS]
    _LOGIN_FAILURES[key] = attempts
    return len(attempts) < MAX_LOGIN_ATTEMPTS


def _rate_fail(key: str) -> None:
    _LOGIN_FAILURES.setdefault(key, []).append(time.time())


def _admin_email() -> str:
    return (getattr(settings, "ADMIN_EMAIL", "") or "").strip().lower()


def _serialize_user(user: User) -> dict:
    return {
        "id":         user.id,
        "email":      user.email,
        "name":       user.name,
        "avatar_url": user.avatar_url,
        "role":       user.role or "editor",
        "status":     user.status or "active",
        "has_password": bool(user.password_hash),
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
    }


class RegisterBody(BaseModel):
    name: str
    email: str
    password: str
    pin: str | None = None   # necessário apenas para cadastrar o e-mail do administrador


class LoginBody(BaseModel):
    email: str
    password: str


class UserUpdateBody(BaseModel):
    status: str | None = None   # pending | active | blocked
    role: str | None = None     # admin | editor



# ── PKCE helpers ──────────────────────────────────────────────

def _pkce_pair():
    verifier  = secrets.token_urlsafe(64)
    digest    = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return verifier, challenge


# ═══════════════════════════════════════════════════════════════
#  GOOGLE LOGIN — ponto de entrada do sistema
# ═══════════════════════════════════════════════════════════════

@router.get("/google/login")
async def google_login(request: Request):
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=400,
            detail="GOOGLE_CLIENT_ID não configurado no arquivo .env. Configure credenciais Google Cloud Console ou use 'Entrar como Teste / Dev'."
        )
    state = secrets.token_urlsafe(16)
    request.session["g_state"] = state
    params = urlencode({
        "client_id":     settings.GOOGLE_CLIENT_ID,
        "redirect_uri":  settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope":         " ".join([
            "openid",
            "email",
            "profile",
            "https://www.googleapis.com/auth/drive.readonly",
        ]),
        "access_type": "offline",
        "prompt":      "consent",
        "state":       state,
    })
    return RedirectResponse(f"https://accounts.google.com/o/oauth2/v2/auth?{params}")


@router.get("/google/callback")
async def google_callback(
    request: Request,
    code: str,
    state: str,
    session: AsyncSession = Depends(get_session),
):
    if state != request.session.pop("g_state", None):
        raise HTTPException(400, "State mismatch")

    async with httpx.AsyncClient() as client:
        # Troca code → tokens
        r = await client.post("https://oauth2.googleapis.com/token", data={
            "code":          code,
            "client_id":     settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri":  settings.GOOGLE_REDIRECT_URI,
            "grant_type":    "authorization_code",
        })
        r.raise_for_status()
        tok = r.json()

        # Busca perfil do usuário
        r = await client.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {tok['access_token']}"},
        )
        r.raise_for_status()
        profile = r.json()

    # Upsert: cria ou atualiza usuário (e-mail do admin entra ativo; demais aguardam aprovação)
    email_clean = profile["email"].strip().lower()
    is_admin    = email_clean == _admin_email()
    result = await session.execute(
        select(User).where((User.google_sub == profile["sub"]) | (User.email == email_clean))
    )
    user   = result.scalars().first()

    if not user:
        user = User(
            google_sub = profile["sub"],
            email      = email_clean,
            name       = profile.get("name", ""),
            avatar_url = profile.get("picture"),
            role       = "admin" if is_admin else "editor",
            status     = "active" if is_admin else "pending",
        )
        session.add(user)
    else:
        user.google_sub = user.google_sub or profile["sub"]

    if is_admin:
        user.role, user.status = "admin", "active"

    user.name       = profile.get("name", user.name)
    user.avatar_url = profile.get("picture", user.avatar_url)

    if tok.get("access_token"):
        user.set_token("gd_token_enc", tok["access_token"])
    if tok.get("refresh_token"):
        user.set_token("gd_refresh_enc", tok["refresh_token"])

    user.last_login_at = datetime.utcnow()
    await session.commit()
    await session.refresh(user)

    base_fe = _get_frontend_base(request)
    if user.status == "pending":
        return RedirectResponse(f"{base_fe}/login?pending=1")
    if user.status != "active":
        return RedirectResponse(f"{base_fe}/login?blocked=1")

    # Emite JWT interno e redireciona para o frontend
    tokens = issue_tokens(user.id)
    redirect = (
        f"{base_fe}/auth/callback"
        f"?access_token={tokens['access_token']}"
        f"&refresh_token={tokens['refresh_token']}"
    )
    return RedirectResponse(redirect)


@router.api_route("/dev-login", methods=["GET", "POST"])
async def dev_login(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """Login rápido para dev ou protegido por ADMIN_PIN em produção."""
    submitted_pin = request.query_params.get("pin") or request.headers.get("X-Admin-PIN")
    if not submitted_pin and request.method == "POST":
        try:
            body = await request.json()
            if isinstance(body, dict):
                submitted_pin = body.get("pin")
        except Exception:
            pass

    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"devlogin:{client_ip}"
    if not _rate_ok(rate_key):
        raise HTTPException(status_code=429, detail="Muitas tentativas de PIN. Aguarde alguns minutos.")

    configured_pin = getattr(settings, "ADMIN_PIN", "")
    if settings.APP_ENV != "development":
        if not configured_pin or submitted_pin != configured_pin:
            _rate_fail(rate_key)
            raise HTTPException(
                status_code=403,
                detail="PIN de administrador inválido ou ausente."
            )

    result = await session.execute(select(User).where(User.google_sub == "dev-user-001"))
    user = result.scalar_one_or_none()

    if not user:
        user = User(
            google_sub="dev-user-001",
            email="dev@videoflow.local",
            name="Dev Teste",
            avatar_url="https://api.dicebear.com/7.x/bottts/svg?seed=VideoFlowDev",
            role="admin",
            status="active",
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
    elif user.role != "admin" or user.status != "active":
        # Acesso por PIN é de administrador
        user.role, user.status = "admin", "active"
        await session.commit()

    user.last_login_at = datetime.utcnow()
    await session.commit()

    tokens = issue_tokens(user.id)

    # Se chamado via AJAX / frontend fetch / JSON
    if "application/json" in request.headers.get("accept", "") or request.method == "POST":
        return tokens

    base_fe = _get_frontend_base(request)
    redirect = (
        f"{base_fe}/auth/callback"
        f"?access_token={tokens['access_token']}"
        f"&refresh_token={tokens['refresh_token']}"
    )
    return RedirectResponse(redirect)



# ── Rota /me ──────────────────────────────────────────────────

@router.get("/me")
async def me(user: User = Depends(get_current_user)):
    return {
        "id":         user.id,
        "email":      user.email,
        "name":       user.name,
        "avatar_url": user.avatar_url,
        "role":       user.role or "editor",
        "status":     user.status or "active",
        "connected":  {
            "buffer":       True,
            "google_drive": bool(user.gd_token_enc),
        },
    }


# ── Cadastro / Login por e-mail e senha ───────────────────────

@router.post("/register", status_code=201)
async def register(body: RegisterBody, request: Request, session: AsyncSession = Depends(get_session)):
    """
    Cria conta. Usuários comuns ficam 'pending' até o admin aprovar.
    O e-mail do administrador só pode ser cadastrado informando o PIN.
    """
    email = body.email.strip().lower()
    name  = body.name.strip()
    if not name:
        raise HTTPException(400, "Informe seu nome.")
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(400, "Informe um e-mail válido.")
    if len(body.password) < 6:
        raise HTTPException(400, "A senha deve ter no mínimo 6 caracteres.")

    rate_key = f"reg:{request.client.host if request.client else 'x'}"
    if not _rate_ok(rate_key):
        raise HTTPException(429, "Muitas tentativas. Aguarde alguns minutos.")

    is_admin = email == _admin_email()
    if is_admin:
        configured_pin = getattr(settings, "ADMIN_PIN", "")
        if not configured_pin or (body.pin or "") != configured_pin:
            _rate_fail(rate_key)
            raise HTTPException(403, "Para cadastrar o e-mail do administrador informe o PIN correto.")

    result   = await session.execute(select(User).where(User.email == email))
    existing = result.scalar_one_or_none()

    if existing:
        # Admin pré-existente sem senha (ex.: entrou antes via Google) conclui o cadastro definindo a senha
        if is_admin and not existing.password_hash:
            existing.password_hash = hash_password(body.password)
            existing.name, existing.role, existing.status = name, "admin", "active"
            await session.commit()
            return {"status": "active", "message": "Conta de administrador criada. Faça login."}
        raise HTTPException(409, "Já existe uma conta cadastrada com este e-mail.")

    session.add(User(
        email=email, name=name, password_hash=hash_password(body.password),
        role="admin" if is_admin else "editor",
        status="active" if is_admin else "pending",
    ))
    await session.commit()

    if is_admin:
        return {"status": "active", "message": "Conta de administrador criada. Faça login."}
    return {"status": "pending", "message": "Cadastro enviado! Aguarde a aprovação do administrador para acessar."}


@router.post("/login")
async def login(body: LoginBody, request: Request, session: AsyncSession = Depends(get_session)):
    email = body.email.strip().lower()
    rate_key = f"login:{email}:{request.client.host if request.client else 'x'}"
    if not _rate_ok(rate_key):
        raise HTTPException(429, "Muitas tentativas. Aguarde alguns minutos.")

    result = await session.execute(select(User).where(User.email == email))
    user   = result.scalar_one_or_none()

    if not user or not user.password_hash:
        _rate_fail(rate_key)
        raise HTTPException(401, "E-mail ou senha inválidos.")
    if not verify_password(body.password, user.password_hash):
        _rate_fail(rate_key)
        raise HTTPException(401, "E-mail ou senha inválidos.")

    ensure_active(user)   # pending/blocked → 403 com mensagem clara

    _LOGIN_FAILURES.pop(rate_key, None)
    user.last_login_at = datetime.utcnow()
    await session.commit()
    return issue_tokens(user.id)


# ── Gestão de usuários (admin) ────────────────────────────────

@router.get("/users")
async def list_users(admin: User = Depends(require_admin), session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(User).order_by(User.created_at.desc()))
    users  = [_serialize_user(u) for u in result.scalars().all()]
    order  = {"pending": 0, "active": 1, "blocked": 2}
    users.sort(key=lambda u: order.get(u["status"], 3))
    return users


@router.patch("/users/{user_id}")
async def update_user(
    user_id: str,
    body: UserUpdateBody,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(404, "Usuário não encontrado.")

    protected = target.email.lower() == _admin_email() or target.id == admin.id
    if body.status is not None:
        if body.status not in ("pending", "active", "blocked"):
            raise HTTPException(400, "Status inválido.")
        if protected and body.status != "active":
            raise HTTPException(400, "Não é possível bloquear o administrador principal nem a si mesmo.")
        target.status = body.status
    if body.role is not None:
        if body.role not in ("admin", "editor"):
            raise HTTPException(400, "Perfil inválido.")
        if protected and body.role != "admin":
            raise HTTPException(400, "Não é possível rebaixar o administrador principal nem a si mesmo.")
        target.role = body.role

    await session.commit()
    await session.refresh(target)
    return _serialize_user(target)


@router.delete("/users/{user_id}", status_code=204)
async def delete_user(
    user_id: str,
    admin: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(404, "Usuário não encontrado.")
    if target.email.lower() == _admin_email() or target.id == admin.id:
        raise HTTPException(400, "Não é possível remover o administrador principal nem a si mesmo.")
    await session.delete(target)
    await session.commit()


# ── Refresh JWT ───────────────────────────────────────────────

@router.post("/refresh")
async def refresh(refresh_token: str, session: AsyncSession = Depends(get_session)):
    user_id = decode_token(refresh_token, "refresh")
    result  = await session.execute(select(User).where(User.id == user_id))
    user    = result.scalar_one_or_none()
    if not user:
        raise HTTPException(401, "Usuário não encontrado")
    ensure_active(user)
    return issue_tokens(user.id)



