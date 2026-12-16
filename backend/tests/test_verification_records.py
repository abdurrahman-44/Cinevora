from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.accounts import models as account_models  # noqa: F401
from app.catalog.models import Movie, VerificationStatus
from app.db import Base
from app.media.records import (
    record_playback_verification,
    record_rights_review,
    record_source_verification,
)
from app.media.verification import ProbeMetadata, SourceVerificationResult, TransportResult


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as database:
        yield database
    engine.dispose()


def make_movie(session: Session) -> Movie:
    movie = Movie(
        title="Evidence candidate",
        playback_url="https://media.example.invalid/film.mp4",
        source_provider="reviewed-provider",
        source_url="https://provider.example.invalid/film",
        license_type="CC BY 4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        rights_holder="Film author",
        attribution="Film author (2024)",
        verification_status=VerificationStatus.PENDING_VERIFICATION,
    )
    session.add(movie)
    session.flush()
    return movie


def passed_source_result() -> SourceVerificationResult:
    return SourceVerificationResult(
        passed=True,
        source_host="media.example.invalid",
        transport=TransportResult(206, "video/mp4", True, 1, 2048),
        probe=ProbeMetadata(120.0, "h264", "aac", 1920, 1080),
        error=None,
    )


def test_source_verification_is_persisted_without_publishing(session: Session) -> None:
    movie = make_movie(session)
    row = record_source_verification(
        session,
        movie,
        passed_source_result(),
        verified_url=movie.playback_url,
        checked_at=datetime(2026, 12, 15, tzinfo=UTC),
    )

    assert row.passed is True
    assert row.ffprobe_passed is True
    assert row.video_codec == "h264"
    assert movie.source_verification_id == row.id
    assert movie.technical_verified_at == row.checked_at
    assert movie.consecutive_source_failures == 0
    assert movie.verification_status == VerificationStatus.PENDING_VERIFICATION


def test_hls_evidence_requires_manifest_and_segment_checks(session: Session) -> None:
    movie = make_movie(session)
    movie.playback_url = "https://media.example.invalid/film.m3u8"
    result = SourceVerificationResult(
        passed=True, source_host="media.example.invalid",
        transport=TransportResult(200, "application/vnd.apple.mpegurl", False, 120, None),
        probe=ProbeMetadata(120, "h264", "aac", 1280, 720), error=None,
        source_kind="hls", manifest_verified=True, manifest_count=2, segment_count=30,
    )
    row = record_source_verification(session, movie, result, verified_url=movie.playback_url)
    assert row.passed and row.manifest_verified and row.segment_count == 30
    assert movie.source_verification_id == row.id

    incomplete = SourceVerificationResult(
        passed=True, source_host="media.example.invalid", transport=result.transport,
        probe=result.probe, error=None, source_kind="hls", manifest_verified=False,
    )
    rejected = record_source_verification(session, movie, incomplete, verified_url=movie.playback_url)
    assert not rejected.passed and movie.source_verification_id is None


def test_failed_source_check_is_recorded_and_clears_technical_gate(session: Session) -> None:
    movie = make_movie(session)
    result = SourceVerificationResult(
        passed=False,
        source_host="media.example.invalid",
        transport=TransportResult(503, "text/plain", False, 0, None, "Media source returned HTTP 503"),
        probe=None,
        error="Media source returned HTTP 503",
    )
    row = record_source_verification(session, movie, result, verified_url=movie.playback_url)

    assert row.passed is False
    assert row.error == "Media source returned HTTP 503"
    assert movie.source_verification_id is None
    assert movie.technical_verified_at is None
    assert movie.consecutive_source_failures == 1


def test_failed_recheck_unpublishes_previously_verified_title(session: Session) -> None:
    movie = make_movie(session)
    record_rights_review(session, movie, approved=True, reviewer="Reviewer")
    record_source_verification(session, movie, passed_source_result(), verified_url=movie.playback_url)
    record_playback_verification(
        session,
        movie,
        playback_url=movie.playback_url,
        playback_started=True,
        time_advanced=True,
        played_seconds=15,
        seek_attempted=True,
        seek_succeeded=True,
    )
    movie.verification_status = VerificationStatus.VERIFIED
    movie.verified_at = datetime.now(UTC)
    session.flush()

    failed = SourceVerificationResult(
        passed=False,
        source_host="media.example.invalid",
        transport=TransportResult(503, "text/plain", False, 0, None, "Media source returned HTTP 503"),
        probe=None,
        error="Media source returned HTTP 503",
    )
    record_source_verification(session, movie, failed, verified_url=movie.playback_url)

    assert movie.verification_status == VerificationStatus.TEMPORARILY_UNAVAILABLE
    assert movie.verified_at is None
    assert movie.technical_verified_at is None
    assert movie.source_verification_id is None
    session.flush()


def test_browser_gate_requires_playback_time_and_a_successful_seek(session: Session) -> None:
    movie = make_movie(session)
    failed = record_playback_verification(
        session,
        movie,
        playback_url=movie.playback_url,
        playback_started=True,
        time_advanced=True,
        played_seconds=10,
        seek_attempted=True,
        seek_succeeded=False,
        error="Seeking left the player buffering",
    )
    assert failed.passed is False
    assert movie.playback_verification_id is None
    assert movie.browser_playback_verified_at is None

    passed = record_playback_verification(
        session,
        movie,
        playback_url=movie.playback_url,
        playback_started=True,
        time_advanced=True,
        played_seconds=20,
        seek_attempted=True,
        seek_succeeded=True,
    )
    assert passed.passed is True
    assert movie.playback_verification_id == passed.id
    assert movie.browser_playback_verified_at == passed.checked_at


def test_rights_reviews_keep_snapshots_and_rejections_remove_approval(session: Session) -> None:
    movie = make_movie(session)
    approved = record_rights_review(session, movie, approved=True, reviewer="Reviewer A")
    assert approved.source_url == movie.source_url
    assert movie.rights_review_id == approved.id
    assert movie.rights_approved_at == approved.reviewed_at

    rejected = record_rights_review(session, movie, approved=False, reviewer="Reviewer B", notes="License unclear")
    assert rejected.approved is False
    assert rejected.notes == "License unclear"
    assert movie.rights_review_id is None
    assert movie.rights_approved_at is None
    assert movie.verification_status == VerificationStatus.PENDING_VERIFICATION


def test_verification_cannot_be_recorded_for_a_different_playback_url(session: Session) -> None:
    movie = make_movie(session)
    with pytest.raises(ValueError, match="exact playback URL"):
        record_source_verification(
            session,
            movie,
            passed_source_result(),
            verified_url="https://other.example.invalid/movie.mp4",
        )
