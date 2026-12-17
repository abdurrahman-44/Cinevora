# Changelog

## Unreleased

- Add an installable manifest, launcher icons, mobile bottom navigation, and an offline screen with a service worker that caches only the shell assets.

- Add separately licensed WebVTT tracks and SRT conversion, upload and review in Creator Studio and administration, native caption controls, and the reviewed English Sintel sidecar.

- Add private watch parties with profile and source authorization, durable room state, synchronized playback and seeking, chat, reconnection, and host moderation. Add migration `20261217_15`.

- Import 11 additional official Blender candidates. Seven passed FFprobe, browser playback and seeking, and source-specific license review, bringing the local playable catalog to eight shorts. Add multi-asset browser reviews and exact rendition identifiers where Blender uses a separate file ID.

- Add Creator Studio with reviewed applications, draft editing, rights declarations, bounded MP4 and PNG uploads, source processing, protected previews, independent playback evidence, audited publication and withdrawal, and viewing counts.

- Add the protected administration portal, platform settings and maintenance mode, user management, audited catalog import and rights review, source controls, and durable media checks with a scheduled worker. Add migrations `20261216_11` and `20261216_12`.

- Add profile ratings, explainable recommendations, aggregate co-watching, discovery collections, similar titles, a surprise picker, and a conversational movie finder with an optional Ollama parser. Add migration `20261216_10`.

- Add profile film, episode, and series watchlists, viewing history, cross-device resume, mark watched, season progress, and next-episode autoplay with publication and age checks. Add `/my-list`, `/history`, and migrations `20261216_08` and `20261216_09`.

- Add server-backed search and discovery across verified films and enabled series, including indexed filters, PostgreSQL full-text search, profile-scoped suggestions, pagination, recent searches, and aggregate popular title/genre topics. Add the responsive `/discover` page and migration `20261216_07`. Backend: 49 passed; full Playwright suite: 8 passed; local browser/API integration: 1 passed; TypeScript, Ruff, SQLite migration check, and production build passed.

- Add normalized languages, genres, cast, directors, content ratings, and durations; add auditable administrator metadata edits and series, season, and episode APIs. Films and episodes remain hidden unless each media source has complete rights, technical, and playback evidence. Add profile-aware age filtering, series and episode pages, and episode navigation. Phase 13 backend: 48 passed with FFprobe configured; Playwright: 7 passed; frontend production checks recorded in `PROJECT_STATUS.md`.

- Add Argon2id accounts, rotating HTTP only sessions, password reset email, role permissions, device management, and isolated viewer profiles with optional PINs. Add account screens and an interactive administrator bootstrap command.

- Redesign the homepage with a responsive cinematic feature, accessible catalog search and states, original branding, and an attributed Blender film still.

- Add curated Blender intake and checksum addressed local MP4 delivery with range support and a publication service. Publish one locally stored, rights and playback verified Big Buck Bunny release; add migration `20261215_04`, attribution on the watch page, and operator review commands. Backend: 42 passed; local review and public catalog browser checks passed.

- Add bounded HLS VOD verification with pinned HTTPS, per-resource checks, local FFprobe samples, persisted evidence, and migration `20261215_03`. Backend suite: 33 passed, including real FFprobe on synthetic samples.

- Add lazy HLS.js playback with native fallback, quality/audio/subtitle selection, bounded recovery, and a development-only synthetic HLS fixture. Browser playback suite: 3 passed; production build and test-route isolation checks passed.

- Initialize repository safety rules, environment template, brand positioning, architecture outline, and project status tracking.
- Document the missing local Python/Docker/GitHub CLI prerequisites.
- Add the initial catalog UI and verified-only catalog API/data model, Docker Compose configuration, CI workflow, and API regression tests.
- Add verified-only film detail lookup, a native HTML5 watch route with playback failure handling, and original SVG brand/favicon marks.
- Upgrade the locked PostCSS dependency to 8.5.35; npm reports zero vulnerabilities after the lockfile was reconciled.
- Add a `uv` lockfile, replace deprecated startup hooks with FastAPI lifespan, and use `httpx2` for current Starlette tests.
- Verify the API slice with 3 passing tests and a clean Ruff check.
- Start the local API and frontend successfully; health/catalog requests and frontend HTTP response were verified.
- Add dependency audit steps for npm and Python packages to CI.
- Add an Alembic initial catalog migration and migration regression test; remove implicit schema creation from API startup so development and production use the same migration path.
- Add a PostgreSQL health check and wait condition to production Compose before starting the API.
- Verify backend suite: 4 passed; Ruff: all checks passed. Migration test used isolated SQLite; PostgreSQL and Docker were unavailable.
- Add a Wikimedia Commons metadata adapter and idempotent candidate importer that requires license, holder, attribution, and direct HTTPS video metadata and never approves or publishes imported content.
- Validate the Commons adapter against the live Big Buck Bunny alt.webm metadata API; a one-byte Range request returned 206 with WebM headers. An isolated browser decoded and played frames, advanced time, and paused/resumed, but distant seeking remained stuck buffering; FFprobe and app playback are outstanding. See `docs/media-verification-report.md`.
- Add a pinned, allowlisted HTTPS verifier and FFprobe CLI; install FFmpeg 9.1 and verify a bounded temporary copy of the Commons source as VP9/Opus, 1280×720, 596.501 seconds. The temporary file is removed after probing. The distant browser seek still does not resume, so the title remains unpublished.
- Persist rights review snapshots, source transport/FFprobe checks, and browser playback/seek records. Require separate passing evidence and complete provenance before catalog queries serve a verified title; migration demotes legacy verified rows without evidence. Backend suite: 24 passed; Ruff clean; SQLite Alembic upgrade/check reported no drift.
- Add the shared HTML5 streaming player with accessible seek, 10-second skip, playback speed, optional picture-in-picture, retry, and browser-local resume. Include a 20-second synthetic test clip behind development-only routes, range support, and Playwright 1.66.0 tests; do not add the fixture to the public catalog. Frontend E2E: 2 passed, including decoded frame and reload resume.
