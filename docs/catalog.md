# Catalog, series, and viewer ratings

Cinevora serves only titles whose individual source records pass the publication gate. Each film or episode needs an approved rights review, current source verification, and browser playback verification. A series record groups episodes; enabling a series does not approve its media. Public series and season lists contain only episodes that independently pass the same gate.

## Public API

- `GET /api/v1/movies` lists verified films. Episode assets do not appear as standalone films.
- `GET /api/v1/movies/{movie_id}` serves a verified film or an episode attached to an enabled series.
- `GET /api/v1/series` and `GET /api/v1/series/{series_id}` list enabled series with at least one visible episode and seasons with at least one visible episode.
- `GET /api/v1/series/{series_id}/seasons/{season_id}/episodes` lists only playable episodes in that enabled series and season.
- `GET /api/v1/episodes/by-movie/{movie_id}` returns series context and previous/next playable episode IDs for a verified episode.
- `GET /api/v1/search` searches verified films and enabled series with bounded pagination, content type, title/cast/director/genre text, language, year, runtime, and sort filters.
- `GET /api/v1/search/suggestions`, `/options`, and `/popular` provide age-scoped suggestions, available filters, and popular search topics.

The series and episode list endpoints accept `offset` and bounded `limit` query parameters. A profile-aware request may include `profile_id`. The API checks that the authenticated account owns the profile and, when a PIN is configured, that the profile is unlocked for the current session. Such responses are marked private and non-cacheable.

When a profile is selected, an `all` age limit returns only titles explicitly rated `all`; `teen` returns ratings `all` and `teen`; `adult` permits all ratings, including unrated titles. Unrated titles are excluded from child profiles. Guest catalog requests have no profile-specific filter.

PostgreSQL uses GIN full-text indexes over movie and series title/description, with indexed metadata filters and joins. SQLite uses portable case-insensitive matching for development and tests. Recent queries are stored only in the current browser and partitioned by account/profile. Popular search counts are aggregate and unlinked to accounts; Cinevora records a topic only when the query exactly matches a visible public title or genre, and displays it after at least two searches.

## Metadata and administration

Languages, genres, people, credits, series, seasons, episodes, and audit events use normalized tables. The `20261216_06` migration seeds common language codes and converts existing comma-separated movie genres into normalized genre links while preserving the original column for compatibility.

Metadata and series administration requires the `catalog:manage` permission and the trusted-origin check used by other session mutations. Relevant endpoints include `PATCH /api/v1/admin/movies/{movie_id}/metadata`, `POST/PATCH/DELETE /api/v1/admin/series`, `POST /api/v1/admin/series/{series_id}/seasons`, and `POST /api/v1/admin/seasons/{season_id}/episodes`. Every edit creates an audit event. A content rating change must include a written editorial review reference. Episode attachment is limited to an unpublished media record; rights, source, and playback review remain separate per title.

The current frontend exposes discovery search, series pages, season episode lists, and previous/next episode navigation. Metadata management is currently API-only; an operator dashboard and watch-history synchronization remain future work.
