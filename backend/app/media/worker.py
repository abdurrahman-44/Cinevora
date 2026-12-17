"""Durable source checks. A successful check never publishes a title."""

import argparse
import logging
import time
from datetime import UTC, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.accounts.models import utcnow
from app.catalog.models import (
    AuditEvent,
    Movie,
    RightsReview,
    SourceVerification,
    VerificationStatus,
)
from app.core.config import get_settings
from app.db import SessionLocal
from app.media.hls_verification import verify_hls_media
from app.media.jobs import MediaJob
from app.media.local import asset_path, asset_url, file_digest
from app.media.records import record_source_verification
from app.media.verification import (
    MediaVerificationError,
    SourceVerificationResult,
    TransportResult,
    probe_local_media,
    verify_direct_media,
)

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3


def rights_match(db: Session, movie: Movie) -> bool:
    review = db.get(RightsReview, movie.rights_review_id) if movie.rights_review_id else None
    return bool(review and review.approved and review.movie_id == movie.id
                and review.source_provider == movie.source_provider and review.source_url == movie.source_url
                and review.license_type == movie.license_type and review.license_url == movie.license_url
                and review.rights_holder == movie.rights_holder and review.attribution == movie.attribution)


def queue_check(db: Session, movie: Movie, *, allow_temporary_copy: bool = False) -> MediaJob:
    if not rights_match(db, movie) or movie.verification_status == VerificationStatus.DISABLED:
        raise ValueError("A matching rights approval and enabled source are required")
    if not movie.asset_sha256 and not allow_temporary_copy:
        raise ValueError("Remote verification requires authorization for a temporary copy")
    job = db.scalar(select(MediaJob).where(MediaJob.movie_id == movie.id).with_for_update())
    if job and job.status in {"queued", "running"}:
        raise ValueError("A source check is already pending")
    if not job:
        job = MediaJob(movie_id=movie.id)
        db.add(job)
    job.status, job.attempts, job.available_at = "queued", 0, utcnow()
    job.allow_temporary_copy, job.lease_until, job.finished_at, job.error = allow_temporary_copy, None, None, None
    db.flush()
    return job


def check_source(movie: Movie, allow_temporary_copy: bool) -> SourceVerificationResult:
    settings = get_settings()
    if movie.asset_sha256:
        path = asset_path(settings.media_storage_dir, movie.asset_sha256)
        if (movie.playback_url != asset_url(movie.asset_sha256) or not movie.source_media_url
                or not path.is_file() or path.is_symlink() or file_digest(path) != movie.asset_sha256):
            raise MediaVerificationError("Local asset is missing or its checksum changed")
        probe = probe_local_media(path, settings.ffprobe_path)
        return SourceVerificationResult(True, "local", TransportResult(200, "video/mp4", True,
            path.stat().st_size, path.stat().st_size), probe, None, source_kind="local",
            source_media_url=movie.source_media_url, asset_sha256=movie.asset_sha256)
    hosts = {host.strip() for host in settings.media_allowed_hosts.split(",") if host.strip()}
    verify = verify_hls_media if ".m3u8" in movie.playback_url.lower() else verify_direct_media
    return verify(movie.playback_url, allowed_hosts=hosts, ffprobe_path=settings.ffprobe_path,
                  allow_temporary_download=allow_temporary_copy)


def schedule_due(db: Session) -> None:
    interval = max(3600, get_settings().media_check_interval_seconds)
    cutoff = utcnow() - timedelta(seconds=interval)
    movies = db.scalars(select(Movie).where(Movie.verification_status == VerificationStatus.VERIFIED))
    for movie in movies:
        job = db.scalar(select(MediaJob).where(MediaJob.movie_id == movie.id))
        if job and job.status in {"queued", "running"}:
            continue
        last = job.finished_at if job else db.scalar(select(SourceVerification.checked_at)
            .where(SourceVerification.movie_id == movie.id).order_by(SourceVerification.checked_at.desc()).limit(1))
        if last and (last.replace(tzinfo=UTC) if last.tzinfo is None else last) >= cutoff:
            continue
        if not movie.asset_sha256 and not (job and job.allow_temporary_copy):
            continue
        if rights_match(db, movie):
            queue_check(db, movie, allow_temporary_copy=bool(job and job.allow_temporary_copy))
    db.commit()


