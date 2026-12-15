from collections.abc import Iterator
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.catalog.models import (
    Movie,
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
                raise AssertionError("Database accepted a verified movie without evidence references")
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
