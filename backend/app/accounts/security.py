import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.accounts.models import AuthAttempt, RefreshToken, User, UserSession, utcnow
from app.core.config import get_settings
from app.db import get_db

ACCESS_LIFETIME = timedelta(minutes=15)
SESSION_LIFETIME = timedelta(days=30)
UNLOCK_LIFETIME = timedelta(minutes=15)
ACCESS_COOKIE = "cinevora_access"
REFRESH_COOKIE = "cinevora_refresh"
hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, type=Type.ID)


def hash_secret(value: str) -> str:
    return hasher.hash(value)


def verify_secret(encoded: str, value: str) -> bool:
    try:
        return hasher.verify(encoded, value)
    except (VerificationError, InvalidHashError):
        return False


@lru_cache
def dummy_hash() -> str:
    return hash_secret(secrets.token_urlsafe(32))


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def trusted_origin(request: Request) -> None:
    allowed = {origin.strip().rstrip("/") for origin in get_settings().allowed_origins.split(",")}
    if request.headers.get("origin", "").rstrip("/") not in allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Untrusted request origin")


def throttle(db: Session, request: Request, action: str, subject: str) -> None:
    """Bound credential and PIN attempts across processes using the database."""
    now = utcnow()
    subject_hash = digest(subject.casefold())
    address_hash = digest(request.client.host if request.client else "unknown")
    since = now - timedelta(minutes=15)
    subject_count = (
        db.scalar(
            select(func.count())
            .select_from(AuthAttempt)
            .where(
                AuthAttempt.action == action,
                AuthAttempt.subject_hash == subject_hash,
                AuthAttempt.created_at >= since,
            )
        )
        or 0
    )
    address_count = (
        db.scalar(
            select(func.count())
            .select_from(AuthAttempt)
            .where(
                AuthAttempt.address_hash == address_hash,
                AuthAttempt.created_at >= since,
            )
        )
        or 0
    )
    if subject_count >= 10 or address_count >= 60:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many attempts. Try again later.",
            headers={"Retry-After": "900"},
        )
    db.execute(delete(AuthAttempt).where(AuthAttempt.created_at < now - timedelta(days=1)))
    db.add(AuthAttempt(action=action, subject_hash=subject_hash, address_hash=address_hash))
    db.commit()


@dataclass
class Principal:
    user: User
    session: UserSession


def current_principal(request: Request, db: Session = Depends(get_db)) -> Principal:
    token = request.cookies.get(ACCESS_COOKIE)
    if token:
        now = utcnow()
        session = db.scalar(
            select(UserSession).where(
                UserSession.access_hash == digest(token),
                UserSession.revoked_at.is_(None),
                UserSession.access_expires_at > now,
                UserSession.expires_at > now,
            )
        )
        user = db.get(User, session.user_id) if session else None
        if session and user and user.active:
            return Principal(user, session)
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")


def require_permission(permission: str):
    def check(principal: Principal = Depends(current_principal)) -> Principal:
        if permission not in {item.key for item in principal.user.role.permissions}:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Permission required")
        return principal

    return check


def set_auth_cookies(response: Response, access: str, refresh: str, remaining: int) -> None:
    settings = get_settings()
    secure = settings.cookie_secure or settings.app_env == "production"
    common = {"httponly": True, "secure": secure, "samesite": "lax"}
    response.set_cookie(
        ACCESS_COOKIE,
        access,
        max_age=min(int(ACCESS_LIFETIME.total_seconds()), remaining),
        path="/",
        **common,
    )
    response.set_cookie(REFRESH_COOKIE, refresh, max_age=remaining, path="/api/v1/auth", **common)
    response.headers["Cache-Control"] = "no-store"


def clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    secure = settings.cookie_secure or settings.app_env == "production"
    response.delete_cookie(ACCESS_COOKIE, path="/", secure=secure, httponly=True, samesite="lax")
    response.delete_cookie(
        REFRESH_COOKIE, path="/api/v1/auth", secure=secure, httponly=True, samesite="lax"
    )
    response.headers["Cache-Control"] = "no-store"


def issue_session(db: Session, user: User, device: str) -> tuple[str, str, UserSession]:
    now = utcnow()
    access, refresh = new_token(), new_token()
    session = UserSession(
        user_id=user.id,
        access_hash=digest(access),
        access_expires_at=now + ACCESS_LIFETIME,
        expires_at=now + SESSION_LIFETIME,
        device=device[:256] or "Unknown device",
    )
    db.add(session)
    db.flush()
    db.add(
        RefreshToken(
            token_hash=digest(refresh), session_id=session.id, expires_at=session.expires_at
        )
    )
    db.commit()
    return access, refresh, session
