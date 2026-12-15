from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from app.core.config import get_settings
from app.media.hls_verification import verify_hls_media


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect an allowlisted HLS VOD source without publishing it")
    parser.add_argument("url", help="HTTPS HLS playlist URL")
    parser.add_argument("--allow-temporary-copy", action="store_true", help="Allow licensed local FFprobe samples")
    args = parser.parse_args()
    settings = get_settings()
    result = verify_hls_media(
        args.url,
        allowed_hosts={host.strip() for host in settings.media_allowed_hosts.split(",") if host.strip()},
        ffprobe_path=settings.ffprobe_path,
        allow_temporary_download=args.allow_temporary_copy,
    )
    print(json.dumps(asdict(result), indent=2))
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
