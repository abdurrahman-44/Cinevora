# CINEVORA

**Unlimited Entertainment. Zero Subscriptions.**

Cinevora is a free-to-watch streaming platform focused on rights-cleared media, source provenance, and playback verification. Its local review database contains one verified Blender film; media and databases are excluded from Git and must be provisioned per deployment.

## Current status

The repository contains a responsive verified-only catalog, normalized film metadata, server-backed search and discovery, series and episode browsing, profile-scoped age filters, FastAPI APIs, Alembic evidence tables, Blender and Wikimedia Commons intake, direct and restricted HLS verification, local MP4 delivery, and an HTML5/HLS.js player. Accounts, rotating sessions, viewer profiles, watchlists, cross-device playback progress, ratings, recommendations, and a conversational movie finder are available. Guest progress is browser-local. See [profile library](docs/profile-library.md), [recommendations](docs/recommendations.md), and [PROJECT_STATUS.md](PROJECT_STATUS.md) for details and remaining work.

## Intended architecture

```text
Browser / installable PWA
        │ HTTPS + HTTP API / WebSocket
Next.js frontend ───────── FastAPI API
                              │
                    PostgreSQL + Redis
                              │
                   Background media worker
                              │
          Rights-cleared origin or authorized object storage
```

## Development requirements

- Node.js 20 or newer and npm
- Python 3.12 or newer
- PostgreSQL 16 and Redis 7 (or Docker Compose)
- FFmpeg/FFprobe for local media inspection and processing

The current Windows environment has Node.js/npm and Python 3.14.5 through `uv`. Docker, PostgreSQL, Redis, and GitHub CLI are unavailable locally. Backend tests use SQLite; Docker deployment and PostgreSQL runtime behavior are not yet verified.

## Planned repository layout

`frontend/` Next.js App Router client · `backend/` FastAPI domain services and migrations · `worker/` media processing and scheduled checks · `infrastructure/` deployment configuration · `scripts/` maintenance utilities · `tests/` integration and browser tests · `docs/` architecture, rights, security, and operations.

## Content rights

Public accessibility does not establish redistribution rights. Each title needs license, attribution and playback review. The locally published Big Buck Bunny is from the [official Blender channel](https://video.blender.org/videos/watch/6402b77c-b61f-4a06-96ca-c8420a2becf4), licensed [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/); the [project license](https://peach.blender.org/about/) and full credits were reviewed. See [verification report](docs/media-verification-report.md), [artwork attribution](docs/artwork.md), and [local media operations](docs/local-media.md). The Commons candidate remains unpublished. TMDB metadata is never a video source.

See [administration](docs/administration.md) and [media worker](worker/README.md) for operator controls and source checks.
See [Creator Studio](docs/creator-studio.md) for applications, uploads, processing, moderation and publication.

## Setup

See [account operations](docs/accounts.md) for session security, password reset email configuration, and administrator setup.
See the [catalog guide](docs/catalog.md) for film, series, episode, metadata, and profile-rating behavior.

The isolated account browser integration can be run from PowerShell with `$env:CINEVORA_TEST_ACCOUNTS='1'; npm --prefix frontend run test:accounts` after installing `uv` and the frontend dependencies.

### Run locally

With Python 3.12+, `uv`, Node.js 20+, and npm installed, prepare the SQLite schema and start the API and frontend in separate PowerShell windows:

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD ".uv-cache"
$env:DATABASE_URL = "sqlite:///./media/cinevora.sqlite"
$env:MEDIA_STORAGE_DIR = Join-Path $PWD "media/verified"
New-Item -ItemType Directory -Force media | Out-Null
uv sync --project backend --extra dev
uv run --project backend alembic -c backend/alembic.ini upgrade head
uv run --project backend uvicorn app.main:app --app-dir backend --reload
```

```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```

The commands use the local reviewed catalog if it has been ingested. A fresh checkout has no media or database; follow [local media operations](docs/local-media.md) to provision it. Schema creation is managed by Alembic. Copy `.env.example` to `.env` to configure PostgreSQL and other settings. The catalog endpoint is `http://localhost:8000/api/v1/movies`; the frontend is `http://localhost:3000`.

On Windows, FFmpeg and FFprobe can be installed from the Gyan build distributed through Winget: `winget install --id Gyan.FFmpeg --exact`. After opening a new PowerShell session, use `uv run --project backend python backend/scripts/verify_commons_source.py "File:Big Buck Bunny alt.webm" --allow-temporary-copy` for a source-only transport and FFprobe report. Use that flag only when the source license permits a temporary copy. The verifier removes its temporary copy and does not publish the candidate.

Docker Compose definitions are included, but the Docker path has not yet been run in this environment. Never commit `.env`.

### Checks

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD ".uv-cache"
uv run --project backend --extra dev pytest -q
uv run --project backend --extra dev ruff check backend/app backend/tests backend/scripts backend/alembic
npm --prefix frontend run typecheck
npm --prefix frontend run test:e2e
npm --prefix frontend run build
npm --prefix frontend audit
```

The frontend end-to-end tests use Microsoft Edge on Windows. On Linux, install the test browser with `npm --prefix frontend exec -- playwright install --with-deps chromium` before running them. The test fixture is synthetic and is only served by the Next.js development server.

## Security

Media URL checks must defend against SSRF, unsafe redirects, DNS rebinding, and oversized responses. Upload processing must enforce size/type limits and use isolated temporary storage. Authentication must use modern password hashing, short-lived access credentials, refresh rotation, and secure HTTP-only cookies.

## Developer

Abdurrahman Zarook · [@abdurrahman-44](https://github.com/abdurrahman-44)
