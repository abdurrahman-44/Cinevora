from collections.abc import Iterator
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.accounts.models import Permission, PlaybackProgress, Role, User, ViewerProfile
from app.catalog.models import (
    AuditEvent,
    Genre,
    Language,
    Movie,
    MovieCredit,
    Person,
    PlaybackVerification,
    RightsReview,
    SourceVerification,
    VerificationStatus,
)
from app.db import Base, get_db
from app.main import app
from app.media import worker
from app.media.jobs import MediaJob
from app.media.verification import SourceVerificationResult, TransportResult


def test_administration_permissions_audit_and_maintenance() -> None:
    client, factory = client_with_test_db()
    origin = {"Origin": "http://localhost:3000"}
    try:
        with client:
            assert client.get("/api/v1/admin/dashboard").status_code == 401
            for email in ("operator@example.com", "viewer@example.com"):
                response = client.post("/api/v1/auth/register", headers=origin, json={
                    "email": email, "password": "Forest lights travel 731!", "display_name": "Viewer",
                })
                assert response.status_code == 201
            assert client.get("/api/v1/admin/users").status_code == 403
            with factory() as db:
                operator = db.query(User).filter_by(email="operator@example.com").one()
                viewer = db.query(User).filter_by(email="viewer@example.com").one()
                operator.role_key = "administrator"
                viewer_id = viewer.id
                film = make_movie("Admin film", VerificationStatus.VERIFIED)
                add_movie(db, film)
                db.commit()
                film_id = film.id
            response = client.post("/api/v1/auth/login", headers=origin, json={
                "email": "operator@example.com", "password": "Forest lights travel 731!",
            })
            assert response.status_code == 200
            dashboard = client.get("/api/v1/admin/dashboard")
            assert dashboard.status_code == 200
            assert dashboard.json()["published_films"] == 1
            assert client.patch(f"/api/v1/admin/users/{viewer_id}", headers=origin,
                                json={"role": "administrator"}).status_code == 403
            assert client.patch(f"/api/v1/admin/users/{viewer_id}", headers=origin,
                                json={"active": False}).status_code == 200
            settings = {"brand_name": "Cinevora", "maintenance": True, "featured_movie_ids": [film_id]}
            assert client.put("/api/v1/admin/settings", json=settings).status_code == 403
            assert client.put("/api/v1/admin/settings", headers=origin, json=settings).status_code == 200
            assert client.get("/api/v1/movies").status_code == 503
            assert client.get("/api/v1/site").json()["maintenance"] is True
            settings["maintenance"] = False
            assert client.put("/api/v1/admin/settings", headers=origin, json=settings).status_code == 200
            imported = client.post("/api/v1/admin/imports/blender", headers=origin,
                                   json={"video_ids": ["unreviewed-id"]})
            assert imported.status_code == 200 and "error" in imported.json()[0]
            assert client.post(f"/api/v1/admin/movies/{film_id}/rights-review", headers=origin,
                               json={"approved": True, "notes": "Reviewed source license and attribution"}).status_code == 200
            assert client.post(f"/api/v1/admin/movies/{film_id}/check", headers=origin,
                               json={}).status_code == 409
            assert client.post(f"/api/v1/admin/movies/{film_id}/check", headers=origin,
                               json={"allow_temporary_copy": True}).status_code == 200
            assert client.get("/api/v1/admin/jobs").json()[0]["status"] == "queued"
            assert client.post(f"/api/v1/admin/movies/{film_id}/disable", headers=origin,
                               json={"reason": "Source unavailable"}).status_code == 200
            assert client.get("/api/v1/movies").json() == []
            assert client.get("/api/v1/site").json()["featured_movie_ids"] == []
            with factory() as db:
                assert db.query(AuditEvent).filter_by(action="movie.disable").count() == 1
                assert db.query(AuditEvent).filter_by(action="user.update").count() == 1
    finally:
        app.dependency_overrides.clear()
        client.close()


