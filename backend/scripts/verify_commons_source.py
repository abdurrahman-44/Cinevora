from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from app.catalog.providers.wikimedia_commons import CommonsProviderError, fetch_commons_candidate
from app.core.config import get_settings
from app.media.verification import MediaVerificationError, verify_direct_media


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect a Commons video source without importing or publishing it")
    parser.add_argument("file_title", help='Commons video file title, e.g. "File:Big Buck Bunny alt.webm"')
    parser.add_argument(
        "--allow-temporary-copy",
        action="store_true",
        help="allow a bounded temporary download for FFprobe when the license permits it",
    )
    args = parser.parse_args()
    try:
        candidate = fetch_commons_candidate(args.file_title)
        settings = get_settings()
        result = verify_direct_media(
            candidate.playback_url,
            allowed_hosts={host.strip() for host in settings.media_allowed_hosts.split(",") if host.strip()},
            ffprobe_path=settings.ffprobe_path,
            allow_temporary_download=args.allow_temporary_copy,
        )
    except (CommonsProviderError, MediaVerificationError) as error:
        parser.error(str(error))

    report = {
        "title": candidate.title,
        "source_url": candidate.source_url,
        "license_type": candidate.license_type,
        "license_url": candidate.license_url,
        "rights_holder": candidate.rights_holder,
        "attribution": candidate.attribution,
        "verification": asdict(result),
    }
    print(json.dumps(report, indent=2))
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
