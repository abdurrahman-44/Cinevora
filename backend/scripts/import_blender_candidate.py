from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from app.catalog.importing import import_candidate
from app.catalog.providers.blender import BlenderProviderError, fetch_blender_candidate
from app.core.config import get_settings
from app.db import SessionLocal
from app.media.verification import MediaVerificationError, verify_direct_media


def main() -> int:
    parser = argparse.ArgumentParser(description="Import or inspect a curated official Blender video")
    parser.add_argument("video_id")
    parser.add_argument("--resolution", type=int, default=480, choices=[240, 360, 480, 720, 1080])
    parser.add_argument("--inspect", action="store_true", help="Verify source without writing to the database")
    parser.add_argument("--allow-temporary-copy", action="store_true", help="Permit a licensed FFprobe copy")
    args = parser.parse_args()
    try:
        candidate = fetch_blender_candidate(args.video_id, args.resolution)
        if args.inspect:
            settings = get_settings()
            result = verify_direct_media(
                candidate.playback_url,
                allowed_hosts={host.strip() for host in settings.media_allowed_hosts.split(",") if host.strip()},
                ffprobe_path=settings.ffprobe_path, allow_temporary_download=args.allow_temporary_copy,
            )
            print(json.dumps({"candidate": asdict(candidate), "verification": asdict(result)}, indent=2))
            return 0 if result.passed else 1
    except (BlenderProviderError, MediaVerificationError) as error:
        parser.error(str(error))
    with SessionLocal() as session:
        movie, created = import_candidate(session, candidate)
    print(f"{'Imported' if created else 'Already present'}: {movie.title} ({movie.id}); pending review")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
