import logging
import smtplib
import ssl
from datetime import UTC, timedelta
from email.message import EmailMessage

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.accounts.models import RefreshToken, ResetToken, User, UserSession, ViewerProfile, utcnow
from app.accounts.schemas import (
    AccountPublic,
    ConfirmInput,
    EmailInput,
    LoginInput,
    RegisterInput,
    ResetInput,
    SessionPublic,
)
from app.accounts.security import (
    ACCESS_LIFETIME,
    REFRESH_COOKIE,
    SESSION_LIFETIME,
    Principal,
    clear_auth_cookies,
    current_principal,
    digest,
    dummy_hash,
    hash_secret,
    issue_session,
    new_token,
    set_auth_cookies,
    throttle,
    trusted_origin,
    verify_secret,
)
from app.catalog.models import Movie, VerificationStatus
from app.core.config import get_settings
from app.creators.models import CreatorSubmission
from app.db import get_db

router = APIRouter(prefix="/auth", tags=["accounts"])
mutation = [Depends(trusted_origin)]
logger = logging.getLogger(__name__)


def account_public(user: User) -> AccountPublic:
    return AccountPublic(
        id=user.id,
        email=user.email,
        role=user.role_key,
        permissions=sorted(p.key for p in user.role.permissions),
    )


def login_response(db: Session, user: User, request: Request, response: Response) -> AccountPublic:
    access, refresh, _session = issue_session(db, user, request.headers.get("user-agent", ""))
    set_auth_cookies(response, access, refresh, int(SESSION_LIFETIME.total_seconds()))
    return account_public(user)


@router.post("/register", response_model=AccountPublic, status_code=201, dependencies=mutation)
def register(
    data: RegisterInput, request: Request, response: Response, db: Session = Depends(get_db)
):
    email = str(data.email).casefold()
    throttle(db, request, "register", email)
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with that email already exists")
    user = User(email=email, password_hash=hash_secret(data.password.get_secret_value()))
    db.add(user)
    try:
        db.flush()
        db.add(ViewerProfile(user_id=user.id, display_name=data.display_name))
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "An account with that email already exists"
        ) from error
    return login_response(db, user, request, response)


@router.post("/login", response_model=AccountPublic, dependencies=mutation)
def login(data: LoginInput, request: Request, response: Response, db: Session = Depends(get_db)):
    email = str(data.email).casefold()
    throttle(db, request, "login", email)
    user = db.scalar(select(User).where(User.email == email))
    valid = verify_secret(
        user.password_hash if user else dummy_hash(), data.password.get_secret_value()
    )
    if not valid or not user or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return login_response(db, user, request, response)


@router.get("/me", response_model=AccountPublic)
def me(response: Response, principal: Principal = Depends(current_principal)):
    response.headers["Cache-Control"] = "no-store"
    return account_public(principal.user)


@router.post("/refresh", response_model=AccountPublic, dependencies=mutation)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(REFRESH_COOKIE, "")
    record = db.get(RefreshToken, digest(token)) if token else None
    now = utcnow()
    session = db.get(UserSession, record.session_id) if record else None
    user = db.get(User, session.user_id) if session else None
    if not record or not session or not user or not user.active or session.revoked_at:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    consumed = db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token_hash == record.token_hash,
            RefreshToken.used_at.is_(None),
            RefreshToken.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    ).rowcount
    if consumed != 1:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    access, next_refresh = new_token(), new_token()
    expires = (
        session.expires_at.replace(tzinfo=UTC)
        if session.expires_at.tzinfo is None
        else session.expires_at
    )
    remaining = max(0, int((expires - now).total_seconds()))
    if not remaining:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    session.access_hash = digest(access)
    session.access_expires_at = min(now + ACCESS_LIFETIME, expires)
    db.add(RefreshToken(token_hash=digest(next_refresh), session_id=session.id, expires_at=expires))
    db.commit()
    set_auth_cookies(response, access, next_refresh, remaining)
    return account_public(user)


