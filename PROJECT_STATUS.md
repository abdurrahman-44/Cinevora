# Cinevora project status

Updated: 2026-12-16

## Phase 1 — Environment and repository

- [x] Inspected workspace; repository was empty, branch `main`, remote `origin` configured to `https://github.com/abdurrahman-44/Cinevora.git`.
- [x] Confirmed Git 2.53.0, Node v26.13.1, npm 11.20.0.
- [x] Added secret/media/dependency exclusions and project instructions.
- [x] Confirmed no GitHub CLI, Docker CLI, PostgreSQL CLI, or Redis CLI is available. Python 3.14.5 was later found via `uv`'s managed interpreter.
- [x] Verified remote was empty and pushed the initial foundation and validation commits to `main` (`c07f8d8`, `4125e8f`).

## Phase 2 — Brand and foundation slice

- [x] Added responsive frontend catalog, FastAPI health/catalog routes, SQLAlchemy movie record, Dockerfiles/Compose files, CI workflow, and catalog API tests.
- [x] Frontend TypeScript typecheck passed on 2026-12-14.
- [x] `npm install --package-lock-only --ignore-scripts` reconciled the lockfile; npm reported 0 vulnerabilities (28 packages audited).
- [x] Frontend production build passed on 2026-12-14 after repairing incomplete local SWC and PostCSS installs.
- [x] npm audit reported 0 vulnerabilities after lockfile reconciliation.
- [x] Backend API tests: **3 passed** on Python 3.14.5 with `uv run --project backend --extra dev pytest -q`.
- [x] Ruff: **All checks passed** for `backend/app` and `backend/tests`.
- [x] Local API started on port 8000 with SQLite; `/health` returned `ok` and `/api/v1/movies` returned an empty verified catalog.
- [x] Local Next.js production server returned HTTP 200 on port 3000.
- [x] `npm audit --json`: **0 vulnerabilities** across 60 dependencies.
- [ ] Docker build not run.
- [ ] Complete linting, migrations, independent media verification, source imports, playback testing with licensed media, authentication, remaining platform features, and deployment validation.

## Phase 3 — Database migrations (foundation slice)

- [x] Add an Alembic migration for the catalog schema and a migration regression test.
- [x] Make application schema creation explicit through Alembic; API startup no longer creates tables implicitly.
- [x] Production API container runs migrations before Uvicorn; production Compose waits for PostgreSQL health.
- [x] Backend tests: **4 passed** (Python 3.14.5; the ASGI test command required local loopback access outside the restricted sandbox).
- [x] Ruff: **All checks passed** for backend app, tests, and Alembic files.
- [ ] PostgreSQL and Docker migration/runtime verification remain blocked by missing local Docker/PostgreSQL tooling.

## Phase 4 — Content provider intake (first provider)

- [x] Implement Wikimedia Commons metadata retrieval using MediaWiki `imageinfo` and `extmetadata`.
- [x] Require a direct HTTPS `upload.wikimedia.org` video, license name/URL, rights holder, and attribution; cap metadata response size.
- [x] Add idempotent import code and a PowerShell-compatible command that always creates `pending_review` records.
- [x] Provider tests: **3 passed** for normalized metadata, missing rights/non-video rejection, idempotent persistence, and hidden review status; complete backend suite: **7 passed**.
- [x] Ruff: **All checks passed** for app, provider, tests, scripts, and Alembic files.
- [x] Live metadata request returned Big Buck Bunny alt.webm metadata: CC BY 3.0, Blender Foundation, 2008, and a Commons-hosted WebM source URL.
- [x] `backend/scripts/import_commons_candidate.py --help` ran from the documented repository-root command path.
- [x] Source-only verification: Commons metadata and a one-byte `206` Range response passed; an isolated browser decoded frames, advanced playback time, and paused/resumed.
- [ ] A seek to 4:58 moved the playhead but remained buffering after 8 seconds; this is not a passing seek check. Cinevora app playback/progress verification remains outstanding.
- [ ] The candidate has not been inserted in the application database; no rights approval is recorded. It is not published. See `docs/media-verification-report.md`.
- [ ] Blender, Internet Archive, YouTube embed, local upload, and S3 adapters remain unimplemented.

## Phase 5 — Source technical verification