def test_media_worker_retries_and_removes_failed_sources(monkeypatch) -> None:
    client, factory = client_with_test_db()
    try:
        monkeypatch.setattr(worker, "SessionLocal", factory)
        failure = SourceVerificationResult(False, "media.example.invalid",
            TransportResult(None, None, False, 0, None, "Unavailable"), None, "Unavailable")
        monkeypatch.setattr(worker, "check_source", lambda *_args: failure)
        with factory() as db:
            movie = make_movie("Worker film", VerificationStatus.VERIFIED)
            add_movie(db, movie)
            db.commit()
            movie_id = movie.id
            worker.schedule_due(db)
            assert db.query(MediaJob).count() == 0  # Recently verified.
            worker.queue_check(db, movie, allow_temporary_copy=True)
            db.commit()
        for attempt in range(1, 4):
            assert worker.run_once()
            with factory() as db:
                job = db.query(MediaJob).one()
                assert job.attempts == attempt
                assert job.status == ("failed" if attempt == 3 else "queued")
                if attempt < 3:
                    job.available_at = datetime.now(UTC)
                    db.commit()
        with factory() as db:
            assert db.get(Movie, movie_id).verification_status == VerificationStatus.TEMPORARILY_UNAVAILABLE
        with client:
            assert client.get("/api/v1/movies").json() == []
    finally:
        app.dependency_overrides.clear()
        client.close()


def make_movie(title: str, status: VerificationStatus) -> Movie:
    return Movie(
        title=title,
        description="A reviewed film",
        release_year=2024,
        genres="Drama",
        playback_url="https://media.example.invalid/film.mp4",
        source_provider="manual-review",
        source_url="https://media.example.invalid/film.mp4",
        license_type="CC BY 4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        rights_holder="Film author",
        attribution="Film author (2024)",
        verification_status=status,
        verified_at=datetime.now(UTC) if status == VerificationStatus.VERIFIED else None,
    )


def client_with_test_db() -> tuple[TestClient, sessionmaker[Session]]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    grants = {
        "guest": [], "viewer": ["library:use"],
        "creator": ["library:use", "creator:submit"],
        "moderator": ["library:use", "reports:moderate"],
        "administrator": ["library:use", "reports:moderate", "catalog:manage", "users:manage", "platform:manage"],
        "super_administrator": ["library:use", "reports:moderate", "catalog:manage", "users:manage", "platform:manage", "roles:manage"],
    }
    with factory() as db:
        db.add_all([Language(code=code, name=name) for code, name in (
            ("en", "English"), ("ta", "Tamil"), ("si", "Sinhala"), ("hi", "Hindi"),
            ("ml", "Malayalam"), ("te", "Telugu"),
        )])
        permissions = {key: Permission(key=key) for values in grants.values() for key in values}
        db.add_all(permissions.values())
        db.add_all([Role(key=key, permissions=[permissions[p] for p in values]) for key, values in grants.items()])
        db.commit()

    def override_get_db() -> Iterator[Session]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), factory


def test_health_endpoint() -> None:
    client, _ = client_with_test_db()
    try:
        with client:
            response = client.get("/health")
            assert response.status_code == 200
            assert response.json() == {"status": "ok"}
    finally:
        app.dependency_overrides.clear()
        client.close()


def test_catalog_only_returns_verified_titles() -> None:
    client, factory = client_with_test_db()
    try:
        with factory() as session:
            add_movie(session, make_movie("Needs rights review", VerificationStatus.PENDING_REVIEW))
            add_movie(session, make_movie("Cleared film", VerificationStatus.VERIFIED))
            changed_source = make_movie("Source changed after review", VerificationStatus.VERIFIED)
            add_movie(session, changed_source)
            changed_source.playback_url = "https://media.example.invalid/replacement.mp4"
            changed_source.license_type = "Unreviewed license"
            session.commit()

        with client:
            response = client.get("/api/v1/movies")
            assert response.status_code == 200
            assert [movie["title"] for movie in response.json()] == ["Cleared film"]
            assert response.json()[0]["playback_url"] == "https://media.example.invalid/film.mp4"
    finally:
        app.dependency_overrides.clear()
        client.close()


def test_unverified_movie_is_not_available_by_id() -> None:
    client, factory = client_with_test_db()
    try:
        with factory() as session:
            movie = make_movie("Still under review", VerificationStatus.PENDING_REVIEW)
            add_movie(session, movie)
            session.commit()
            movie_id = movie.id

        with client:
            response = client.get(f"/api/v1/movies/{movie_id}")
            assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()
        client.close()


def test_database_rejects_verified_movie_without_evidence() -> None:
    client, factory = client_with_test_db()
    try:
        with factory() as session:
            session.add(make_movie("Evidence missing", VerificationStatus.VERIFIED))
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
            else:
                raise AssertionError(
                    "Database accepted a verified movie without evidence references"
                )
    finally:
        app.dependency_overrides.clear()
        client.close()


