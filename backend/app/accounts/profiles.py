from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.accounts.models import ProfileUnlock, ViewerProfile, utcnow
from app.accounts.routes import confirm_password, mutation
from app.accounts.schemas import ConfirmInput, PinInput, ProfileInput, ProfilePublic
from app.accounts.security import (
    UNLOCK_LIFETIME,
    Principal,
    current_principal,
    hash_secret,
    throttle,
    verify_secret,
)
from app.db import get_db

router = APIRouter(prefix="/profiles", tags=["viewer profiles"])


def owned_profile(profile_id: str, principal: Principal, db: Session) -> ViewerProfile:
    profile = db.scalar(
        select(ViewerProfile).where(
            ViewerProfile.id == profile_id,
            ViewerProfile.user_id == principal.user.id,
        )
    )
    if not profile:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
    return profile


def accessible_profile(profile_id: str, principal: Principal, db: Session) -> ViewerProfile:
    """Use for every endpoint that reads or changes a viewer's private data."""
    profile = owned_profile(profile_id, principal, db)
    if profile.pin_hash and not db.scalar(
        select(ProfileUnlock).where(
            ProfileUnlock.session_id == principal.session.id,
            ProfileUnlock.profile_id == profile.id,
            ProfileUnlock.expires_at > utcnow(),
        )
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Profile PIN required")
    return profile


def selected_profile_age(profile_id: str | None, request: Request, db: Session) -> str | None:
    if not profile_id:
        return None
    principal = current_principal(request, db)
    return accessible_profile(profile_id, principal, db).age_limit


@router.get("", response_model=list[ProfilePublic])
def list_profiles(principal: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    return db.scalars(
        select(ViewerProfile)
        .where(ViewerProfile.user_id == principal.user.id)
        .order_by(ViewerProfile.created_at, ViewerProfile.id)
    ).all()


@router.get("/{profile_id}", response_model=ProfilePublic)
def get_profile(
    profile_id: str,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    return accessible_profile(profile_id, principal, db)


@router.post("", response_model=ProfilePublic, status_code=201, dependencies=mutation)
def create_profile(
    data: ProfileInput,
    request: Request,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    confirm_password(principal.user, data.account_password.get_secret_value(), request, db)
    count = (
        db.scalar(
            select(func.count())
            .select_from(ViewerProfile)
            .where(
                ViewerProfile.user_id == principal.user.id,
            )
        )
        or 0
    )
    if count >= 8:
        raise HTTPException(status.HTTP_409_CONFLICT, "A maximum of eight profiles is allowed")
    profile = ViewerProfile(
        user_id=principal.user.id,
        display_name=data.display_name,
        avatar=data.avatar,
        languages=data.languages,
        genres=data.genres,
        age_limit=data.age_limit,
        pin_hash=hash_secret(data.pin) if data.pin else None,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@router.put("/{profile_id}", response_model=ProfilePublic, dependencies=mutation)
def update_profile(
    profile_id: str,
    data: ProfileInput,
    request: Request,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = owned_profile(profile_id, principal, db)
    confirm_password(principal.user, data.account_password.get_secret_value(), request, db)
    profile.display_name, profile.avatar = data.display_name, data.avatar
    profile.languages, profile.genres, profile.age_limit = (
        data.languages,
        data.genres,
        data.age_limit,
    )
    if "pin" in data.model_fields_set:
        profile.pin_hash = hash_secret(data.pin) if data.pin else None
        db.execute(delete(ProfileUnlock).where(ProfileUnlock.profile_id == profile.id))
    db.commit()
    db.refresh(profile)
    return profile


@router.delete("/{profile_id}", dependencies=mutation)
def remove_profile(
    profile_id: str,
    request: Request,
    data: ConfirmInput,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = owned_profile(profile_id, principal, db)
    confirm_password(principal.user, data.password.get_secret_value(), request, db)
    db.delete(profile)
    db.commit()
    return {"ok": True}


@router.post("/{profile_id}/unlock", dependencies=mutation)
def unlock_profile(
    profile_id: str,
    data: PinInput,
    request: Request,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
):
    profile = owned_profile(profile_id, principal, db)
    if profile.pin_hash:
        throttle(db, request, "profile-pin", profile.id)
        if not verify_secret(profile.pin_hash, data.pin):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Incorrect profile PIN")
        grant = db.get(ProfileUnlock, (principal.session.id, profile.id))
        if grant:
            grant.expires_at = utcnow() + UNLOCK_LIFETIME
        else:
            db.add(
                ProfileUnlock(
                    session_id=principal.session.id,
                    profile_id=profile.id,
                    expires_at=utcnow() + UNLOCK_LIFETIME,
                )
            )
        db.commit()
    return {"ok": True}
