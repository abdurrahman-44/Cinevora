import hashlib
import os
import tempfile
from pathlib import Path

from anyio import fail_after
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.accounts.models import PlaybackProgress, User
from app.accounts.security import (
    Principal,
    current_principal,
    require_permission,
    throttle,
    trusted_origin,
)
from app.administration.routes import audit, ensure_open
from app.catalog import repository
from app.catalog.models import Language, Movie, VerificationStatus
from app.catalog.publication import publish_verified_movie
from app.catalog.series_routes import _genres
from app.core.config import get_settings
from app.creators.models import CreatorPoster, CreatorProfile, CreatorSubmission
from app.creators.poster import MAX_POSTER_BYTES, normalize_png
from app.creators.schemas import CreatorInput, FilmInput, FilmMetadata, ReviewInput
from app.creators.uploads import receive_mp4
from app.db import get_db
from app.media.jobs import MediaJob
from app.media.local import asset_path, asset_url, file_digest
from app.media.records import record_rights_review
from app.media.routes import stream_asset
from app.media.worker import queue_check, rights_match

router = APIRouter(prefix="/creators", tags=["creator studio"])
admin = APIRouter(prefix="/admin/creators", tags=["creator moderation"])
creator_access = require_permission("creator:submit")
catalog_access = require_permission("catalog:manage")
mutation = [Depends(trusted_origin)]


def profile_view(profile: CreatorProfile) -> dict:
    return {"user_id": profile.user_id, "name": profile.name, "bio": profile.bio,
            "website": profile.website, "status": profile.status, "review_notes": profile.review_notes}


def film_view(db: Session, submission: CreatorSubmission, movie: Movie, *, operator: bool = False) -> dict:
    job_status = db.scalar(select(MediaJob.status).where(MediaJob.movie_id == movie.id))
    return {
        "id": movie.id, "title": movie.title, "description": movie.description, "status": submission.status,
        "source_status": movie.verification_status.value, "processing_status": job_status,
        "has_video": bool(movie.asset_sha256), "has_poster": bool(movie.poster_url),
        "review_notes": submission.review_notes,
        "license_type": movie.license_type, "license_url": movie.license_url, "rights_holder": movie.rights_holder,
        "attribution": movie.attribution, "source_url": movie.source_url,
        "rights_reference": submission.rights_reference, "declaration": submission.declaration,
        **({"asset_sha256": movie.asset_sha256} if operator else {}),
        "language_code": movie.language_code, "genres": [genre.name for genre in movie.normalized_genres],
    }


def submission_row(db: Session, movie_id: str, owner: str | None = None, *, lock: bool = False):
    stmt = select(CreatorSubmission, Movie).join(Movie, Movie.id == CreatorSubmission.movie_id)
    stmt = stmt.where(CreatorSubmission.movie_id == movie_id)
    if owner:
        stmt = stmt.where(CreatorSubmission.creator_id == owner)
    entry = db.execute(stmt.with_for_update() if lock else stmt).one_or_none()
    if not entry:
        raise HTTPException(404, "Submission not found")
    return entry


def approved_profile(db: Session, user_id: str, *, lock: bool = False) -> CreatorProfile:
    profile = db.get(CreatorProfile, user_id, with_for_update=lock)
    if not profile or profile.status != "approved":
        raise HTTPException(403, "An approved creator profile is required")
    return profile


