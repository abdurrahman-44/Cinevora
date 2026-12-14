from __future__ import annotations

import argparse

from app.catalog.importing import import_candidate
from app.catalog.providers.wikimedia_commons import CommonsProviderError, fetch_commons_candidate
from app.db import SessionLocal


def main() -> int:
    parser = argparse.ArgumentParser(description="Import a Wikimedia Commons video as a review-only candidate")
    parser.add_argument("file_title", help='Commons file title, for example "File:Big Buck Bunny alt.webm"')
    args = parser.parse_args()

    try:
        candidate = fetch_commons_candidate(args.file_title)
    except CommonsProviderError as error:
        parser.error(str(error))

    with SessionLocal() as session:
        movie, created = import_candidate(session, candidate)

    verb = "Imported" if created else "Already present"
    print(f"{verb}: {movie.title} ({movie.id}) — pending rights review; not publicly playable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