def test_series_episode_requires_individual_verified_source_and_admin_permission() -> None:
    client, factory = client_with_test_db()
    try:
        response = client.post(
            "/api/v1/auth/register",
            headers={"Origin": "http://localhost:3000"},
            json={
                "email": "series-editor@example.com",
                "password": "Forest lights travel 731!",
                "display_name": "Editor",
            },
        )
        assert response.status_code == 201
        candidate = make_movie("Official episode candidate", VerificationStatus.PENDING_REVIEW)
        candidate.genres = "Animation"
        with factory() as session:
            session.add(candidate)
            session.commit()
            candidate_id = candidate.id

        origin = {"Origin": "http://localhost:3000"}
        data = {
            "title": "A reviewed open series",
            "description": "Test metadata",
            "release_year": 2024,
            "language_code": "en",
            "genres": ["Animation"],
            "enabled": True,
        }
        assert client.post("/api/v1/admin/series", headers=origin, json=data).status_code == 403
        with factory() as session:
            from app.accounts.models import User

            user = session.query(User).filter_by(email="series-editor@example.com").one()
            user.role_key = "administrator"
            session.commit()

        response = client.post("/api/v1/admin/series", headers=origin, json=data)
        assert response.status_code == 201, response.text
        series_id = response.json()["id"]
        response = client.post(
            f"/api/v1/admin/series/{series_id}/seasons",
            headers=origin,
            json={"number": 1, "title": "Season One"},
        )
        assert response.status_code == 201, response.text
        season_id = response.json()["id"]
        response = client.post(
            f"/api/v1/admin/seasons/{season_id}/episodes",
            headers=origin,
            json={"number": 1, "movie_id": candidate_id, "title": "Episode One"},
        )
        assert response.status_code == 201, response.text
        assert client.get(f"/api/v1/series/{series_id}").status_code == 404
        assert client.get(f"/api/v1/movies/{candidate_id}").status_code == 404

        with factory() as session:
            movie = session.get(Movie, candidate_id)
            assert movie
            movie.verification_status = VerificationStatus.VERIFIED
            add_movie(session, movie)
            session.commit()
        response = client.get(f"/api/v1/series/{series_id}")
        assert response.status_code == 200, response.text
        assert response.json()["seasons"][0]["episode_count"] == 1
        listed = client.get(f"/api/v1/series/{series_id}/seasons/{season_id}/episodes")
        assert listed.status_code == 200 and listed.json()[0]["movie_id"] == candidate_id
        assert client.get(f"/api/v1/movies/{candidate_id}").json()["kind"] == "episode"
        assert candidate_id not in [movie["id"] for movie in client.get("/api/v1/movies").json()]
        series_search = client.get("/api/v1/search", params={
            "q": "A reviewed open series", "content_type": "series",
        })
        assert series_search.status_code == 200
        assert [item["title"] for item in series_search.json()["items"]] == ["A reviewed open series"]

        profile = client.post("/api/v1/profiles", headers=origin, json={
            "display_name": "All ages", "age_limit": "all", "account_password": "Forest lights travel 731!",
        })
        assert profile.status_code == 201, profile.text
        profile_id = profile.json()["id"]
        rating = client.patch(f"/api/v1/admin/movies/{candidate_id}/metadata", headers=origin,
            json={"content_rating": "teen"})
        assert rating.status_code == 422
        rating = client.patch(f"/api/v1/admin/movies/{candidate_id}/metadata", headers=origin,
            json={"content_rating": "teen", "review_reference": "Editorial review against the full episode."})
        assert rating.status_code == 200, rating.text
        assert client.get(f"/api/v1/movies/{candidate_id}?profile_id={profile_id}").status_code == 404
        assert client.get("/api/v1/search", params={
            "q": "A reviewed open series", "content_type": "series", "profile_id": profile_id,
        }).json()["total"] == 0
        assert client.get(f"/api/v1/movies?profile_id={profile_id}").json() == []
        assert client.get(f"/api/v1/series/{series_id}/seasons/{season_id}/episodes?profile_id={profile_id}").json() == []
        rating = client.patch(f"/api/v1/admin/movies/{candidate_id}/metadata", headers=origin,
            json={"content_rating": "all", "review_reference": "Editorial review confirms this is all ages."})
        assert rating.status_code == 200
        assert client.get(f"/api/v1/movies/{candidate_id}?profile_id={profile_id}").status_code == 200
        assert client.get("/api/v1/search", params={
            "q": "A reviewed open series", "content_type": "series", "profile_id": profile_id,
        }).json()["total"] == 1
        assert client.get(f"/api/v1/series/{series_id}/seasons/{season_id}/episodes?profile_id={profile_id}").json()

        series_list = f"/api/v1/profiles/{profile_id}/series-watchlist/{series_id}"
        assert client.put(series_list, headers=origin).json() == {"saved": True}
        assert client.put(series_list, headers=origin).json() == {"saved": True}
        assert client.get(f"/api/v1/profiles/{profile_id}/watchlist").json()["items"][0]["series"]["id"] == series_id
        saved = client.put(f"/api/v1/profiles/{profile_id}/progress/{candidate_id}", headers=origin,
                           json={"current_time": 90, "duration": 90, "completed": True, "flush": True})
        assert saved.status_code == 200, saved.text
        season_progress = client.get(f"/api/v1/profiles/{profile_id}/series-progress/{series_id}")
        assert season_progress.status_code == 200, season_progress.text
        assert season_progress.json()["seasons"][0]["completed"] == 1
        assert season_progress.json()["seasons"][0]["total"] == 1

        disabled = client.patch(
            f"/api/v1/admin/series/{series_id}", headers=origin, json={**data, "enabled": False}
        )
        assert disabled.status_code == 200
        assert client.get(f"/api/v1/series/{series_id}").status_code == 404
        assert client.get(f"/api/v1/movies/{candidate_id}").status_code == 404
        assert client.get(f"/api/v1/episodes/by-movie/{candidate_id}").status_code == 404
        assert client.get("/api/v1/search", params={
            "q": "A reviewed open series", "content_type": "series",
        }).json()["total"] == 0
        assert client.get(f"/api/v1/profiles/{profile_id}/watchlist").json()["total"] == 0
        assert client.get(f"/api/v1/profiles/{profile_id}/series-progress/{series_id}").status_code == 404
    finally:
        app.dependency_overrides.clear()
        client.close()