@router.post("/logout", dependencies=mutation)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(REFRESH_COOKIE, "")
    record = db.get(RefreshToken, digest(token)) if token else None
    if record:
        session = db.get(UserSession, record.session_id)
        if session:
            session.revoked_at = utcnow()
            db.commit()
    clear_auth_cookies(response)
    return {"ok": True}


@router.get("/sessions", response_model=list[SessionPublic])
def sessions(
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    items = db.scalars(
        select(UserSession)
        .where(
            UserSession.user_id == principal.user.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utcnow(),
        )
        .order_by(UserSession.created_at.desc())
    ).all()
    return [
        SessionPublic(
            id=s.id,
            device=s.device,
            created_at=s.created_at,
            expires_at=s.expires_at,
            current=s.id == principal.session.id,
        )
        for s in items
    ]


@router.delete("/sessions/{session_id}", dependencies=mutation)
def revoke_session(
    session_id: str,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    session = db.scalar(
        select(UserSession).where(
            UserSession.id == session_id, UserSession.user_id == principal.user.id
        )
    )
    if not session:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    session.revoked_at = utcnow()
    db.commit()
    if session.id == principal.session.id:
        clear_auth_cookies(response)
    return {"ok": True}


def confirm_password(user: User, password: str, request: Request, db: Session) -> None:
    throttle(db, request, "confirm", user.id)
    if not verify_secret(user.password_hash, password):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Incorrect account password")


@router.post("/delete-account", dependencies=mutation)
def delete_account(
    data: ConfirmInput,
    request: Request,
    response: Response,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    confirm_password(principal.user, data.password.get_secret_value(), request, db)
    submissions = select(CreatorSubmission.movie_id).where(CreatorSubmission.creator_id == principal.user.id)
    db.execute(update(Movie).where(Movie.id.in_(submissions)).values(
        verification_status=VerificationStatus.DISABLED, verified_at=None,
    ))
    db.execute(update(CreatorSubmission).where(CreatorSubmission.creator_id == principal.user.id)
               .values(status="withdrawn"))
    db.delete(principal.user)
    db.commit()
    clear_auth_cookies(response)
    return {"ok": True}


def send_reset_email(email: str, token: str) -> None:
    settings = get_settings()
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = email
    message["Subject"] = "Reset your Cinevora password"
    message.set_content(
        f"Reset your password within 30 minutes:\n{settings.frontend_url.rstrip('/')}/account/reset#token={token}\n"
        "If you did not request this, ignore this message."
    )
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException):
        logger.warning("Password reset email delivery failed")


@router.post("/password-reset/request", dependencies=mutation)
def request_reset(
    data: EmailInput, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)
):
    email = str(data.email).casefold()
    throttle(db, request, "reset", email)
    settings = get_settings()
    user = db.scalar(select(User).where(User.email == email, User.active.is_(True)))
    if user and settings.smtp_host and settings.smtp_from:
        token = new_token()
        db.add(
            ResetToken(
                token_hash=digest(token),
                user_id=user.id,
                expires_at=utcnow() + timedelta(minutes=30),
            )
        )
        db.commit()
        background.add_task(send_reset_email, email, token)
    return {
        "message": "If the account exists and email delivery is configured, a reset link will be sent."
    }


@router.post("/password-reset/confirm", dependencies=mutation)
def reset_password(
    data: ResetInput, request: Request, response: Response, db: Session = Depends(get_db)
):
    token_hash = digest(data.token.get_secret_value())
    throttle(db, request, "reset-confirm", token_hash)
    now = utcnow()
    record = db.get(ResetToken, token_hash)
    if not record:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired reset link")
    consumed = db.execute(
        update(ResetToken)
        .where(
            ResetToken.token_hash == token_hash,
            ResetToken.used_at.is_(None),
            ResetToken.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    ).rowcount
    if consumed != 1:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired reset link")
    user = db.get(User, record.user_id)
    if not user or not user.active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired reset link")
    user.password_hash = hash_secret(data.password.get_secret_value())
    db.execute(update(UserSession).where(UserSession.user_id == user.id).values(revoked_at=now))
    db.execute(
        update(ResetToken)
        .where(ResetToken.user_id == user.id, ResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    db.commit()
    clear_auth_cookies(response)
    return {"ok": True}