def run_once() -> bool:
    now = utcnow()
    with SessionLocal() as db:
        expired = (MediaJob.status == "running", MediaJob.lease_until < now)
        db.execute(update(MediaJob).where(*expired, MediaJob.attempts >= MAX_ATTEMPTS)
                   .values(status="failed", lease_until=None, finished_at=now,
                           error="Source check expired"))
        db.execute(update(MediaJob).where(*expired, MediaJob.attempts < MAX_ATTEMPTS)
                   .values(status="queued", lease_until=None, available_at=now))
        job_id = db.scalar(select(MediaJob.id).where(MediaJob.status == "queued", MediaJob.available_at <= now)
                           .order_by(MediaJob.available_at).limit(1))
        if not job_id:
            db.commit()
            return False
        claimed = db.execute(update(MediaJob).where(MediaJob.id == job_id, MediaJob.status == "queued")
                             .values(status="running", attempts=MediaJob.attempts + 1,
                                     lease_until=now + timedelta(minutes=15))).rowcount
        db.commit()
        if not claimed:
            return False
    with SessionLocal() as db:
        job = db.get(MediaJob, job_id)
        movie = db.get(Movie, job.movie_id) if job else None
        if not job or not movie:
            return True
        attempt, lease, copy_allowed = job.attempts, job.lease_until, job.allow_temporary_copy
        eligible = rights_match(db, movie) and movie.verification_status != VerificationStatus.DISABLED
        db.expunge(movie)
    # Avoid holding a database transaction during network checks and FFprobe.
    result = None
    if eligible:
        try:
            result = check_source(movie, copy_allowed)
        except (OSError, ValueError):
            result = SourceVerificationResult(False, "unknown", TransportResult(
                None, None, False, 0, None, "Source check failed"), None, "Source check failed")
    with SessionLocal() as db:
        current = db.get(Movie, movie.id, with_for_update=True)
        job = db.get(MediaJob, job_id, with_for_update=True)
        if not job or not current or job.status != "running" or job.attempts != attempt or job.lease_until != lease:
            return True
        source_fields = ("playback_url", "source_provider", "source_media_url", "asset_sha256", "rights_review_id")
        if (result is None or current.verification_status == VerificationStatus.DISABLED
                or not rights_match(db, current)
                or any(getattr(current, field) != getattr(movie, field) for field in source_fields)):
            job.status, job.finished_at, job.lease_until = "failed", utcnow(), None
            job.error = "Rights or source changed during verification"
            db.commit()
            return True
        record = record_source_verification(db, current, result, verified_url=movie.playback_url)
        job.lease_until = None
        if record.passed:
            job.status, job.error, job.finished_at = "succeeded", None, utcnow()
        else:
            job.error = "Source verification failed"
            if job.attempts < MAX_ATTEMPTS:
                job.status = "queued"
                job.available_at = utcnow() + timedelta(seconds=60 * 2 ** (job.attempts - 1))
            else:
                job.status, job.finished_at = "failed", utcnow()
        db.add(AuditEvent(actor_id=None, action="media.check", resource_type="movie",
                          resource_id=movie.id, details={"passed": record.passed, "job_id": job.id}))
        db.commit()
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Run source health checks")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            with SessionLocal() as db:
                schedule_due(db)
            while run_once():
                if args.once:
                    break
        except Exception:
            logger.exception("Media worker iteration failed")
            if args.once:
                raise
        if args.once:
            return
        time.sleep(max(5, get_settings().media_worker_poll_seconds))


if __name__ == "__main__":
    main()