def test_search_filters_metadata_paginates_and_tracks_only_real_public_topics() -> None:
    client, factory = client_with_test_db()
    try:
        film = make_movie("Tamil River", VerificationStatus.VERIFIED)
        film.language_code = "ta"
        film.content_rating = "all"
        film.duration_seconds = 1800
        actor = Person(name="Maya River")
        director = Person(name="Arun Lake")
        genre = Genre(key="animation", name="Animation")
        with factory() as session:
            add_movie(session, film)
            film.normalized_genres = [genre]
            film.credit_links = [
                MovieCredit(person=actor, role="actor"),
                MovieCredit(person=director, role="director"),
            ]
            session.add(make_movie("Pending Tamil River", VerificationStatus.PENDING_REVIEW))
            second = make_movie("Tamil River Two", VerificationStatus.VERIFIED)
            second.language_code = "ta"
            second.content_rating = "all"
            second.duration_seconds = 1200
            second.normalized_genres = [genre]
            add_movie(session, second)
            session.commit()

        with client:
            by_cast = client.get("/api/v1/search", params={"q": "Maya River", "content_type": "film"})
            assert by_cast.status_code == 200, by_cast.text
            assert [item["title"] for item in by_cast.json()["items"]] == ["Tamil River"]
            assert by_cast.json()["items"][0]["cast"] == ["Maya River"]

            filtered = client.get("/api/v1/search", params={
                "genre": "Animation", "language_code": "ta", "year_from": 2024,
                "year_to": 2024, "min_runtime": 20, "max_runtime": 40, "sort": "year_desc",
            })
            assert filtered.status_code == 200, filtered.text
            assert filtered.json()["total"] == 2
            page = client.get("/api/v1/search", params={
                "genre": "Animation", "language_code": "ta", "offset": 1, "limit": 1,
            })
            assert page.json()["total"] == 2 and len(page.json()["items"]) == 1
            assert page.json()["items"][0]["title"] == "Tamil River Two"

            suggestions = client.get("/api/v1/search/suggestions", params={"q": "Tamil"})
            assert suggestions.status_code == 200
            assert {row["title"] for row in suggestions.json()} == {"Tamil River", "Tamil River Two"}
            options = client.get("/api/v1/search/options")
            assert "Animation" in options.json()["genres"]
            assert {language["code"] for language in options.json()["languages"]} == {"ta"}

            for _ in range(2):
                popular = client.get("/api/v1/search", params={"q": "Tamil River", "content_type": "film"})
                assert popular.status_code == 200
            popular_rows = client.get("/api/v1/search/popular").json()
            assert popular_rows[0] == {"term": "tamil river", "search_count": 2}
            assert client.get("/api/v1/search", params={
                "min_runtime": 40, "max_runtime": 20,
            }).status_code == 422
    finally:
        app.dependency_overrides.clear()
        client.close()