- [x] Add an HTTPS source validator with exact host allowlisting, public DNS checks, pinned-IP TLS, redirects rejected, and a one-byte range request.
- [x] Add a size-bounded temporary download for explicitly permitted probes, then run FFprobe on the local file with network protocols disabled; delete the temporary copy after inspection.
- [x] Add an FFprobe runner with timeout, stream/duration/resolution parsing, and browser codec checks; add a Commons source CLI.
- [x] Install Gyan FFmpeg 9.1 through Winget; `ffprobe -version` returned `9.1-full_build`.
- [x] Live verifier result: transport passed (206, video/webm, range supported, 93,192,761 bytes); FFprobe passed (VP9/Opus, 1280×720, 596.501 seconds).
- [x] Verifier unit tests: **9 passed**; full backend suite: **16 passed**; Ruff: **All checks passed**.
- [x] At the end of this phase, verification was CLI-only; Phase 6 added persistence services, but no candidate evidence or rights approval has been recorded in the database.
- [ ] The failed distant seek and missing Cinevora app playback test still block publishing this title.

## Phase 6 — Persisted verification evidence and publication gate

- [x] Add Alembic revision `20261215_02` with durable rights review snapshots, source transport/FFprobe runs, and browser playback/seek runs.
- [x] Add evidence recording services that require exact playback URL matches, retain failed checks, and clear the corresponding publication evidence on failure.
- [x] Require separate rights, technical, browser playback, and final publication timestamps plus complete source/license/attribution metadata for a database row marked `verified`.
- [x] Catalog list and detail queries require matching passing evidence records for each evidence pointer; failed latest checks cannot be served as playable titles.
- [x] Migration demotes legacy `verified` rows to `pending_review` because the earlier schema did not retain evidence records.
- [x] Backend tests: **24 passed**; Ruff: **All checks passed**; Alembic upgrade and schema check: **No new upgrade operations detected**.
- [ ] Evidence-recording services are not yet exposed through an authenticated operator workflow; no rights approval or browser app playback record has been made for the Commons candidate.
- [ ] PostgreSQL migration behavior remains unverified; local SQLite migration and tests pass.

## Phase 7 — Streaming engine and early playback test

- [x] Wire a shared HTML5 player to the verified-only movie detail route; validate duration and dimensions before reporting readiness.
- [x] Add accessible play/pause, seek slider, 10-second skip controls, playback speed, and browser-supported picture-in-picture alongside native browser controls.
- [x] Save guest progress in browser local storage on pause, completion, and at 10-second intervals; restore a resume point after reload.
- [x] Generate a 20-second synthetic H.264/AAC fixture (320×180, 509,551 bytes) and serve it from a development-only route with byte-range support. It is not a catalog title; the route returns 404 in production.
- [x] Add Playwright 1.66.0 end-to-end tests; **2 passed** for decoded frames, playback advancement, pause/resume, seeking, skip controls, speed, and resume after reload.
- [x] Frontend TypeScript check and production build pass.
- [x] Phase 8 adds adaptive HLS playback and manifest controls.
- [x] At this stage progress was browser-local. Roadmap Phase 12 adds authenticated persistence and cross-device synchronization.
- [x] Phase 10 verifies an authorized Blender film through Cinevora. The separate Commons candidate remains unpublished because its distant seek failed.

## Phase 8 — Adaptive HLS player

- [x] Add HLS.js 1.7.5 with lazy loading, native HLS fallback, bounded fatal error recovery, and cleanup on source changes.
- [x] Expose manifest quality, audio, and subtitle controls when the browser supports HLS.js and the stream provides those tracks.
- [x] Generate a 647 KB synthetic HLS fixture with two video renditions, two audio tracks, and WebVTT subtitles; serve it only in development.
- [x] Playwright: **3 passed**, including real HLS playback, quality switching, audio segment loading, subtitle cue decoding, and existing MP4 checks.
- [x] Frontend typecheck and production build passed; production returned 404 for the HLS fixture page and endpoint.
- [x] Phase 9 adds bounded verification for a subset of HLS VOD streams. No external HLS source has been verified or published.
- [ ] Native HLS track selection depends on browser controls and has not been tested on Safari.

## Phase 9 — HLS source verification

- [x] Verify finite, unencrypted HLS playlists over allowlisted pinned HTTPS; validate every referenced playlist, initialization resource, and segment before accepting evidence.
- [x] Probe bounded local samples of each video/audio rendition with FFprobe and check WebVTT headers and rendition durations. Reject unsupported tags, redirects, byte ranges, and live streams.
- [x] Add Alembic revision `20261215_03` and persist manifest/segment counts; the publication gate requires passing HLS evidence or a direct source with range support.
- [x] Backend suite: **33 passed**, including actual FFprobe on synthetic fMP4 samples and SQLite migration schema checks. Ruff passed.
- [ ] No external HLS source has been verified. The verifier supports a restricted subset of HLS; other formats require additional implementation.

## Phase 10 — Authorized local delivery and first verified film

