from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.accounts.models import PlaybackProgress, Role, User, UserSession, utcnow
from app.accounts.security import Principal, require_permission, trusted_origin
from app.administration.models import PlatformSettings
from app.catalog import repository
from app.catalog.importing import import_candidate
from app.catalog.models import (
    AuditEvent,
    Genre,
    Movie,
    MovieGenre,
    SourceVerification,
    VerificationStatus,
)
from app.catalog.providers.blender import PROJECTS, BlenderProviderError, fetch_blender_candidate
from app.db import get_db
from app.media.jobs import MediaJob
from app.media.records import record_rights_review
from app.media.worker import queue_check

router = APIRouter(prefix="/admin", tags=["administration"])
public = APIRouter(prefix="/site", tags=["platform"])
catalog_access = require_permission("catalog:manage")
users_access = require_permission("users:manage")
platform_access = require_permission("platform:manage")


def audit(db: Session, actor: Principal, action: str, kind: str, target: str, **details: object):
    db.add(AuditEvent(actor_id=actor.user.id, action=action, resource_type=kind,
                      resource_id=target, details=details))


def settings_row(db: Session) -> PlatformSettings:
    row = db.get(PlatformSettings, 1)
    if row is None:
        row = PlatformSettings(id=1, brand_name="Cinevora", maintenance=False, featured_movie_ids=[])
        db.add(row)
        db.flush()
    return row


class SiteInput(BaseModel):
    brand_name: str = Field(min_length=1, max_length=60)
    maintenance: bool
    featured_movie_ids: list[str] = Field(default_factory=list, max_length=10)


class UserUpdate(BaseModel):
    active: bool | None = None
    role: str | None = Field(default=None, max_length=32)


class DisableInput(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class CheckInput(BaseModel):
    allow_temporary_copy: bool = False


class ImportInput(BaseModel):
    video_ids: list[str] = Field(min_length=1, max_length=10)
    resolution: int | None = Field(default=None, ge=240, le=1080)


class RightsInput(BaseModel):
    approved: bool
    notes: str = Field(min_length=10, max_length=4000)


def site_view(row: PlatformSettings) -> dict:
    return {"brand_name": row.brand_name, "maintenance": row.maintenance,
            "featured_movie_ids": row.featured_movie_ids}


def ensure_open(db: Session = Depends(get_db)) -> None:
    row = db.get(PlatformSettings, 1)
    if row and row.maintenance:
        raise HTTPException(503, "Cinevora is temporarily in maintenance mode")


@public.get("")
def site(response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    row = db.get(PlatformSettings, 1)
    if row is None:
        return {"brand_name": "Cinevora", "maintenance": False, "featured_movie_ids": []}
    # Only expose currently published titles, even if a featured source was disabled.
    ids = [id for id in row.featured_movie_ids if repository.get_verified_movie(db, id)]
    return {**site_view(row), "featured_movie_ids": ids}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), _actor: Principal = Depends(platform_access)):
    def count(model, *conditions):
        return db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0

    published = repository._publication_evidence_complete()
    visible = (Movie.verification_status == VerificationStatus.VERIFIED,
               Movie.verified_at.is_not(None), *published)
    return {
        "users": count(User),
        "published_films": count(Movie, Movie.kind == "film", *visible),
        "published_series": len(repository.list_verified_series(db, limit=100000)),
        "verified_sources": count(Movie, *visible),
        "failed_sources": count(Movie, Movie.verification_status.in_([
            VerificationStatus.FAILED, VerificationStatus.TEMPORARILY_UNAVAILABLE])),
        "viewing_records": count(PlaybackProgress),
        "processing_jobs": count(MediaJob, MediaJob.status.in_(["queued", "running"])),
        "recorded_position_seconds": db.scalar(select(func.coalesce(func.sum(PlaybackProgress.current_time), 0))) or 0,
        "popular_genres": [{"name": name, "viewing_records": n} for name, n in
            db.execute(select(Genre.name, func.count()).select_from(MovieGenre)
              .join(Genre, Genre.key == MovieGenre.genre_key)
              .join(PlaybackProgress, PlaybackProgress.movie_id == MovieGenre.movie_id)
              .group_by(Genre.name).order_by(func.count().desc()).limit(10))],
    }


