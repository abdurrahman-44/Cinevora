from sqlalchemy import and_, exists, or_, select
from sqlalchemy.orm import Session

from app.catalog.models import (
    Episode,
    Movie,
    PlaybackVerification,
    RightsReview,
    Season,
    Series,
    SourceVerification,
    VerificationStatus,
)


def _publication_evidence_complete():
    return (
        Movie.rights_approved_at.is_not(None),
        Movie.technical_verified_at.is_not(None),
        Movie.browser_playback_verified_at.is_not(None),
        Movie.rights_review_id.is_not(None),
        Movie.source_verification_id.is_not(None),
        Movie.playback_verification_id.is_not(None),
        exists().where(
            RightsReview.id == Movie.rights_review_id,
            RightsReview.movie_id == Movie.id,
            RightsReview.approved.is_(True),
            RightsReview.reviewed_at == Movie.rights_approved_at,
            RightsReview.source_provider == Movie.source_provider,
            RightsReview.source_url == Movie.source_url,
            RightsReview.license_type == Movie.license_type,
            RightsReview.license_url == Movie.license_url,
            RightsReview.rights_holder == Movie.rights_holder,
            RightsReview.attribution == Movie.attribution,
        ),
        exists().where(
            SourceVerification.id == Movie.source_verification_id,
            SourceVerification.movie_id == Movie.id,
            SourceVerification.passed.is_(True),
            or_(
                and_(
                    SourceVerification.source_kind == "direct",
                    SourceVerification.range_supported.is_(True),
                ),
                and_(
                    SourceVerification.source_kind == "hls",
                    SourceVerification.manifest_verified.is_(True),
                    SourceVerification.manifest_count > 0,
                    SourceVerification.segment_count > 0,
                ),
                and_(
                    SourceVerification.source_kind == "local",
                    SourceVerification.range_supported.is_(True),
                    SourceVerification.asset_sha256.is_not(None),
                    SourceVerification.asset_sha256 == Movie.asset_sha256,
                    SourceVerification.source_media_url.is_not(None),
                    SourceVerification.source_media_url == Movie.source_media_url,
                ),
            ),
            SourceVerification.checked_at == Movie.technical_verified_at,
            SourceVerification.source_provider == Movie.source_provider,
            SourceVerification.playback_url == Movie.playback_url,
        ),
        exists().where(
            PlaybackVerification.id == Movie.playback_verification_id,
            PlaybackVerification.movie_id == Movie.id,
            PlaybackVerification.passed.is_(True),
            PlaybackVerification.checked_at == Movie.browser_playback_verified_at,
            PlaybackVerification.playback_url == Movie.playback_url,
        ),
    )


def has_publication_evidence(session: Session, movie_id: str) -> bool:
    return (
        session.scalar(
            select(Movie.id).where(Movie.id == movie_id, *_publication_evidence_complete())
        )
        is not None
    )


def _rating_conditions(age_limit: str | None) -> tuple:
    if age_limit == "all":
        return (Movie.content_rating == "all",)
    if age_limit == "teen":
        return (Movie.content_rating.in_(["all", "teen"]),)
    return ()


def verified_movie_conditions(age_limit: str | None = None) -> tuple:
    """Conditions shared by every profile feature that references playable catalog items."""
    active_episode = exists(
        select(Episode.id)
        .join(Season, Episode.season_id == Season.id)
        .join(Series, Season.series_id == Series.id)
        .where(Episode.movie_id == Movie.id, Movie.kind == "episode", Series.enabled.is_(True))
    )
    return (
        Movie.verification_status == VerificationStatus.VERIFIED,
        Movie.verified_at.is_not(None),
        or_(Movie.kind == "film", active_episode),
        *_rating_conditions(age_limit),
        *_publication_evidence_complete(),
    )


def list_verified_movies(session: Session, age_limit: str | None = None) -> list[Movie]:
    statement = (
        select(Movie)
        .where(
            Movie.verification_status == VerificationStatus.VERIFIED,
            Movie.verified_at.is_not(None),
            Movie.kind == "film",
            *_rating_conditions(age_limit),
            *_publication_evidence_complete(),
        )
        .order_by(Movie.title.asc())
    )
    return list(session.scalars(statement))


def get_verified_movie(session: Session, movie_id: str, age_limit: str | None = None) -> Movie | None:
    statement = select(Movie).where(Movie.id == movie_id, *verified_movie_conditions(age_limit))
    return session.scalar(statement)


def verified_series_conditions(age_limit: str | None = None) -> tuple:
    playable = exists(
        select(Episode.id)
        .join(Season, Episode.season_id == Season.id)
        .join(Movie, Episode.movie_id == Movie.id)
        .where(
            Season.series_id == Series.id,
            Movie.kind == "episode",
            Movie.verification_status == VerificationStatus.VERIFIED,
            Movie.verified_at.is_not(None),
            *_rating_conditions(age_limit),
            *_publication_evidence_complete(),
        )
    )
    return Series.enabled.is_(True), playable


def list_verified_series(
    session: Session, *, offset: int = 0, limit: int = 24, age_limit: str | None = None
) -> list[Series]:
    statement = (
        select(Series)
        .where(*verified_series_conditions(age_limit))
        .order_by(Series.title)
        .offset(offset)
        .limit(limit)
    )
    return list(session.scalars(statement))


def get_verified_series(session: Session, series_id: str, age_limit: str | None = None) -> Series | None:
    return session.scalar(
        select(Series).where(Series.id == series_id, *verified_series_conditions(age_limit))
    )


def list_verified_episodes(
    session: Session, season_id: str, *, offset: int = 0, limit: int = 50,
    age_limit: str | None = None,
) -> list[tuple[Episode, Movie]]:
    statement = select(Episode, Movie).join(Movie, Episode.movie_id == Movie.id)
    statement = statement.join(Season, Episode.season_id == Season.id).join(
        Series, Season.series_id == Series.id
    )
    statement = (
        statement.where(
            Episode.season_id == season_id,
            Series.enabled.is_(True),
            Movie.kind == "episode",
            Movie.verification_status == VerificationStatus.VERIFIED,
            Movie.verified_at.is_not(None),
            *_rating_conditions(age_limit),
            *_publication_evidence_complete(),
        )
        .order_by(Episode.number)
        .offset(offset)
        .limit(limit)
    )
    return list(session.execute(statement).all())