- [x] Add a curated Blender provider and import only the reviewed official channel source. Add a checksum addressed MP4 store, range delivery, local review access limited to loopback in development, and Alembic revision `20261215_04`.
- [x] Ingest the official Big Buck Bunny 240p release locally; FFprobe reported H.264/AAC, 426×240, 634.667 seconds. The local file is excluded from Git.
- [x] Review the Blender project license and official video credits. The complete credits scroll and CC BY 3.0 notice were inspected in the stored source. Record rights, source and browser evidence before publication.
- [x] Playwright on Edge passed local review playback, decoded frames, middle and end seeks, pause/resume; the public catalog and watch page passed with review access disabled. The public test passed **1**, with the review test skipped.
- [x] Backend suite: **42 passed**, Ruff and frontend typecheck passed. SQLite migration to `20261215_04` passed.
- [ ] The remote 480p source stalled on seek; it is not published. Direct 240p delivery also stalled near the end in one run, so the verified local copy is used.
- [ ] Docker volume configuration is prepared but Docker and PostgreSQL have not been run.

## Phase 11 — Cinematic catalog presentation

- [x] Replace the homepage with a responsive cinematic feature, original brand mark, keyboard accessible catalog cards, search, retry, and empty states.
- [x] Add an attributed 17 KB Big Buck Bunny still and curated artwork metadata. The still is documented in [artwork provenance](docs/artwork.md); the video remains outside Git.
- [x] Frontend production build and TypeScript checks passed. Playwright: **6 passed**, including mobile navigation, catalog filtering, retry, and the existing playback checks.
- [x] Ruff passed. The default backend run was **41 passed, 1 skipped**; with the installed FFprobe explicitly configured, **42 passed**.

## Phase 12 — Accounts and profiles

- [x] Add Argon2id registration and login, short lived opaque access tokens, rotating refresh tokens with replay revocation, logout, device sessions, password reset, and account deletion.
- [x] Add role and permission tables, server side permission checks, an interactive super administrator bootstrap command, and viewer profiles with ownership checks, preferences, age limits, and temporary PIN unlocks.
- [x] Add account and profile screens, session management, cookie protections, trusted origin checks, credential throttling, and optional SMTP reset delivery configuration.
- [x] SQLite migration checks and backend suite: **47 passed**; Ruff, TypeScript, and the production frontend build passed. npm audit reported zero vulnerabilities. Live Playwright account flow: **1 passed** against an isolated API and database, covering registration, PIN unlock, signout, login, and deletion.
- [x] The additive account migration and Alembic schema check passed on the ignored local catalog database.
- [ ] Email verification is optional and not implemented. SMTP delivery and PostgreSQL behavior have not been verified with external services.

## Phase 13 — Normalized catalog and episodic browsing

- [x] Add normalized languages, genres, cast, directors, content ratings, runtime, series, seasons, episodes, and audit events. Migration `20261216_06` seeds common language codes and converts existing film genres while preserving their legacy values.
- [x] Add public series/season/episode routes that expose only titles with complete per-title rights, source, and playback evidence. Episodes remain excluded from the standalone film list; disabling a series blocks its episodes.
- [x] Add audited `catalog:manage` APIs for metadata, ratings, series, seasons, and episode assignment. Rating changes require an editorial review reference; assigning an episode cannot directly publish an unreviewed media source.
- [x] Enforce selected-profile content ratings in film, series, episode, and watch-detail queries; unrated content is excluded for child profiles. Profile-specific results are non-cacheable.
- [x] Add series discovery and season pages, episode metadata, and previous/next episode links. Search remains a client-side title, description, and genre filter; the metadata operator interface is API-only.
- [x] Backend suite: **48 passed** with FFprobe configured; Ruff passed. SQLite upgrade to `20261216_06` and Alembic schema check passed.
- [x] Complete Playwright suite: **7 passed**, covering catalog search/retry/mobile layout, series-to-episode navigation, MP4 playback, resume, and HLS controls.
- [x] Frontend TypeScript check and optimized production build passed.
- [ ] No additional media has been cleared and independently playback-verified; the existing verified Big Buck Bunny remains the only published title.

## Roadmap Phase 11 — Search and discovery