@router.get("/users")
def users(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
          db: Session = Depends(get_db), _actor: Principal = Depends(users_access)):
    rows = db.scalars(select(User).order_by(User.created_at.desc()).offset(offset).limit(limit))
    return [{"id": u.id, "email": u.email, "role": u.role_key, "active": u.active,
             "created_at": u.created_at} for u in rows]


@router.patch("/users/{user_id}", dependencies=[Depends(trusted_origin)])
def update_user(user_id: str, data: UserUpdate, db: Session = Depends(get_db),
                actor: Principal = Depends(users_access)):
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not user:
        raise HTTPException(404, "User not found")
    if user.id == actor.user.id:
        raise HTTPException(403, "Cannot change your own administrative access")
    permissions = {p.key for p in actor.user.role.permissions}
    if user.role_key in {"administrator", "super_administrator"} and "roles:manage" not in permissions:
        raise HTTPException(403, "Cannot manage privileged accounts")
    before = {"role": user.role_key, "active": user.active}
    if data.role is not None:
        if "roles:manage" not in permissions:
            raise HTTPException(403, "Role management permission required")
        role = db.get(Role, data.role)
        if role is None or data.role == "guest":
            raise HTTPException(422, "Unknown account role")
        user.role_key = role.key
    if data.active is not None:
        user.active = data.active
        if not data.active:
            db.execute(update(UserSession).where(UserSession.user_id == user.id,
                       UserSession.revoked_at.is_(None)).values(revoked_at=utcnow()))
    audit(db, actor, "user.update", "user", user.id, before=before,
          after={"role": user.role_key, "active": user.active})
    db.commit()
    return {"id": user.id, "role": user.role_key, "active": user.active}


@router.get("/movies")
def movies(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
           db: Session = Depends(get_db), _actor: Principal = Depends(catalog_access)):
    rows = db.scalars(select(Movie).order_by(Movie.title).offset(offset).limit(limit))
    return [{"id": m.id, "title": m.title, "status": m.verification_status.value,
             "source_provider": m.source_provider, "source_url": m.source_url,
             "license_type": m.license_type, "license_url": m.license_url,
             "rights_holder": m.rights_holder, "attribution": m.attribution,
             "failures": m.consecutive_source_failures} for m in rows]


@router.get("/imports/blender")
def blender_projects(_actor: Principal = Depends(catalog_access)):
    return [{"video_id": key, "title": project.title, "license_url": project.license_url,
             "rights_reference": project.rights_reference} for key, project in PROJECTS.items()]


@router.post("/imports/blender", dependencies=[Depends(trusted_origin)])
def import_blender(data: ImportInput, db: Session = Depends(get_db),
                   actor: Principal = Depends(catalog_access)):
    results = []
    for video_id in dict.fromkeys(data.video_ids):
        try:
            candidate = fetch_blender_candidate(video_id, data.resolution)
            movie, created = import_candidate(db, candidate)
            audit(db, actor, "movie.import", "movie", movie.id, provider="blender_open_movies", created=created)
            db.commit()
            results.append({"video_id": video_id, "movie_id": movie.id, "created": created})
        except BlenderProviderError as error:
            results.append({"video_id": video_id, "error": str(error)})
    return results


@router.post("/movies/{movie_id}/rights-review", dependencies=[Depends(trusted_origin)])
def rights_review(movie_id: str, data: RightsInput, db: Session = Depends(get_db),
                  actor: Principal = Depends(catalog_access)):
    movie = db.get(Movie, movie_id)
    if not movie:
        raise HTTPException(404, "Movie not found")
    try:
        review = record_rights_review(db, movie, approved=data.approved, reviewer=actor.user.email,
                                      notes=data.notes)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    audit(db, actor, "rights.review", "movie", movie.id, review_id=review.id, approved=data.approved)
    db.commit()
    return {"id": review.id, "approved": review.approved}