def test_profile_watchlist_and_cross_device_progress_are_private_and_gated() -> None:
    client, factory = client_with_test_db()
    origin = {"Origin": "http://localhost:3000"}
    try:
        register = client.post("/api/v1/auth/register", headers=origin, json={
            "email": "library-viewer@example.com",
            "password": "Forest lights travel 731!",
            "display_name": "Library Viewer",
        })
        assert register.status_code == 201, register.text
        profile_id = client.get("/api/v1/profiles").json()[0]["id"]
        public = make_movie("Verified library film", VerificationStatus.VERIFIED)
        public.content_rating = "all"
        public.duration_seconds = 1800
        adult = make_movie("Adult library film", VerificationStatus.VERIFIED)
        adult.content_rating = "adult"
        pending = make_movie("Unpublished library candidate", VerificationStatus.PENDING_REVIEW)
        with factory() as session:
            add_movie(session, public)
            add_movie(session, adult)
            add_movie(session, pending)
            session.commit()
            public_id, adult_id, pending_id = public.id, adult.id, pending.id

        watchlist = f"/api/v1/profiles/{profile_id}/watchlist"
        progress = f"/api/v1/profiles/{profile_id}/progress"
        assert client.get(watchlist).headers["cache-control"] == "no-store"
        assert client.put(f"{watchlist}/{pending_id}", headers=origin).status_code == 404
        assert client.put(f"{watchlist}/{adult_id}", headers=origin).status_code == 200
        assert client.put(f"{watchlist}/{public_id}").status_code == 403
        assert client.put(f"{watchlist}/{public_id}", headers=origin).json() == {"saved": True}
        assert client.put(f"{watchlist}/{public_id}", headers=origin).json() == {"saved": True}
        listing = client.get(watchlist).json()
        assert listing["total"] == 2 and {row["movie"]["id"] for row in listing["items"]} == {public_id, adult_id}

        saved = client.put(f"{progress}/{public_id}", headers=origin, json={
            "current_time": 500, "duration": 1800,
        })
        assert saved.status_code == 200, saved.text
        assert saved.json()["current_time"] == 500
        throttled = client.put(f"{progress}/{public_id}", headers=origin, json={
            "current_time": 650, "duration": 1800,
        })
        assert throttled.json()["current_time"] == 500
        flushed = client.put(f"{progress}/{public_id}", headers=origin, json={
            "current_time": 700, "duration": 1800, "flush": True,
        })
        assert flushed.json()["current_time"] == 700
        assert client.get(f"{progress}/{public_id}").json()["current_time"] == 700
        assert client.get(f"{progress}?continue_watching=true").json()["total"] == 1
        completed = client.put(f"{progress}/{public_id}", headers=origin, json={
            "current_time": 1800, "duration": 1800, "completed": True, "flush": True,
        })
        assert completed.json()["completed"] is True
        assert client.get(f"{progress}?continue_watching=true").json()["items"] == []
        assert client.get(progress).json()["items"][0]["movie"]["id"] == public_id

        pin_profile = client.post("/api/v1/profiles", headers=origin, json={
            "display_name": "PIN profile", "age_limit": "teen", "pin": "2468",
            "account_password": "Forest lights travel 731!",
        })
        assert pin_profile.status_code == 201, pin_profile.text
        pin_id = pin_profile.json()["id"]
        pin_watchlist = f"/api/v1/profiles/{pin_id}/watchlist"
        pin_progress = f"/api/v1/profiles/{pin_id}/progress"
        assert client.get(pin_watchlist).status_code == 403
        assert client.put(f"{pin_progress}/{public_id}", headers=origin, json={"current_time": 30}).status_code == 403
        assert client.post(f"/api/v1/profiles/{pin_id}/unlock", headers=origin, json={"pin": "2468"}).status_code == 200
        assert client.put(f"{pin_progress}/{adult_id}", headers=origin, json={"current_time": 30}).status_code == 404
        assert client.put(f"{pin_watchlist}/{public_id}", headers=origin).status_code == 200
        assert client.get(pin_watchlist).json()["total"] == 1

        with factory() as session:
            published = session.get(Movie, public_id)
            assert published is not None
            published.verification_status = VerificationStatus.DISABLED
            session.commit()
        assert client.get(watchlist).json()["total"] == 1
        assert client.get(progress).json()["total"] == 0
        assert client.get(f"{progress}/{public_id}").status_code == 404
        with factory() as session:
            published = session.get(Movie, public_id)
            assert published is not None
            published.verification_status = VerificationStatus.VERIFIED
            session.commit()

        assert client.delete(f"{progress}/{public_id}", headers=origin).status_code == 200
        assert client.get(progress).json()["total"] == 0
        assert client.delete(f"{watchlist}/{public_id}", headers=origin).json() == {"saved": False}
        assert client.get(watchlist).json()["total"] == 1

        client.post("/api/v1/auth/logout", headers=origin)
        assert client.get(watchlist).status_code == 401
        other = client.post("/api/v1/auth/register", headers=origin, json={
            "email": "other-library-viewer@example.com",
            "password": "Forest lights travel 731!",
            "display_name": "Other Viewer",
        })
        assert other.status_code == 201
        assert client.get(watchlist).status_code == 404
    finally:
        app.dependency_overrides.clear()
        client.close()


