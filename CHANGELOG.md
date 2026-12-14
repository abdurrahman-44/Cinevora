# Changelog

## Unreleased

- Initialize repository safety rules, environment template, brand positioning, architecture outline, and project status tracking.
- Document the missing local Python/Docker/GitHub CLI prerequisites.
- Add the initial catalog UI and verified-only catalog API/data model, Docker Compose configuration, CI workflow, and API regression tests.
- Add verified-only film detail lookup, a native HTML5 watch route with playback failure handling, and original SVG brand/favicon marks.
- Upgrade the locked PostCSS dependency to 8.5.35; npm reports zero vulnerabilities after the lockfile was reconciled.
- Add a `uv` lockfile, replace deprecated startup hooks with FastAPI lifespan, and use `httpx2` for current Starlette tests.
- Verify the API slice with 3 passing tests and a clean Ruff check.
- Start the local API and frontend successfully; health/catalog requests and frontend HTTP response were verified.
- Add dependency audit steps for npm and Python packages to CI.