@router.get("/movies/{movie_id}/verification")
def verification(movie_id: str, db: Session = Depends(get_db),
                 _actor: Principal = Depends(catalog_access)):
    if not db.get(Movie, movie_id):
        raise HTTPException(404, "Movie not found")
    rows = db.scalars(select(SourceVerification).where(SourceVerification.movie_id == movie_id)
                      .order_by(SourceVerification.checked_at.desc()).limit(50))
    return [{"id": r.id, "checked_at": r.checked_at, "passed": r.passed, "error": r.error,
             "source_kind": r.source_kind, "duration_seconds": r.duration_seconds,
             "video_codec": r.video_codec, "audio_codec": r.audio_codec,
             "width": r.width, "height": r.height} for r in rows]


@router.post("/movies/{movie_id}/disable", dependencies=[Depends(trusted_origin)])
def disable(movie_id: str, data: DisableInput, db: Session = Depends(get_db),
            actor: Principal = Depends(catalog_access)):
    movie = db.get(Movie, movie_id)
    if not movie:
        raise HTTPException(404, "Movie not found")
    movie.verification_status = VerificationStatus.DISABLED
    movie.verified_at = None
    audit(db, actor, "movie.disable", "movie", movie.id, reason=data.reason)
    db.commit()
    return {"id": movie.id, "status": movie.verification_status.value}


@router.post("/movies/{movie_id}/check", dependencies=[Depends(trusted_origin)])
def check_movie(movie_id: str, data: CheckInput, db: Session = Depends(get_db),
                actor: Principal = Depends(catalog_access)):
    movie = db.get(Movie, movie_id)
    if not movie:
        raise HTTPException(404, "Movie not found")
    try:
        job = queue_check(db, movie, allow_temporary_copy=data.allow_temporary_copy)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    audit(db, actor, "media.queue", "movie", movie.id, job_id=job.id,
          allow_temporary_copy=data.allow_temporary_copy)
    db.commit()
    return {"id": job.id, "status": job.status}


@router.get("/jobs")
def jobs(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
         db: Session = Depends(get_db), _actor: Principal = Depends(catalog_access)):
    rows = db.execute(select(MediaJob, Movie.title).join(Movie, Movie.id == MediaJob.movie_id)
                      .order_by(MediaJob.available_at.desc()).offset(offset).limit(limit))
    return [{"id": j.id, "movie_id": j.movie_id, "title": title, "status": j.status,
             "attempts": j.attempts, "available_at": j.available_at, "finished_at": j.finished_at,
             "error": j.error} for j, title in rows]


@router.get("/settings")
def get_platform(db: Session = Depends(get_db), _actor: Principal = Depends(platform_access)):
    return site_view(settings_row(db))


@router.put("/settings", dependencies=[Depends(trusted_origin)])
def update_platform(data: SiteInput, db: Session = Depends(get_db),
                    actor: Principal = Depends(platform_access)):
    name = data.brand_name.strip()
    if not name or len(set(data.featured_movie_ids)) != len(data.featured_movie_ids):
        raise HTTPException(422, "Invalid brand name or duplicate featured titles")
    if any(repository.get_verified_movie(db, id) is None for id in data.featured_movie_ids):
        raise HTTPException(422, "Featured titles must be published and verified")
    row = settings_row(db)
    row.brand_name, row.maintenance, row.featured_movie_ids = name, data.maintenance, data.featured_movie_ids
    audit(db, actor, "platform.update", "platform", "settings", **site_view(row))
    db.commit()
    return site_view(row)


@router.get("/audit")
def audit_log(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
              db: Session = Depends(get_db), _actor: Principal = Depends(platform_access)):
    rows = db.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc()).offset(offset).limit(limit))
    return [{"id": r.id, "actor_id": r.actor_id, "action": r.action, "resource_type": r.resource_type,
             "resource_id": r.resource_id, "details": r.details, "created_at": r.created_at} for r in rows]