def test_recommendations_finder_ratings_and_surprise_use_verified_activity(monkeypatch) -> None:
    client, factory = client_with_test_db()
    origin = {"Origin": "http://localhost:3000"}
    try:
        registered = client.post("/api/v1/auth/register", headers=origin, json={
            "email": "discovery-viewer@example.com", "password": "Forest lights travel 731!",
            "display_name": "Viewer",
        })
        assert registered.status_code == 201
        profile = client.post("/api/v1/profiles", headers=origin, json={
            "display_name": "Tamil viewer", "languages": ["Tamil"], "genres": ["Animation"],
            "age_limit": "all", "account_password": "Forest lights travel 731!",
        })
        assert profile.status_code == 201, profile.text
        profile_id = profile.json()["id"]
        animation = Genre(key="animation", name="Animation")
        english = make_movie("English animation", VerificationStatus.VERIFIED)
        english.language_code, english.content_rating, english.duration_seconds = "en", "all", 900
        english.normalized_genres = [animation]
        tamil = make_movie("Tamil animation", VerificationStatus.VERIFIED)
        tamil.language_code, tamil.content_rating, tamil.duration_seconds = "ta", "all", 1200
        tamil.normalized_genres = [animation]
        pending = make_movie("Hidden animation", VerificationStatus.PENDING_REVIEW)
        with factory() as session:
            add_movie(session, english)
            add_movie(session, tamil)
            add_movie(session, pending)
            session.commit()
            english_id, tamil_id, pending_id = english.id, tamil.id, pending.id

        rec = client.get("/api/v1/discovery/recommendations", params={"profile_id": profile_id})
        assert rec.status_code == 200, rec.text
        assert rec.json()["items"][0]["id"] == tamil_id
        assert "Matches a preferred language" in rec.json()["items"][0]["reasons"]
        assert pending_id not in {item["id"] for item in rec.json()["items"]}
        assert client.put(f"/api/v1/profiles/{profile_id}/ratings/{english_id}", headers=origin,
                          json={"rating": 6}).status_code == 422
        rating = client.put(f"/api/v1/profiles/{profile_id}/ratings/{english_id}", headers=origin,
                            json={"rating": 5})
        assert rating.status_code == 200, rating.text
        assert rating.json() == {"average": 5.0, "count": 1, "yours": 5}
        assert client.get(f"/api/v1/discovery/ratings/{english_id}").json()["yours"] is None
        assert client.put(f"/api/v1/profiles/{profile_id}/ratings/{pending_id}", headers=origin,
                          json={"rating": 5}).status_code == 404

        found = client.post("/api/v1/discovery/finder", headers=origin, json={
            "query": "Find an animated movie in Tamil under 30 minutes", "profile_id": profile_id,
        })
        assert found.status_code == 200, found.text
        assert found.json()["mode"] == "rules"
        assert [item["id"] for item in found.json()["items"]] == [tamil_id]
        assert found.json()["intent"]["max_runtime_minutes"] == 30

        watched = client.put(f"/api/v1/profiles/{profile_id}/progress/{tamil_id}", headers=origin,
                             json={"current_time": 1200, "duration": 1200, "completed": True})
        assert watched.status_code == 200
        rec = client.get("/api/v1/discovery/recommendations", params={"profile_id": profile_id}).json()
        assert tamil_id not in {item["id"] for item in rec["items"]}
        surprise = client.post("/api/v1/discovery/surprise", headers=origin, json={
            "profile_id": profile_id, "genre": "Animation", "language_code": "ta", "exclude_watched": True,
        })
        assert surprise.json()["item"] is None
        rails = client.get("/api/v1/discovery/rails", params={"profile_id": profile_id}).json()["rails"]
        assert next(rail for rail in rails if rail["key"] == "trending")["items"][0]["id"] == tamil_id
        assert next(rail for rail in rails if rail["key"] == "top-rated")["items"][0]["id"] == english_id
        assert client.delete(f"/api/v1/profiles/{profile_id}/ratings/{english_id}", headers=origin).json()["count"] == 0

        from app.discovery import engine, finder
        from app.discovery.schemas import FinderIntent

        with factory() as session:
            for index in range(5):
                viewer = ViewerProfile(user_id=registered.json()["id"], display_name=f"Test {index}")
                session.add(viewer)
                session.flush()
                session.add(PlaybackProgress(profile_id=viewer.id, movie_id=english_id,
                                           current_time=10, duration=900))
                if index < 3:
                    session.add(PlaybackProgress(profile_id=viewer.id, movie_id=tamil_id,
                                               current_time=10, duration=1200))
            session.commit()
            viewer = session.get(ViewerProfile, profile_id)
            catalog = engine.snapshot(session, viewer)
            assert catalog.collaborative[english_id] == (3, "Tamil animation")
            monkeypatch.setattr(finder, "ollama_intent", lambda _queries: FinderIntent(language_code="en"))
            intent, mode = finder.interpret(["Find an animated movie in Tamil"], catalog, use_model=True)
            assert mode == "ollama" and intent.language_code == "ta" and intent.genres == ["Animation"]
            monkeypatch.setattr(finder, "ollama_intent", lambda _queries: None)
            intent, mode = finder.interpret(["Science fiction under 30 minutes", "shorter"], catalog, use_model=True)
            assert mode == "rules" and intent.max_runtime_minutes == 15
    finally:
        app.dependency_overrides.clear()
        client.close()


