"""Record an operator's rights review and an independent local browser report."""

from __future__ import annotations

import argparse
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict

from app.catalog.models import Movie, SourceVerification
from app.catalog.providers.blender import PROJECTS, expected_file
from app.catalog.publication import publish_verified_movie
from app.core.config import get_settings
from app.db import SessionLocal
from app.media.local import asset_path, asset_url, file_digest
from app.media.records import record_playback_verification, record_rights_review


class BrowserReport(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    playback_url: str
    checked_at: datetime
    playback_started: bool
    time_advanced: bool
    played_seconds: float
    seek_attempted: bool
    seek_succeeded: bool
    paused_resumed: bool
    decoded_frames: int
    duration_seconds: float
    width: int
    height: int
    browser: str


def main() -> int:
    parser = argparse.ArgumentParser(description="Review and optionally publish a locally ingested Blender film")
    parser.add_argument("movie_id")
    parser.add_argument("browser_report", type=Path, help="Trusted Playwright review report")
    parser.add_argument("--reviewer", required=True, help="Name of the rights reviewer")
    parser.add_argument("--rights-reviewed", action="store_true", required=True,
                        help="Confirm the release license, official source and preserved credits were reviewed")
    parser.add_argument("--publish", action="store_true", help="Publish after all evidence matches")
    args = parser.parse_args()
    report = BrowserReport.model_validate_json(args.browser_report.read_text(encoding="utf-8"))
    now = datetime.now(UTC)
    if (report.checked_at.tzinfo is None or not now - timedelta(days=7) <= report.checked_at <= now + timedelta(minutes=5)
            or not all((report.playback_started, report.time_advanced, report.seek_attempted,
                        report.seek_succeeded, report.paused_resumed))
            or report.played_seconds <= 0 or report.decoded_frames <= 0 or report.duration_seconds <= 0
            or report.width <= 0 or report.height <= 0):
        parser.error("Browser report is incomplete or stale")
    with SessionLocal() as session:
        movie = session.get(Movie, args.movie_id)
        if movie is None or not movie.asset_sha256 or not movie.source_media_url:
            parser.error("Movie is not an ingested local asset")
        expected = asset_url(movie.asset_sha256)
        parsed = urlsplit(report.playback_url)
        if (movie.playback_url != expected or parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}
                or parsed.port != 8000 or parsed.path != expected or parsed.query or parsed.fragment):
            parser.error("Browser report does not match the local asset URL")
        project_id = next((key for key in PROJECTS if any(
            movie.source_media_url == expected_file(key, size)
            for size in (240, 360, 480, 720, 1080)
        )), None)
        project = PROJECTS.get(project_id or "")
        if (not project or not project.license_confirmed
                or movie.source_provider != "blender_open_movies" or movie.title != project.title
                or movie.source_url != f"https://video.blender.org/videos/watch/{project_id}"
                or movie.license_type != project.license_type or movie.license_url != project.license_url
                or movie.rights_holder != project.rights_holder
                or movie.attribution != project.attribution):
            parser.error("Movie metadata no longer matches the reviewed Blender project")
        path = asset_path(get_settings().media_storage_dir, movie.asset_sha256)
        if not path.is_file() or path.is_symlink() or file_digest(path) != movie.asset_sha256:
            parser.error("Local asset checksum does not match")
        source = session.get(SourceVerification, movie.source_verification_id) if movie.source_verification_id else None
        # Chromium rounds the display width for a non-square pixel aspect ratio.
        if (not source or not source.passed or source.movie_id != movie.id or source.asset_sha256 != movie.asset_sha256
                or not source.duration_seconds or not math.isclose(source.duration_seconds, report.duration_seconds, abs_tol=1)
                or not source.width or abs(source.width - report.width) > 1 or source.height != report.height):
            parser.error("Browser report does not match the passing technical evidence")
        record_rights_review(
            session, movie, approved=True, reviewer=args.reviewer,
            notes=f"Reviewed {project.rights_reference}, the official Blender video page, and sampled preserved "
                  f"closing credits in the unaltered local copy. License: {project.license_url}.",
        )
        record_playback_verification(
            session, movie, playback_url=expected, playback_started=report.playback_started,
            time_advanced=report.time_advanced, played_seconds=report.played_seconds,
            seek_attempted=report.seek_attempted, seek_succeeded=report.seek_succeeded,
            checked_at=report.checked_at,
        )
        if args.publish:
            publish_verified_movie(session, movie)
        session.commit()
        print(f"{'Published' if args.publish else 'Reviewed'}: {movie.title} ({movie.id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
