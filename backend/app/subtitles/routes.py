from hashlib import sha256
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer

from app.accounts.models import utcnow
from app.accounts.profiles import selected_profile_age
from app.accounts.security import Principal, require_permission, trusted_origin
from app.administration.routes import audit, ensure_open
from app.catalog import repository
from app.catalog.models import Language, Movie
from app.creators.routes import approved_profile, submission_row
from app.db import get_db
from app.subtitles.models import SubtitleTrack
from app.subtitles.timed_text import MAX_SUBTITLE_BYTES, parse_timed_text, render_webvtt

public = APIRouter(prefix="/movies", tags=["subtitles"], dependencies=[Depends(ensure_open)])
admin = APIRouter(prefix="/admin/movies", tags=["subtitle administration"])
studio = APIRouter(prefix="/creators/submissions", tags=["creator subtitles"])
catalog_access = require_permission("catalog:manage")
creator_access = require_permission("creator:submit")
mutation = [Depends(trusted_origin)]


class SubtitleInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    language_code: str = Field(min_length=2, max_length=12)
    label: str = Field(min_length=2, max_length=80)
    format: Literal["srt", "vtt"]
    text: str = Field(min_length=10, max_length=MAX_SUBTITLE_BYTES)
    source_url: HttpUrl
    license_type: str = Field(min_length=2, max_length=120)
    license_url: HttpUrl
    rights_holder: str = Field(min_length=2, max_length=240)
    attribution: str = Field(min_length=2, max_length=2000)
    grants_distribution: Literal[True]

    @field_validator("source_url", "license_url")
    @classmethod
    def https_reference(cls, value: HttpUrl) -> HttpUrl:
        if value.scheme != "https" or value.username or value.password:
            raise ValueError("The rights reference must be a public HTTPS URL without credentials")
        return value


