from __future__ import annotations

import math
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.catalog.models import (
    Movie,
    PlaybackVerification,
    RightsReview,
    SourceVerification,
    VerificationStatus,
)
from app.media.verification import SourceVerificationResult


def record_rights_review(
    session: Session,
    movie: Movie,
    *,
    approved: bool,
    reviewer: str,
    reviewed_at: datetime | None = None,
    notes: str | None = None,
) -> RightsReview:
    reviewer = reviewer.strip()
    if not reviewer:
        raise ValueError("Rights reviews require a named reviewer")
    if approved and not all(
        value.strip()
        for value in (
            movie.source_provider,
            movie.source_url,
            movie.license_type,
            movie.license_url,
            movie.rights_holder,
            movie.attribution,
        )
    ):
        raise ValueError("Rights approval requires complete source and attribution metadata")

    timestamp = reviewed_at or datetime.now(UTC)
    review = RightsReview(
        movie_id=movie.id,
        reviewed_at=timestamp,
        approved=approved,
        reviewer=reviewer,
        source_provider=movie.source_provider,
        source_url=movie.source_url,
        license_type=movie.license_type,
        license_url=movie.license_url,
        rights_holder=movie.rights_holder,
        attribution=movie.attribution,
        notes=notes,
    )
    session.add(review)
    session.flush()

    movie.rights_review_id = review.id if approved else None
    movie.rights_approved_at = timestamp if approved else None
    if not approved and movie.verification_status == VerificationStatus.VERIFIED:
        movie.verification_status = VerificationStatus.RIGHTS_REVIEW_REQUIRED
        movie.verified_at = None
    session.flush()
    return review


def record_source_verification(
    session: Session,
    movie: Movie,
    result: SourceVerificationResult,
    *,
    verified_url: str,
    checked_at: datetime | None = None,
) -> SourceVerification:
    if verified_url != movie.playback_url:
        raise ValueError("Source verification must target the movie's exact playback URL")

    transport = result.transport
    probe = result.probe
    passed = bool(
        result.passed
        and transport.error is None
        and (
            transport.range_supported
            if result.source_kind == "direct"
            else result.source_kind == "hls"
            and result.manifest_verified
            and result.manifest_count > 0
            and result.segment_count > 0
            or result.source_kind == "local"
            and transport.range_supported
            and result.asset_sha256 is not None
            and result.asset_sha256 == movie.asset_sha256
            and result.source_media_url is not None
            and result.source_media_url == movie.source_media_url
        )
        and probe is not None
        and probe.audio_codec is not None
    )
    row = SourceVerification(
        movie_id=movie.id,
        checked_at=checked_at or datetime.now(UTC),
        source_provider=movie.source_provider,
        playback_url=verified_url,
        source_host=result.source_host,
        passed=passed,
        transport_status=transport.status_code,
        content_type=transport.content_type,
        range_supported=transport.range_supported,
        source_kind=result.source_kind,
        manifest_verified=result.manifest_verified,
        manifest_count=result.manifest_count,
        segment_count=result.segment_count,
        source_media_url=result.source_media_url,
        asset_sha256=result.asset_sha256,
        byte_count=transport.byte_count,
        total_bytes=transport.total_bytes,
        ffprobe_passed=probe is not None,
        duration_seconds=probe.duration_seconds if probe else None,
        video_codec=probe.video_codec if probe else None,
        audio_codec=probe.audio_codec if probe else None,
        width=probe.width if probe else None,
        height=probe.height if probe else None,
        error=None
        if passed
        else result.error or transport.error or "Source verification did not pass",
    )
    session.add(row)
    session.flush()

    if passed:
        movie.source_verification_id = row.id
        movie.technical_verified_at = row.checked_at
        movie.duration_seconds = row.duration_seconds
        movie.consecutive_source_failures = 0
    else:
        movie.source_verification_id = None
        movie.technical_verified_at = None
        movie.duration_seconds = None
        movie.consecutive_source_failures += 1
        if movie.verification_status == VerificationStatus.VERIFIED:
            movie.verification_status = VerificationStatus.TEMPORARILY_UNAVAILABLE
            movie.verified_at = None
    session.flush()
    return row


def record_playback_verification(
    session: Session,
    movie: Movie,
    *,
    playback_url: str,
    playback_started: bool,
    time_advanced: bool,
    played_seconds: float,
    seek_attempted: bool,
    seek_succeeded: bool,
    error: str | None = None,
    checked_at: datetime | None = None,
) -> PlaybackVerification:
    if playback_url != movie.playback_url:
        raise ValueError("Browser playback verification must target the movie's exact playback URL")
    if not math.isfinite(played_seconds) or played_seconds < 0:
        raise ValueError("Played time must be a finite, nonnegative number")

    passed = bool(
        playback_started
        and time_advanced
        and played_seconds > 0
        and seek_attempted
        and seek_succeeded
    )
    row = PlaybackVerification(
        movie_id=movie.id,
        checked_at=checked_at or datetime.now(UTC),
        playback_url=playback_url,
        playback_started=playback_started,
        time_advanced=time_advanced,
        played_seconds=played_seconds,
        seek_attempted=seek_attempted,
        seek_succeeded=seek_succeeded,
        passed=passed,
        error=None
        if passed
        else error or "Browser playback, time advancement, and seeking must all pass",
    )
    session.add(row)
    session.flush()

    if passed:
        movie.playback_verification_id = row.id
        movie.browser_playback_verified_at = row.checked_at
    else:
        movie.playback_verification_id = None
        movie.browser_playback_verified_at = None
        if movie.verification_status == VerificationStatus.VERIFIED:
            movie.verification_status = VerificationStatus.TEMPORARILY_UNAVAILABLE
            movie.verified_at = None
    session.flush()
    return row
