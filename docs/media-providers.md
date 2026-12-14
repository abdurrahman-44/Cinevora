# Media provider intake

## Wikimedia Commons metadata adapter

`backend/app/catalog/providers/wikimedia_commons.py` reads a Commons file page through the MediaWiki `imageinfo` and `extmetadata` API. It accepts direct HTTPS video files hosted on `upload.wikimedia.org`, requires a license name, license URL, named rights holder, and attribution, and keeps the Commons file page as the provenance URL. Metadata responses are capped at 2 MB.

Import a file as a review-only catalog candidate from the repository root:

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD ".uv-cache"
uv run --project backend python backend/scripts/import_commons_candidate.py "File:Big Buck Bunny alt.webm"
```

The import is idempotent by Commons file page and always sets `pending_review`. It does not approve redistribution rights or make a Play button available. For a source-only technical check, run:

```powershell
uv run --project backend python backend/scripts/verify_commons_source.py "File:Big Buck Bunny alt.webm" --allow-temporary-copy
```

Use `--allow-temporary-copy` only after confirming the source license permits a temporary copy. The verifier checks an allowlisted public HTTPS host, pins requests to a resolved public IP, rejects redirects, downloads a size-bounded temporary copy, runs FFprobe locally with network protocols disabled, then removes the temporary file. Its `passed` field means transport and FFprobe checks passed; it does not store a verification record, approve rights, test seeking in the Cinevora app, or publish a title. A reviewer must record rights approval and an actual browser playback/seek result before publication.

Only Wikimedia Commons metadata intake is implemented so far. Blender, Internet Archive, authorized YouTube, administrator-supplied sources, uploads, and object-storage adapters remain future work. Do not treat metadata providers as playback providers unless the source delivery mode is independently authorized and verified.
