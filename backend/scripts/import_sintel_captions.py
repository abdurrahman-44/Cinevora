"""Register the official English Sintel sidecar for the reviewed 240p release."""

import argparse
from hashlib import sha256
from pathlib import Path

from sqlalchemy import select

from app.accounts.models import utcnow
from app.catalog.models import AuditEvent, Movie
from app.catalog.repository import get_verified_movie
from app.db import SessionLocal
from app.subtitles.models import SubtitleTrack
from app.subtitles.timed_text import MAX_SUBTITLE_BYTES, parse_timed_text, render_webvtt

FILM_SOURCE = "https://video.blender.org/videos/watch/0eb052d0-fd51-43e6-aa33-ecdbf77a5d40"
FILM_SHA256 = "0a94eb6f2cf96b5d5da2dad6c4b8429ad8f04ef0f5edf152ac35e4b199b6daa7"
SUBTITLE_SOURCE = "https://durian.blender.org/wp-content/content/subtitles/sintel_en.srt"
SUBTITLE_SHA256 = "4ed7e1f1bc5ff69fe33606960e4c048ba6766237bf33b132fef76e1a92cb64b2"
RIGHTS = "https://durian.blender.org/sharing/"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--reviewer", required=True)
    parser.add_argument("--rights-reviewed", required=True, action="store_true")
    args = parser.parse_args()
    reviewer = args.reviewer.strip()
    if not reviewer or len(reviewer) > 120 or args.file.stat().st_size > MAX_SUBTITLE_BYTES:
        parser.error("A named reviewer and bounded subtitle file are required")
    original = args.file.read_bytes()
    if sha256(original).hexdigest() != SUBTITLE_SHA256:
        parser.error("The file does not match the reviewed official subtitle")
    with SessionLocal() as db:
        movie_id = db.scalar(select(Movie.id).where(Movie.source_url == FILM_SOURCE, Movie.asset_sha256 == FILM_SHA256))
        movie = get_verified_movie(db, movie_id) if movie_id else None
        if not movie or not movie.duration_seconds:
            parser.error("The matching Sintel release must be verified first")
        existing = db.scalar(select(SubtitleTrack).where(
            SubtitleTrack.movie_id == movie.id, SubtitleTrack.language_code == "en", SubtitleTrack.label == "English",
        ))
        if existing:
            if existing.source_url == SUBTITLE_SOURCE and existing.status == "approved":
                print("Official English captions are already available")
                return 0
            parser.error("Review the existing English track before importing a replacement")
        cues = parse_timed_text(original.decode("utf-8-sig"), "srt", duration_seconds=movie.duration_seconds)
        webvtt = render_webvtt(cues)
        track = SubtitleTrack(
            movie_id=movie.id, language_code="en", label="English", webvtt=webvtt,
            sha256=sha256(webvtt.encode("utf-8")).hexdigest(), source_url=SUBTITLE_SOURCE,
            license_type="CC BY 3.0", license_url="https://creativecommons.org/licenses/by/3.0/",
            rights_holder="Blender Foundation", attribution="© Blender Foundation | durian.blender.org",
            status="approved", reviewed_at=utcnow(),
            review_notes=f"{reviewer} reviewed {RIGHTS} and the exact linked SRT. Converted to WebVTT.",
        )
        db.add(track)
        db.flush()
        db.add(AuditEvent(actor_id=None, action="subtitle.import", resource_type="movie", resource_id=movie.id,
                          details={"track_id": track.id, "sha256": track.sha256, "reviewer": reviewer, "rights": RIGHTS}))
        db.commit()
        print(f"Approved {len(cues)} official English cues for {movie.title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