class SubtitleReview(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    approved: bool
    notes: str = Field(min_length=10, max_length=2000)


def track_info(track: SubtitleTrack) -> dict:
    return {
        "id": track.id, "language_code": track.language_code, "label": track.label,
        "source_url": track.source_url, "license_type": track.license_type, "license_url": track.license_url,
        "rights_holder": track.rights_holder, "attribution": track.attribution,
    }


def operator_info(track: SubtitleTrack) -> dict:
    return {**track_info(track), "status": track.status, "review_notes": track.review_notes}


def require_movie(db: Session, movie_id: str) -> Movie:
    movie = db.get(Movie, movie_id)
    if not movie:
        raise HTTPException(404, "Movie not found")
    return movie


def add_track(db: Session, movie: Movie, data: SubtitleInput, actor: Principal) -> SubtitleTrack:
    if not db.get(Language, data.language_code):
        raise HTTPException(422, "Unknown subtitle language")
    count = db.scalar(select(func.count()).select_from(SubtitleTrack).where(SubtitleTrack.movie_id == movie.id))
    if (count or 0) >= 20:
        raise HTTPException(409, "This title already has 20 subtitle records")
    try:
        webvtt = render_webvtt(parse_timed_text(data.text, data.format, duration_seconds=movie.duration_seconds))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    if len(webvtt.encode("utf-8")) > MAX_SUBTITLE_BYTES:
        raise HTTPException(413, "Normalized subtitle exceeds 300 KB")
    track = SubtitleTrack(
        movie_id=movie.id, language_code=data.language_code, label=data.label, webvtt=webvtt,
        sha256=sha256(webvtt.encode("utf-8")).hexdigest(), source_url=str(data.source_url),
        license_type=data.license_type, license_url=str(data.license_url),
        rights_holder=data.rights_holder, attribution=data.attribution, submitted_by=actor.user.id,
    )
    db.add(track)
    try:
        db.flush()
    except IntegrityError as error:
        raise HTTPException(409, "This film already has a track with that language and label") from error
    audit(db, actor, "subtitle.submit", "movie", movie.id, track_id=track.id, sha256=track.sha256)
    db.commit()
    return track


def tracks_for(db: Session, movie_id: str, public_only: bool = False):
    statement = select(SubtitleTrack).where(SubtitleTrack.movie_id == movie_id)
    if public_only:
        statement = statement.where(SubtitleTrack.status == "approved", SubtitleTrack.reviewed_at.is_not(None))
    return db.scalars(statement.options(defer(SubtitleTrack.webvtt))
                      .order_by(SubtitleTrack.language_code, SubtitleTrack.label).limit(20))


def checked_track(db: Session, movie_id: str, track_id: str, *, lock: bool = False) -> SubtitleTrack:
    track = db.get(SubtitleTrack, track_id, with_for_update=lock)
    if not track or track.movie_id != movie_id or sha256(track.webvtt.encode("utf-8")).hexdigest() != track.sha256:
        raise HTTPException(404, "Subtitle track not found")
    return track


def subtitle_response(track: SubtitleTrack) -> Response:
    return Response(track.webvtt, media_type="text/vtt", headers={"Cache-Control": "private, no-store"})


@public.get("/{movie_id}/subtitles")
def list_subtitles(movie_id: str, request: Request, response: Response,
                   profile_id: str | None = Query(None), db: Session = Depends(get_db)):
    age = selected_profile_age(profile_id, request, db)
    if repository.get_verified_movie(db, movie_id, age) is None:
        raise HTTPException(404, "Movie not found")
    response.headers["Cache-Control"] = "private, no-store"
    return [track_info(track) for track in tracks_for(db, movie_id, public_only=True)]


@public.get("/{movie_id}/subtitles/{track_id}.vtt")
def download_subtitle(movie_id: str, track_id: str, request: Request,
                      profile_id: str | None = Query(None), db: Session = Depends(get_db)):
    age = selected_profile_age(profile_id, request, db)
    if repository.get_verified_movie(db, movie_id, age) is None:
        raise HTTPException(404, "Movie not found")
    track = checked_track(db, movie_id, track_id)
    if track.status != "approved" or not track.reviewed_at:
        raise HTTPException(404, "Subtitle track not found")
    return subtitle_response(track)


@admin.get("/{movie_id}/subtitles")
def admin_list(movie_id: str, db: Session = Depends(get_db), _actor: Principal = Depends(catalog_access)):
    require_movie(db, movie_id)
    return [operator_info(track) for track in tracks_for(db, movie_id)]


@admin.get("/{movie_id}/subtitles/languages")
def subtitle_languages(movie_id: str, db: Session = Depends(get_db),
                       _actor: Principal = Depends(catalog_access)):
    require_movie(db, movie_id)
    return [{"code": language.code, "name": language.name}
            for language in db.scalars(select(Language).order_by(Language.name))]


@admin.post("/{movie_id}/subtitles", status_code=201, dependencies=mutation)
def admin_add(movie_id: str, data: SubtitleInput, db: Session = Depends(get_db),
              actor: Principal = Depends(catalog_access)):
    return operator_info(add_track(db, require_movie(db, movie_id), data, actor))


@admin.get("/{movie_id}/subtitles/{track_id}.vtt")
def admin_preview(movie_id: str, track_id: str, db: Session = Depends(get_db),
                  _actor: Principal = Depends(catalog_access)):
    return subtitle_response(checked_track(db, movie_id, track_id))


@admin.post("/{movie_id}/subtitles/{track_id}/review", dependencies=mutation)
def review_track(movie_id: str, track_id: str, data: SubtitleReview, db: Session = Depends(get_db),
                 actor: Principal = Depends(catalog_access)):
    track = checked_track(db, movie_id, track_id, lock=True)
    movie = require_movie(db, movie_id)
    if data.approved:
        if not movie.duration_seconds:
            raise HTTPException(409, "Verify the video's duration before approving subtitles")
        try:
            parse_timed_text(track.webvtt, "vtt", duration_seconds=movie.duration_seconds)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
    track.status = "approved" if data.approved else "rejected"
    track.reviewed_by, track.reviewed_at, track.review_notes = actor.user.id, utcnow(), data.notes
    audit(db, actor, "subtitle.review", "movie", movie_id, track_id=track.id, status=track.status, sha256=track.sha256)
    db.commit()
    return operator_info(track)


@studio.get("/{movie_id}/subtitles")
def studio_list(movie_id: str, db: Session = Depends(get_db), actor: Principal = Depends(creator_access)):
    submission_row(db, movie_id, actor.user.id)
    return [operator_info(track) for track in tracks_for(db, movie_id)]


@studio.post("/{movie_id}/subtitles", status_code=201, dependencies=mutation)
def studio_add(movie_id: str, data: SubtitleInput, db: Session = Depends(get_db),
               actor: Principal = Depends(creator_access)):
    approved_profile(db, actor.user.id)
    submission, movie = submission_row(db, movie_id, actor.user.id, lock=True)
    if submission.status != "draft":
        raise HTTPException(409, "Add subtitles before submitting the draft")
    return operator_info(add_track(db, movie, data, actor))
