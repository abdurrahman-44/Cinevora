# Architecture

The first vertical slice separates catalog persistence and public API concerns under `backend/app/catalog`. The API returns only rows whose verification status is `verified`; the UI consumes that API and makes unavailable service state visible. PostgreSQL and Redis are defined for local development in Compose. SQLAlchemy configuration has a SQLite fallback for lightweight local development.

Future domain modules include identity, playback progress, media sources, verification, administration, creator submissions, and watch parties. Each should own its schemas, persistence access, and service rules. Media verification must not be treated as a rights decision: licensing approval and technical playback checks are separate gates.
