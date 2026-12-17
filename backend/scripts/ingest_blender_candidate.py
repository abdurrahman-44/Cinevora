from __future__ import annotations

import argparse

from app.catalog.importing import import_candidate
from app.catalog.models import VerificationStatus
from app.catalog.providers.blender import PROJECTS, BlenderProviderError, fetch_blender_candidate
from app.core.config import get_settings
from app.db import SessionLocal
from app.media.local import asset_url, ingest_authorized_mp4
from app.media.records import record_source_verification
from app.media.verification import MediaVerificationError


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest a licensed Blender MP4 for local review")
    parser.add_argument("video_id")
    parser.add_argument("--resolution", type=int, choices=[240, 360, 480, 720, 1080])
    parser.add_argument("--allow-persistent-copy", action="store_true", required=True,
                        help="Confirm the license permits storing this source locally")
    args = parser.parse_args()
    settings = get_settings()
    try:
        candidate = fetch_blender_candidate(args.video_id, args.resolution)
        if not PROJECTS[args.video_id].license_confirmed:
            raise BlenderProviderError("Resolve the release's specific license before making a persistent copy")
        result = ingest_authorized_mp4(
            candidate.playback_url,
            allowed_hosts={host.strip() for host in settings.media_allowed_hosts.split(",") if host.strip()},
            storage_dir=settings.media_storage_dir, allow_persistent_copy=args.allow_persistent_copy,
            ffprobe_path=settings.ffprobe_path,
        )
    except (BlenderProviderError, MediaVerificationError) as error:
        parser.error(str(error))
    assert result.asset_sha256
    with SessionLocal() as session:
        movie, _ = import_candidate(session, candidate)
        if movie.verification_status == VerificationStatus.VERIFIED or (
            movie.asset_sha256 and movie.asset_sha256 != result.asset_sha256
        ):
            parser.error("Existing movie has a different or published asset; review it separately")
        movie.source_media_url = candidate.playback_url
        movie.asset_sha256 = result.asset_sha256
        movie.playback_url = asset_url(result.asset_sha256)
        record_source_verification(session, movie, result, verified_url=movie.playback_url)
        session.commit()
        print(f"Pending review: {movie.title} ({movie.id}); asset {result.asset_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
