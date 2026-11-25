"""Local accounts and opaque, revocable server sessions for the office origin."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit
from uuid import UUID

from allin_persistence import AuditEvent
from allin_persistence.office_models import LocalAccount, LoginSession
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from allin_api.config import get_settings
from allin_api.database import get_session_factory

router = APIRouter(prefix="/auth", tags=["session"])
hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
_dummy = hasher.hash(secrets.token_urlsafe(32))
COOKIE = "allin_session"
SAFE = {"GET", "HEAD", "OPTIONS"}


def _origin_key(origin):
    port = origin.port
    default_port = {"http": 80, "https": 443}.get(origin.scheme)
    return origin.scheme, origin.hostname, port if port is not None else default_port


def same_origin(actual: str | None, expected: str) -> bool:
    if not actual:
        return False
    try:
        left, right = urlsplit(actual), urlsplit(expected)
        return (
            _origin_key(left) == _origin_key(right)
            and left.username is None
            and left.password is None
            and left.path in {"", "/"}
            and not left.query
            and not left.fragment
        )
    except ValueError:
        return False


def utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def token_hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def identity(cookie: str | None) -> dict | None:
    if not cookie or len(cookie) > 200:
        return None
    with get_session_factory()() as db:
        row = db.get(LoginSession, token_hash(cookie))
        if row is None or utc(row.expires_at) <= datetime.now(UTC):
            return None
        account = db.get(LocalAccount, row.actor_id)
        if not account or not account.active:
            return None
        return {
            "actor_id": account.actor_id,
            "username": account.username,
            "role": account.role,
            "csrf_token": row.csrf_token,
        }


def _write_rejection(request, who, settings):
    path = request.url.path
    if not same_origin(request.headers.get("origin"), settings.allin_public_origin):
        return JSONResponse({"detail": "Origen no autorizado."}, status_code=403)
    if path == "/auth/login":
        return None
    if not who or not secrets.compare_digest(
        request.headers.get("x-allin-csrf", ""), who["csrf_token"]
    ):
        return JSONResponse({"detail": "Sesion no valida."}, status_code=403)
    if not path.startswith("/auth/") and who["role"] != "admin":
        return JSONResponse({"detail": "Tu cuenta es de consulta."}, status_code=403)
    if (settings.allin_shared_root / "maintenance.json").exists():
        return JSONResponse({"detail": "Mantenimiento en curso."}, status_code=503)
    return None


def _office_response_headers(response, path, web):
    if not web or path.startswith(("/auth/", "/system/")):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def _serves_office_ui(path):
    return path in {"/", "/favicon.ico"} or path.startswith(("/app", "/assets/"))


class OfficeAccessMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        settings = get_settings()
        path = request.url.path
        if not settings.allin_auth_enabled:
            return await call_next(request)
        public = path in {"/health", "/auth/login", "/auth/me"}
        web = _serves_office_ui(path)
        who = await run_in_threadpool(identity, request.cookies.get(COOKIE))
        request.state.identity = who
        request.state.actor_id = who["actor_id"] if who else None
        if not public and not web and who is None:
            return JSONResponse({"detail": "Inicia sesion para continuar."}, status_code=401)
        if request.method not in SAFE:
            rejection = _write_rejection(request, who, settings)
            if rejection is not None:
                return rejection
        response = await call_next(request)
        return _office_response_headers(response, path, web)


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


def _verify_login(account, password, now):
    try:
        valid = hasher.verify(account.password_hash if account else _dummy, password)
    except VerificationError:
        return False
    return bool(
        account
        and valid
        and account.active
        and (account.locked_until is None or utc(account.locked_until) <= now)
    )


def _record_failed_login(db, account, now):
    if account is None:
        return
    account.failures += 1
    if account.failures >= 5:
        account.locked_until = now + timedelta(minutes=15)
    db.commit()


@router.post("/login")
def login(body: Credentials, response: Response):
    settings = get_settings()
    if not settings.allin_auth_enabled:
        raise HTTPException(404)
    now = datetime.now(UTC)
    with get_session_factory()() as db:
        account = db.scalar(
            select(LocalAccount)
            .where(LocalAccount.username == body.username.strip().casefold())
            .with_for_update()
        )
        if not _verify_login(account, body.password, now):
            _record_failed_login(db, account, now)
            raise HTTPException(401, "Usuario o contrasena no validos. Intenta mas tarde.")
        account.failures = 0
        account.locked_until = None
        if hasher.check_needs_rehash(account.password_hash):
            account.password_hash = hasher.hash(body.password)
        token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
        db.execute(delete(LoginSession).where(LoginSession.expires_at < now))
        db.add(
            LoginSession(
                token_hash=token_hash(token),
                actor_id=account.actor_id,
                csrf_token=csrf,
                expires_at=now + timedelta(hours=settings.allin_session_hours),
            )
        )
        db.commit()
        response.set_cookie(
            COOKIE,
            token,
            httponly=True,
            secure=settings.allin_cookie_secure,
            samesite="strict",
            max_age=settings.allin_session_hours * 3600,
        )
        return {
            "enabled": True,
            "username": account.username,
            "role": account.role,
            "csrf_token": csrf,
        }


@router.get("/me")
def me(request: Request):
    if not get_settings().allin_auth_enabled:
        return {"enabled": False, "role": "admin"}
    who = getattr(request.state, "identity", None)
    if not who:
        raise HTTPException(401, "Inicia sesion.")
    return {
        "enabled": True,
        **{key: str(value) if isinstance(value, UUID) else value for key, value in who.items()},
    }


@router.post("/logout")
def logout(request: Request, response: Response):
    with get_session_factory()() as db:
        db.execute(
            delete(LoginSession).where(
                LoginSession.token_hash == token_hash(request.cookies.get(COOKIE, ""))
            )
        )
        db.commit()
    response.delete_cookie(
        COOKIE, secure=get_settings().allin_cookie_secure, httponly=True, samesite="strict"
    )
    return {"ok": True}


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=12, max_length=200)


@router.post("/password")
def change_password(body: PasswordChange, request: Request):
    who = getattr(request.state, "identity", None)
    if not who:
        raise HTTPException(401)
    with get_session_factory()() as db:
        account = db.get(LocalAccount, who["actor_id"])
        try:
            hasher.verify(account.password_hash, body.current_password)
        except VerificationError:
            raise HTTPException(400, "Contrasena actual no valida.") from None
        account.password_hash = hasher.hash(body.new_password)
        db.execute(delete(LoginSession).where(LoginSession.actor_id == account.actor_id))
        db.add(
            AuditEvent(
                actor_id=account.actor_id,
                entity_type="local_account",
                entity_id=str(account.actor_id),
                action="password_changed",
            )
        )
        db.commit()
    return {"ok": True, "login_required": True}