@router.get("/profile")
def get_profile(actor: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    profile = db.get(CreatorProfile, actor.user.id)
    return profile_view(profile) if profile else None


@router.put("/profile", dependencies=mutation)
def apply(data: CreatorInput, actor: Principal = Depends(current_principal), db: Session = Depends(get_db)):
    user_id = actor.user.id
    profile = db.get(CreatorProfile, user_id, with_for_update=True)
    if not profile:
        profile = CreatorProfile(user_id=user_id, status="pending")
        db.add(profile)
    elif profile.status == "rejected":
        profile.status, profile.review_notes = "pending", None
    profile.name, profile.bio = data.name, data.bio
    profile.website = str(data.website) if data.website else None
    audit(db, actor, "creator.profile.save", "creator", user_id, status=profile.status)
    try:
        db.commit()
    except IntegrityError as error:
        raise HTTPException(409, "The creator profile changed. Reload and try again.") from error
    return profile_view(profile)


@admin.get("/applications")
def applications(offset: int = Query(0, ge=0), db: Session = Depends(get_db),
                 _actor: Principal = Depends(catalog_access)):
    return [profile_view(profile) for profile in db.scalars(
        select(CreatorProfile).order_by(CreatorProfile.created_at.desc()).offset(offset).limit(25)
    )]


@admin.post("/applications/{user_id}", dependencies=mutation)
def review_application(user_id: str, data: ReviewInput, db: Session = Depends(get_db),
                       actor: Principal = Depends(catalog_access)):
    profile = db.get(CreatorProfile, user_id, with_for_update=True)
    user = db.get(User, user_id, with_for_update=True)
    if not profile or not user:
        raise HTTPException(404, "Creator application not found")
    if user.id == actor.user.id or profile.status != "pending" or not user.active or data.action == "publish":
        raise HTTPException(409, "Application cannot be reviewed in its current state")
    if data.action == "approve":
        if user.role_key not in {"viewer", "creator"}:
            raise HTTPException(409, "Creator accounts require the viewer or creator role")
        user.role_key = "creator"
    profile.status = "approved" if data.action == "approve" else "rejected"
    profile.review_notes = data.notes
    audit(db, actor, "creator.application.review", "creator", user.id, status=profile.status)
    db.commit()
    return profile_view(profile)


@router.get("/submissions")
def my_films(db: Session = Depends(get_db), actor: Principal = Depends(creator_access)):
    rows = db.execute(select(CreatorSubmission, Movie).join(Movie, Movie.id == CreatorSubmission.movie_id)
                      .where(CreatorSubmission.creator_id == actor.user.id)
                      .order_by(CreatorSubmission.created_at.desc()).limit(50))
    return [film_view(db, submission, movie) for submission, movie in rows]


@router.get("/languages")
def languages(db: Session = Depends(get_db), _actor: Principal = Depends(creator_access)):
    return [{"code": row.code, "name": row.name} for row in db.scalars(select(Language).order_by(Language.name))]


@router.post("/submissions", status_code=201, dependencies=mutation)
def make_submission(data: FilmInput, db: Session = Depends(get_db), actor: Principal = Depends(creator_access)):
    approved_profile(db, actor.user.id, lock=True)
    active_count = db.scalar(select(func.count()).select_from(CreatorSubmission).where(
        CreatorSubmission.creator_id == actor.user.id, CreatorSubmission.status.in_(["draft", "submitted", "approved"]),
    ))
    if (active_count or 0) >= 5:
        raise HTTPException(409, "Finish or withdraw an existing submission before starting another")
    if data.language_code and not db.get(Language, data.language_code):
        raise HTTPException(422, "Unknown catalog language")
    movie = Movie(
        title=data.title, description=data.description, release_year=data.release_year,
        normalized_genres=_genres(db, data.genres), language_code=data.language_code,
        genres=",".join(data.genres), playback_url="",
        source_provider="creator_upload", source_url=str(data.source_url),
        license_type=data.license_type, license_url=str(data.license_url),
        rights_holder=data.rights_holder, attribution=data.attribution,
    )
    db.add(movie)
    db.flush()
    submission = CreatorSubmission(movie_id=movie.id, creator_id=actor.user.id, declaration=data.declaration,
                                   rights_reference=str(data.rights_reference))
    db.add(submission)
    audit(db, actor, "creator.submission.create", "movie", movie.id)
    db.commit()
    return film_view(db, submission, movie)


def check_draft(submission: CreatorSubmission, movie: Movie) -> None:
    if submission.status != "draft" or movie.asset_sha256:
        raise HTTPException(409, "A video can only be uploaded to an empty draft")


@router.patch("/submissions/{movie_id}", dependencies=mutation)
def edit_film(movie_id: str, data: FilmMetadata, db: Session = Depends(get_db),
              actor: Principal = Depends(creator_access)):
    approved_profile(db, actor.user.id)
    submission, movie = submission_row(db, movie_id, actor.user.id, lock=True)
    if submission.status != "draft":
        raise HTTPException(409, "Only drafts can be edited")
    if data.language_code and not db.get(Language, data.language_code):
        raise HTTPException(422, "Unknown catalog language")
    movie.title, movie.description, movie.language_code = data.title, data.description, data.language_code
    movie.normalized_genres = _genres(db, data.genres)
    movie.genres = ",".join(genre.name for genre in movie.normalized_genres)
    audit(db, actor, "creator.submission.edit", "movie", movie_id)
    db.commit()
    return film_view(db, submission, movie)


@router.put("/submissions/{movie_id}/poster", dependencies=mutation)
async def upload_poster(movie_id: str, request: Request, db: Session = Depends(get_db),
                        actor: Principal = Depends(creator_access)):
    owner_id = actor.user.id
    approved_profile(db, owner_id)
    submission, _movie = submission_row(db, movie_id, owner_id)
    if submission.status != "draft":
        raise HTTPException(409, "Only drafts can be edited")
    if request.headers.get("content-type") != "image/png":
        raise HTTPException(415, "Upload a PNG poster")
    throttle(db, request, "creator-poster", owner_id)
    payload = bytearray()
    try:
        with fail_after(30):
            async for incoming in request.stream():
                if len(payload) + len(incoming) > MAX_POSTER_BYTES:
                    raise HTTPException(413, "Poster exceeds 2 MiB")
                payload.extend(incoming)
    except TimeoutError as error:
        raise HTTPException(408, "Poster upload timed out") from error
    except ClientDisconnect as error:
        raise HTTPException(400, "Poster upload was interrupted") from error
    try:
        normalized = await run_in_threadpool(normalize_png, bytes(payload))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    submission, movie = submission_row(db, movie_id, owner_id, lock=True)
    if submission.status != "draft":
        raise HTTPException(409, "Only drafts can be edited")
    digest = hashlib.sha256(normalized).hexdigest()
    poster = db.get(CreatorPoster, movie_id)
    if poster:
        poster.png, poster.sha256 = normalized, digest
    else:
        db.add(CreatorPoster(movie_id=movie_id, png=normalized, sha256=digest))
    movie.poster_url = f"/api/v1/creators/posters/{movie_id}"
    audit(db, actor, "creator.poster.upload", "movie", movie_id, sha256=digest)
    db.commit()
    return film_view(db, submission, movie)


@router.get("/posters/{movie_id}", dependencies=[Depends(ensure_open)])
def get_poster(movie_id: str, db: Session = Depends(get_db)):
    movie = repository.get_verified_movie(db, movie_id)
    if not movie or movie.poster_url != f"/api/v1/creators/posters/{movie_id}":
        raise HTTPException(404, "Poster not found")
    poster = db.get(CreatorPoster, movie_id)
    if not poster or hashlib.sha256(poster.png).hexdigest() != poster.sha256:
        raise HTTPException(404, "Poster not found")
    return Response(poster.png, media_type="image/png")


@router.put("/submissions/{movie_id}/media", dependencies=mutation)
async def upload(movie_id: str, request: Request, db: Session = Depends(get_db),
                 actor: Principal = Depends(creator_access)):
    owner_id = actor.user.id
    approved_profile(db, owner_id)
    check_draft(*submission_row(db, movie_id, owner_id))
    throttle(db, request, "creator-upload", owner_id)
    directory = Path(get_settings().media_storage_dir).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".creator-", dir=directory) as temporary:
        incoming = Path(temporary) / "upload.mp4"
        digest = await receive_mp4(request, incoming)
        target = asset_path(directory, digest)
        # Recheck after the upload in case the creator withdrew this draft meanwhile.
        submission, movie = submission_row(db, movie_id, owner_id, lock=True)
        check_draft(submission, movie)
        try:
            os.link(incoming, target)
        except FileExistsError:
            if target.is_symlink() or await run_in_threadpool(file_digest, target) != digest:
                raise HTTPException(409, "Stored asset failed its integrity check") from None
        movie.asset_sha256 = digest
        movie.playback_url = asset_url(digest)
        movie.source_media_url = movie.source_url
        audit(db, actor, "creator.media.upload", "movie", movie_id, asset_sha256=digest)
        db.commit()
    return film_view(db, submission, movie)


