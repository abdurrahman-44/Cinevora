from collections.abc import Iterator
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.catalog.models import Movie, VerificationStatus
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
            session.add_all(
                [
                    make_movie("Needs rights review", VerificationStatus.PENDING_REVIEW),
                    make_movie("Cleared film", VerificationStatus.VERIFIED),
                ]
            )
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
            session.add(movie)
            session.commit()
            movie_id = movie.id

        with client:
            response = client.get(f"/api/v1/movies/{movie_id}")
            assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()
        client.close()
