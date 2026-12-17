"""Register an independent browser playback report for a reviewed creator upload."""

import argparse
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from review_blender_candidate import BrowserReport
from sqlalchemy import select

from app.accounts.models import User
from app.catalog.models import AuditEvent, Movie, SourceVerification, VerificationStatus
from app.core.config import get_settings
from app.creators.models import CreatorSubmission
from app.db import SessionLocal
from app.media.local import asset_path, asset_url, file_digest
from app.media.records import record_playback_verification
from app.media.worker import rights_match


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie_id")
    parser.add_argument("browser_report", type=Path)
    parser.add_argument("--reviewer", required=True, help="Email of the reviewing operator")
    args = parser.parse_args()
    if args.browser_report.stat().st_size > 8192:
        parser.error("Browser report exceeds the size limit")
    report = BrowserReport.model_validate_json(args.browser_report.read_bytes())
    source_url = urlsplit(report.playback_url)
    now = datetime.now(UTC)
    if (report.checked_at.tzinfo is None or not now - timedelta(days=7) <= report.checked_at <= now
            or not all((report.playback_started, report.time_advanced, report.seek_attempted,
                        report.seek_succeeded, report.paused_resumed))
            or not math.isfinite(report.played_seconds) or report.played_seconds <= 0
            or report.decoded_frames <= 0 or not report.browser.strip()):
        parser.error("Browser report is incomplete or stale")
    with SessionLocal() as db:
        reviewer = db.scalar(select(User).where(User.email == args.reviewer.strip().casefold()))
        movie = db.get(Movie, args.movie_id, with_for_update=True)
        submission = db.get(CreatorSubmission, args.movie_id, with_for_update=True)
        if (not reviewer or not reviewer.active or not submission or reviewer.id == submission.creator_id
                or "catalog:manage" not in {permission.key for permission in reviewer.role.permissions}):
            parser.error("An independent operator with catalog permission is required")
        if (not movie or submission.status != "approved" or not movie.asset_sha256
                or movie.verification_status == VerificationStatus.DISABLED or not rights_match(db, movie)):
            parser.error("The submission has no active matching rights approval")
        expected = asset_url(movie.asset_sha256)
        preview = f"/api/v1/admin/creators/submissions/{movie.id}/preview"
        if (source_url.scheme != "http" or source_url.hostname != "127.0.0.1" or source_url.port != 8000
                or source_url.username or source_url.query or source_url.fragment
                or source_url.path not in {expected, preview} or movie.playback_url != expected):
            parser.error("Browser report does not match the local media URL")
        source = db.get(SourceVerification, movie.source_verification_id)
        if (not source or not source.passed or source.movie_id != movie.id or source.playback_url != expected
                or source.asset_sha256 != movie.asset_sha256 or not source.duration_seconds
                or not math.isclose(report.duration_seconds, source.duration_seconds, abs_tol=1)
                or (report.width, report.height) != (source.width, source.height)):
            parser.error("Browser playback must match passing technical evidence for the same asset")
        path = asset_path(get_settings().media_storage_dir, movie.asset_sha256)
        if not path.is_file() or path.is_symlink() or file_digest(path) != movie.asset_sha256:
            parser.error("Local asset checksum does not match")
        evidence = record_playback_verification(
            db, movie, playback_url=expected, playback_started=report.playback_started,
            time_advanced=report.time_advanced, played_seconds=report.played_seconds,
            seek_attempted=report.seek_attempted, seek_succeeded=report.seek_succeeded, checked_at=report.checked_at,
        )
        db.add(AuditEvent(actor_id=reviewer.id, action="creator.playback.review", resource_type="movie",
                          resource_id=movie.id, details={"evidence_id": evidence.id,
                          "decoded_frames": report.decoded_frames, "browser": report.browser[:80]}))
        db.commit()
    print(f"Recorded independent browser playback for {args.movie_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
