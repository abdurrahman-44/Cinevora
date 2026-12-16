from collections.abc import Iterator
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.accounts.models import Permission, Role
from app.catalog.models import (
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