- [x] Add paginated `/api/v1/search` with title, description, cast/director, genre, language, year, runtime, content-type, and sort filters. Only individually verified films and series with at least one visible verified episode can appear.
- [x] Add age-scoped suggestions and available filter options. Add profile-partitioned recent searches in browser storage and aggregate popular title/genre topics only after repeated real searches; popular terms are not tied to accounts.
- [x] Add a responsive `/discover` page with debounced suggestions, genre/language/year/runtime filters, sort, pagination, recent searches, and real popular topics. The homepage links to the advanced search page.
- [x] Add migration `20261216_07` with catalog filter indexes, search popularity aggregation, and conditional PostgreSQL GIN full-text indexes. SQLite upgrade and Alembic schema check passed.
- [x] Backend suite: **49 passed** with FFprobe configured; Ruff and frontend TypeScript passed. SQLite migration and Alembic schema check passed.
- [x] Full Playwright suite: **8 passed**, including discovery suggestions/filters, responsive catalog, series navigation, MP4 and HLS playback.
- [x] Separate real browser-to-API discovery integration: **1 passed** against the migrated local SQLite catalog and its verified Big Buck Bunny record.
- [x] Optimized production build passed, including the static `/discover` route.
- [ ] PostgreSQL full-text query/index use cannot be exercised until PostgreSQL is available; SQLite behavior is covered.

## Roadmap Phase 12 — Watchlists and viewing progress

- [x] Add profile-scoped film, episode, and series watchlists and playback progress with unique entries, indexed recency, and cascading deletion. Migrations `20261216_08` and `20261216_09` upgrade the local SQLite catalog.
- [x] Require ownership, PIN unlock, trusted origins for mutations, current publication evidence, and profile age limits. Disabled titles disappear from lists and history.
- [x] Add `/my-list` and `/history`, including pagination, continue watching, all activity, removal, and confirmed history clearing. The watch page adds and removes saved titles.
- [x] Sync signed-in playback periodically and on pause, completion, and page hiding; restore the remote position on another device. Guest playback remains local.
- [x] Add explicit mark watched, season and episode completion, and cancellable next-episode autoplay. Series progress counts only currently visible verified episodes.
- [x] Backend suite: **50 passed** with FFprobe configured; after adding visibility and migration assertions, the focused catalog/migration suite: **9 passed**. Ruff and TypeScript passed.
- [x] Full Playwright suite: **9 passed**, including cancellation and navigation for next-episode autoplay. A separate real browser integration: **1 passed**, using two independent sessions and the verified Big Buck Bunny in a disposable SQLite copy, including mark watched.
- [x] SQLite migrations through `20261216_09` and Alembic schema check passed.
- [x] The optimized frontend production build passed.
- [ ] PostgreSQL behavior remains unverified until a PostgreSQL service is available.

## Roadmap Phase 13 — Recommendations and movie finder

- [x] Add profile ratings, explainable recommendations, similarity, real activity based rails, and a finder that translates requests into catalog filters. Collaborative signals require at least five viewers and three co-watchers.
- [x] Add optional local Ollama structured parsing with bounded requests, validation, and a deterministic fallback. No live Ollama service was available for integration testing.
- [x] Add the finder, home rails, surprise selection, and rating controls; preserve license attribution on library cards.
- [x] Backend: **51 passed** with FFprobe configured; Ruff and TypeScript passed. Full Playwright suite: **11 passed**. Separate real two-session playback, rating and library synchronization: **1 passed** after fixing the navigation wait.
- [x] SQLite upgrade through `20261216_10` and Alembic schema check passed.
- [x] Optimized frontend production build passed.

## Roadmap Phase 14 — Administration and source health

- [x] Add the protected `/admin` portal with database counts, paginated users, suspension and restoration, privileged role changes, and an audit log.
- [x] Add platform settings for homepage branding, featured verified titles, and maintenance mode. Restrict catalog and media routes during maintenance while allowing sign-in and administration.
- [x] Add curated Blender imports, catalog metadata edits, rights decisions, source inspection, and disable controls. Import and technical checks leave publication to the independent evidence gate.
- [x] Add durable media checks with scheduling, retry backoff and source removal after failure. Configure the worker in both Compose files. Migrations `20261216_11` and `20261216_12` upgraded the local SQLite database and its schema check passed.
- [x] Backend suite **53 passed** with FFprobe configured. Following the lease and stale-source fix, the focused admin and worker suite **2 passed**. Ruff passed. Browser suite **12 passed**, including the settings UI with intercepted API calls. The production build passed its type and compilation checks.
- [ ] Live Compose operation and a live browser session with an administrator were not exercised in this phase. The operator UI currently reports saved viewing positions and does not collect cumulative watch duration. Series and episode administration remain available through the existing protected API.

## Roadmap Phase 15 — Creator Studio