def add_movie(session: Session, movie: Movie) -> None:
    should_publish = movie.verification_status == VerificationStatus.VERIFIED
    if should_publish:
        movie.verification_status = VerificationStatus.PENDING_REVIEW
        movie.verified_at = None
    session.add(movie)
    session.flush()
    if not should_publish:
        return

    timestamp = datetime.now(UTC)
    review = RightsReview(
        movie_id=movie.id,
        reviewed_at=timestamp,
        approved=True,
        reviewer="Catalog test reviewer",
        source_provider=movie.source_provider,
        source_url=movie.source_url,
        license_type=movie.license_type,
        license_url=movie.license_url,
        rights_holder=movie.rights_holder,
        attribution=movie.attribution,
    )
    source = SourceVerification(
        movie_id=movie.id,
        checked_at=timestamp,
        source_provider=movie.source_provider,
        playback_url=movie.playback_url,
        source_host="media.example.invalid",
        passed=True,
        transport_status=206,
        content_type="video/mp4",
        range_supported=True,
        byte_count=1,
        total_bytes=1024,
        ffprobe_passed=True,
        duration_seconds=90.0,
        video_codec="h264",
        audio_codec="aac",
        width=1280,
        height=720,
    )
    playback = PlaybackVerification(
        movie_id=movie.id,
        checked_at=timestamp,
        playback_url=movie.playback_url,
        playback_started=True,
        time_advanced=True,
        played_seconds=12.0,
        seek_attempted=True,
        seek_succeeded=True,
        passed=True,
    )
    session.add_all([review, source, playback])
    session.flush()
    movie.rights_review_id = review.id
    movie.rights_approved_at = timestamp
    movie.source_verification_id = source.id
    movie.technical_verified_at = timestamp
    movie.playback_verification_id = playback.id
    movie.browser_playback_verified_at = timestamp
    movie.verification_status = VerificationStatus.VERIFIED
    movie.verified_at = timestamp
    session.flush()
