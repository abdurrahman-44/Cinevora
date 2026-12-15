from hashlib import sha256
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.catalog.models import Movie, VerificationStatus
from app.catalog.publication import publish_verified_movie
from app.db import Base, get_db
from app.main import app
from app.media.local import asset_path, asset_url, ingest_authorized_mp4
from app.media.records import (
    record_playback_verification,
    record_rights_review,
    record_source_verification,
)
from app.media.verification import (
    MediaVerificationError,
    ProbeMetadata,
    SourceVerificationResult,
    TransportResult,
)


def test_local_media_is_range_served_only_after_publication_or_loopback_review(tmp_path, monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    content = b"0123456789"
    digest = sha256(content).hexdigest()
    asset_path(tmp_path, digest).write_bytes(content)
    settings = SimpleNamespace(app_env="development", media_review_enabled=False, media_storage_dir=str(tmp_path))
    monkeypatch.setattr("app.media.routes.get_settings", lambda: settings)

    def database():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = database
    try:
        with factory() as session:
            movie = Movie(title="Local test", playback_url=asset_url(digest), asset_sha256=digest,
                          source_media_url="https://media.example.invalid/film.mp4", source_provider="test",
                          source_url="https://example.invalid/film", license_type="CC BY 4.0",
                          license_url="https://creativecommons.org/licenses/by/4.0/", rights_holder="Author",
                          attribution="Author", verification_status=VerificationStatus.PENDING_REVIEW)
            session.add(movie)
            session.flush()
            with pytest.raises(ValueError, match="requires matching"):
                publish_verified_movie(session, movie)
            session.commit()
            movie_id = movie.id

        with TestClient(app, client=("127.0.0.1", 1234)) as local:
            assert local.get(asset_url(digest)).status_code == 404
            settings.media_review_enabled = True
            response = local.get(asset_url(digest), headers={"Range": "bytes=2-4"})
            assert response.status_code == 206 and response.content == b"234"
            assert response.headers["content-range"] == "bytes 2-4/10"
        with TestClient(app, client=("192.0.2.1", 1234)) as remote:
            assert remote.get(asset_url(digest)).status_code == 404

        with factory() as session:
            movie = session.get(Movie, movie_id)
            assert movie
            record_rights_review(session, movie, approved=True, reviewer="Test reviewer")
            result = SourceVerificationResult(
                True, "media.example.invalid", TransportResult(206, "video/mp4", True, 1, 10),
                ProbeMetadata(10, "h264", "aac", 320, 180), None, source_kind="local",
                source_media_url=movie.source_media_url, asset_sha256=digest,
            )
            record_source_verification(session, movie, result, verified_url=movie.playback_url)
            record_playback_verification(session, movie, playback_url=movie.playback_url, playback_started=True,
                                         time_advanced=True, played_seconds=2, seek_attempted=True, seek_succeeded=True)
            publish_verified_movie(session, movie)
            session.commit()
        settings.media_review_enabled = False
        with TestClient(app, client=("192.0.2.1", 1234)) as public:
            assert public.get(asset_url(digest), headers={"Range": "bytes=0-0"}).status_code == 206
            asset_path(tmp_path, digest).write_bytes(b"changed content")
            assert public.get(asset_url(digest)).status_code == 404
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_local_ingest_requires_explicit_copy_permission(tmp_path):
    with pytest.raises(MediaVerificationError, match="explicitly authorized"):
        ingest_authorized_mp4("https://example.invalid/film.mp4", allowed_hosts={"example.invalid"},
                              storage_dir=tmp_path, allow_persistent_copy=False)
