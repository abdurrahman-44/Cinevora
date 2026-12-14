# Media provider intake

## Wikimedia Commons metadata adapter

`backend/app/catalog/providers/wikimedia_commons.py` reads a Commons file page through the MediaWiki `imageinfo` and `extmetadata` API. It accepts direct HTTPS video files hosted on `upload.wikimedia.org`, requires a license name, license URL, named rights holder, and attribution, and keeps the Commons file page as the provenance URL. Metadata responses are capped at 2 MB.

Import a file as a review-only catalog candidate from the repository root:

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD ".uv-cache"
uv run --project backend python backend/scripts/import_commons_candidate.py "File:Big Buck Bunny alt.webm"
```

The import is idempotent by Commons file page and always sets `pending_review`. It does not approve redistribution rights, verify the file bytes, run FFprobe, test browser playback, or make a Play button available. A reviewer must verify the source license and attribution requirements; the technical verifier and real browser playback check must then pass before publication.

Only Wikimedia Commons metadata intake is implemented so far. Blender, Internet Archive, authorized YouTube, administrator-supplied sources, uploads, and object-storage adapters remain future work. Do not treat metadata providers as playback providers unless the source delivery mode is independently authorized and verified.
