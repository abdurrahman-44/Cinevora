# Local media operations

Cinevora stores authorized MP4s by SHA-256 under `MEDIA_STORAGE_DIR`. Files and databases are excluded from Git. Back up the media directory and database together. The API serves a file only when its matching movie has complete publication evidence and its checksum matches. Byte ranges are supported. Review access is disabled by default; when enabled, it works only in development for loopback clients.

## Provision the first film

The example uses Blender's official Big Buck Bunny release. Review the [project license](https://peach.blender.org/about/), [official video](https://video.blender.org/videos/watch/6402b77c-b61f-4a06-96ca-c8420a2becf4), and full credits before approving. The selected 240p copy is 634.667 seconds. It is stored locally, not in Git. The original source remains recorded with its checksum and attribution.

From the repository root, with FFprobe, `uv`, Node and Edge or Playwright Chromium installed:

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD ".uv-cache"
$env:DATABASE_URL = "sqlite:///./media/cinevora.sqlite"
$env:MEDIA_STORAGE_DIR = Join-Path $PWD "media/verified"
$env:MEDIA_ALLOWED_HOSTS = "video.blender.org"
New-Item -ItemType Directory -Force media | Out-Null
uv sync --project backend --extra dev
uv run --project backend alembic -c backend/alembic.ini upgrade head
uv run --project backend python backend/scripts/ingest_blender_candidate.py 6402b77c-b61f-4a06-96ca-c8420a2becf4 --resolution 240 --allow-persistent-copy
```

If FFprobe is not on `PATH`, set `FFPROBE_PATH` to its executable. The import prints the movie ID and asset digest. It downloads the licensed source with bounded HTTPS ranges, checks its streams, stores it locally, and leaves it pending review. Only use the copy flag when the license permits a persistent copy.

Set the digest printed by ingestion and run the independent browser check:

```powershell
$env:CINEVORA_REVIEW_LOCAL_ASSET = "<asset-sha256>"
Push-Location frontend
npx playwright test --config=playwright.external.config.ts
Pop-Location
```

The test starts a loopback API and frontend, checks decoding, playback, seeking and pause/resume, and writes `playback-evidence.json` under `frontend/test-results/`. Inspect the credits and the source license. Use the report from this run and the printed movie ID in the following command:

```powershell
uv run --project backend python backend/scripts/review_blender_candidate.py <movie-id> <browser-report-path> --reviewer "<reviewer name>" --rights-reviewed --publish
```

The review command accepts a recent report from a trusted operator, checks the asset and curated source metadata, records the review, and publishes only when all evidence matches. The report is not a signed attestation; do not accept it from untrusted users. Omit `--publish` to record the review without publishing.

For an additional public-path check, set `CINEVORA_TEST_PUBLIC_CATALOG=1` and run the same Playwright configuration from `frontend`. It starts the API with review access disabled. Remove the review variables before normal development.

For production, mount persistent media storage at `MEDIA_STORAGE_DIR`, configure the public API origin in the frontend build, and provision the database and media on the deployment host. The Compose files define a media volume; Docker execution has not been verified in this environment.
