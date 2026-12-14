# CINEVORA

**Unlimited Entertainment. Zero Subscriptions.**

Cinevora is a free-to-watch streaming platform foundation focused on rights-cleared media, source provenance, and honest playback verification. The repository is at its initial foundation stage. No film is currently published as playable: each source must pass rights review and technical playback checks before it appears in the catalogue.

## Current status

The repository currently contains the Cinevora brand foundation, a responsive catalog page, a basic HTML5 watch route, a FastAPI catalog API, an Alembic-managed SQLAlchemy catalog schema, a review-only Wikimedia Commons metadata importer, local Docker Compose definitions, and API/provider/migration regression tests. The frontend displays only API records marked verified and shows an empty or unavailable state otherwise. No films are published as playable. Authentication, automated source verification, end-to-end playback in the Cinevora app, persistent playback progress, and the remaining platform workflows are not implemented yet.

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

Public accessibility does not establish redistribution rights. Blender Studio identifies open movie projects on its [official films page](https://studio.blender.org/films/); each title's license and permitted delivery method still need checking before publication. TMDB, when configured, supplies metadata only and never video. Sources with unclear rights stay in review. The Commons importer records metadata only and always creates candidates in `pending_review`; see [media provider intake](docs/media-providers.md).

## Setup

### Run locally

With Python 3.12+, `uv`, Node.js 20+, and npm installed, prepare the SQLite schema and start the API and frontend in separate PowerShell windows:

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD ".uv-cache"
uv sync --project backend --extra dev
uv run --project backend alembic -c backend/alembic.ini upgrade head
uv run --project backend uvicorn app.main:app --app-dir backend --reload
```

```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```

The API uses local SQLite when `DATABASE_URL` is unset. Schema creation is managed by Alembic; run the migration command after setting `DATABASE_URL` and before starting the API. Copy `.env.example` to `.env` to configure a PostgreSQL URL and other settings. The catalog endpoint is `http://localhost:8000/api/v1/movies`; the frontend is `http://localhost:3000`.

On Windows, FFmpeg and FFprobe can be installed from the Gyan build distributed through Winget: `winget install --id Gyan.FFmpeg --exact`. After opening a new PowerShell session, use `uv run --project backend python backend/scripts/verify_commons_source.py "File:Big Buck Bunny alt.webm" --allow-temporary-copy` for a source-only transport and FFprobe report. Use that flag only when the source license permits a temporary copy. The verifier removes its temporary copy and does not publish the candidate.

Docker Compose definitions are included, but the Docker path has not yet been run in this environment. Never commit `.env`.

### Checks

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD ".uv-cache"
uv run --project backend --extra dev pytest -q
uv run --project backend --extra dev ruff check backend/app backend/tests backend/scripts backend/alembic
npm --prefix frontend run typecheck
npm --prefix frontend run build
npm --prefix frontend audit
```

## Security

Media URL checks must defend against SSRF, unsafe redirects, DNS rebinding, and oversized responses. Upload processing must enforce size/type limits and use isolated temporary storage. Authentication must use modern password hashing, short-lived access credentials, refresh rotation, and secure HTTP-only cookies.

## Developer

Abdurrahman Zarook · [@abdurrahman-44](https://github.com/abdurrahman-44)