- [x] Add viewer applications, operator approval, creator profiles, and film drafts with language, genre and license selection.
- [x] Add bounded MP4 uploads and PNG artwork. Validate and strip PNG metadata. Keep draft media and artwork out of the public catalog.
- [x] Add an operator queue for rights review, background FFprobe, protected previews, and an independent browser report bound to the same media. Publishing requires all three evidence records.
- [x] Add creator withdrawal and viewing counts. Account deletion also withdraws the creator's films.
- [x] Local SQLite migrations through `20261217_14` and Alembic schema check passed. Backend suite **54 passed** with FFprobe configured. Creator routes, scripts and tests passed Ruff. TypeScript passed.
- [x] Optimized frontend build passed. A real Playwright test against the built frontend and disposable API passed the application, upload, FFprobe, independent browser playback and seek, publication, public playback, and creator withdrawal flow.
- [ ] Automatic transcoding and creator subtitle uploads remain outstanding. The worker currently validates finished MP4 files.

## Roadmap Phase 16 — Watch parties

- [x] Add private rooms, invite codes, membership, a participant list, and live chat backed by the database. Host commands control playback, seeking, moderation, and room closure.
- [x] Check account, profile PIN and age access, browser origin, maintenance state, and publication evidence at the WebSocket. Each browser streams the licensed film independently.
- [x] Add room creation to the watch page and a join page. Clients correct playback drift and reconnect with current room state.
- [x] SQLite migration `20261217_15` and Alembic schema check passed. Full backend suite **56 passed** with FFprobe and Ruff passed. Focused catalog and party tests **9 passed**. Optimized frontend build passed.
- [x] Real Playwright integration **1 passed** with two independent browser sessions and the verified Big Buck Bunny file. It covered play, pause, seek, chat, reload, mute, and closure.
- [x] Standard browser regression suite **12 passed**.
- [ ] Multiworker PostgreSQL and reverse proxy WebSocket behavior require deployment validation. Current synchronization reads durable database state without a Redis service.

## Roadmap Phase 17 — Subtitles

- [x] Add separately licensed WebVTT tracks, bounded SRT conversion, rights review, and digest verification. A public subtitle needs both track approval and a currently playable film.
- [x] Add creator upload and administrator review. Add native player captions with profile-scoped browser preferences for size, color, background opacity, and delay.
- [x] Import and approve the official English Sintel sidecar with **26 cues**. The real browser integration **1 passed** against the built frontend and local verified film, covering cue activation, seek, and playback.
- [x] Backend suite **62 passed** with FFprobe. Focused subtitle tests **6 passed**, and Ruff passed. Standard browser suite **13 passed**. TypeScript, frontend production build, SQLite migration `20261217_16`, and Alembic schema check passed.
- [ ] Automated translation and native subtitle appearance on Safari remain unverified.

## Roadmap Phase 18 — Installable PWA and mobile navigation

- [x] Add a standalone manifest, launcher artwork, maskable and Apple icons, and viewport safe-area settings.
- [x] Add an install entry point when supported, mobile bottom navigation, and a branded offline fallback. The service worker caches only static shell assets.
- [x] Optimized frontend build passed. One production browser integration passed using a fresh persistent Edge profile with no installability errors. It checked manifest icons, mobile navigation, offline navigation, no media caching, and recovery online.
- [x] Standard browser regression suite **13 passed**.
- [ ] Native iOS and Android installation are unverified. Offline playback is unavailable.

## Verified media

- The local `media/cinevora.sqlite` database has **12 imported entries** from Blender Open Movies. **8 are published**, including **7 newly verified** title sources. Edge played and sought on all seven new MP4s in the Cinevora player. The local copies passed FFprobe, published with independent rights and playback evidence, and remain outside Git.
- Published licenses are **3 CC BY 3.0**, **1 CC BY 2.5**, and **4 CC BY 4.0**. The selected Cosmos Laundromat release displays CC BY 4.0 in its credits. See [the Blender review](docs/blender-catalog.md) for exact rights sources.
- **4 Blender candidates** remain unavailable pending license review. The separate Commons `Big Buck Bunny alt.webm` remains unimported and unpublished after its seek failed. The current catalog has no feature-length films.
- Public integration with review access disabled passed **2 tests**, checking all eight published records and byte ranges, excluding the four pending titles, and playing and seeking in the public watch page.

## Blockers and remaining work

- Docker, PostgreSQL, and Redis are unavailable, so Compose and PostgreSQL deployment remain unverified. The API tests use an in-memory SQLite database.
- Frontend and API previously returned HTTP 200 locally at `http://localhost:3000` and `http://localhost:8000`; local API data remains SQLite rather than PostgreSQL.
- The browser confirmed a decoded synthetic test frame and working local player controls. The screenshot was inspected during the session but is not stored as a repository artifact.
- FFmpeg/FFprobe is installed. Creator transcoding and production deployment validation remain outstanding.