@router.post("/submissions/{movie_id}/submit", dependencies=mutation)
def submit(movie_id: str, db: Session = Depends(get_db), actor: Principal = Depends(creator_access)):
    approved_profile(db, actor.user.id)
    submission, movie = submission_row(db, movie_id, actor.user.id, lock=True)
    if submission.status != "draft" or not movie.asset_sha256:
        raise HTTPException(409, "Upload a video to a draft before submitting it")
    submission.status = "submitted"
    audit(db, actor, "creator.submission.send", "movie", movie_id)
    db.commit()
    return film_view(db, submission, movie)


@router.post("/submissions/{movie_id}/withdraw", dependencies=mutation)
def withdraw(movie_id: str, db: Session = Depends(get_db), actor: Principal = Depends(current_principal)):
    submission, movie = submission_row(db, movie_id, actor.user.id, lock=True)
    submission.status = "withdrawn"
    movie.verification_status, movie.verified_at = VerificationStatus.DISABLED, None
    audit(db, actor, "creator.submission.withdraw", "movie", movie_id)
    db.commit()
    return film_view(db, submission, movie)


@router.get("/submissions/{movie_id}/analytics")
def analytics(movie_id: str, db: Session = Depends(get_db), actor: Principal = Depends(creator_access)):
    submission_row(db, movie_id, actor.user.id)
    records, completed = db.execute(select(func.count(PlaybackProgress.id),
        func.count(PlaybackProgress.id).filter(PlaybackProgress.completed.is_(True)))
        .where(PlaybackProgress.movie_id == movie_id)).one()
    return {"viewing_records": records, "completed_records": completed}


