from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.models import Movie
from app.catalog.repository import get_verified_movie
from app.core.config import get_settings
from app.db import get_db
from app.media.local import SHA256, asset_path, asset_url, file_digest

router = APIRouter(prefix="/media", tags=["media"])


@lru_cache(maxsize=256)
def _asset_matches(path: Path, _size: int, _modified_ns: int, digest: str) -> bool:
    return file_digest(path) == digest


@router.api_route("/{digest}", methods=["GET", "HEAD"])
def serve_media(digest: str, request: Request, session: Session = Depends(get_db)):  # noqa: B008
    settings = get_settings()
    if not SHA256.fullmatch(digest):
        raise HTTPException(status_code=404)
    movie = session.scalar(select(Movie).where(Movie.asset_sha256 == digest, Movie.playback_url == asset_url(digest)))
    published = movie is not None and get_verified_movie(session, movie.id) is not None
    review = (settings.app_env == "development" and settings.media_review_enabled
              and request.client is not None and request.client.host in {"127.0.0.1", "::1"})
    if movie is None or not (published or review):
        raise HTTPException(status_code=404)
    path = asset_path(settings.media_storage_dir, digest)
    if not path.is_file() or path.is_symlink():
        raise HTTPException(status_code=404)
    info = path.stat()
    if not _asset_matches(path, info.st_size, info.st_mtime_ns, digest):
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": "private, no-store"})