@admin.get("/submissions")
def review_queue(offset: int = Query(0, ge=0), db: Session = Depends(get_db),
                 _actor: Principal = Depends(catalog_access)):
    rows = db.execute(select(CreatorSubmission, Movie).join(Movie, Movie.id == CreatorSubmission.movie_id)
                      .where(CreatorSubmission.status != "draft")
                      .order_by(CreatorSubmission.created_at.desc()).offset(offset).limit(25))
    return [film_view(db, submission, movie, operator=True) for submission, movie in rows]


@admin.api_route("/submissions/{movie_id}/preview", methods=["GET", "HEAD"])
def preview(movie_id: str, db: Session = Depends(get_db), actor: Principal = Depends(catalog_access)):
    submission, movie = submission_row(db, movie_id)
    if (submission.creator_id == actor.user.id or submission.status not in {"approved", "published"}
            or not movie.technical_verified_at or not movie.asset_sha256
            or movie.verification_status == VerificationStatus.DISABLED or not rights_match(db, movie)):
        raise HTTPException(404, "Preview is unavailable until rights and technical review pass")
    return stream_asset(movie.asset_sha256)


@admin.get("/submissions/{movie_id}/poster")
def preview_poster(movie_id: str, db: Session = Depends(get_db), actor: Principal = Depends(catalog_access)):
    submission, _movie = submission_row(db, movie_id)
    if submission.status not in {"submitted", "approved", "published"} or submission.creator_id == actor.user.id:
        raise HTTPException(404, "Poster not found")
    poster = db.get(CreatorPoster, movie_id)
    if not poster or hashlib.sha256(poster.png).hexdigest() != poster.sha256:
        raise HTTPException(404, "Poster not found")
    return Response(poster.png, media_type="image/png")


@admin.post("/submissions/{movie_id}", dependencies=mutation)
def review_film(movie_id: str, data: ReviewInput, db: Session = Depends(get_db),
                actor: Principal = Depends(catalog_access)):
    submission, movie = submission_row(db, movie_id, lock=True)
    if actor.user.id == submission.creator_id or not submission.creator_id:
        raise HTTPException(403, "An independent film reviewer is required")
    try:
        if data.action == "approve" and submission.status == "submitted":
            record_rights_review(db, movie, reviewer=actor.user.email, approved=True,
                                 notes=f"{submission.rights_reference}\n{data.notes}")
            movie.verification_status = VerificationStatus.PENDING_VERIFICATION
            queue_check(db, movie)
            submission.status = "approved"
        elif data.action == "reject" and submission.status in {"submitted", "approved"}:
            record_rights_review(db, movie, reviewer=actor.user.email, approved=False, notes=data.notes)
            movie.verification_status = VerificationStatus.DISABLED
            submission.status = "rejected"
        elif data.action == "publish" and submission.status == "approved":
            if movie.verification_status == VerificationStatus.DISABLED:
                raise HTTPException(409, "This source was disabled")
            publish_verified_movie(db, movie)
            submission.status = "published"
        else:
            raise HTTPException(409, "Submission cannot be reviewed in its current state")
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    submission.review_notes = data.notes
    audit(db, actor, "creator.submission.review", "movie", movie_id, status=submission.status)
    db.commit()
    return film_view(db, submission, movie)
