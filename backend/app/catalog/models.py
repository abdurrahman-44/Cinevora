from datetime import datetime
from enum import StrEnum
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class VerificationStatus(StrEnum):
    PENDING_REVIEW = "pending_review"
    PENDING_VERIFICATION = "pending_verification"
    VERIFIED = "verified"
    TEMPORARILY_UNAVAILABLE = "temporarily_unavailable"
    FAILED = "failed"
    RIGHTS_REVIEW_REQUIRED = "rights_review_required"
    DISABLED = "disabled"


class Movie(Base):
    __tablename__ = "movies"
    __table_args__ = (
        CheckConstraint("kind IN ('film', 'episode')", name="ck_movies_kind"),
        CheckConstraint(
            "content_rating IS NULL OR content_rating IN ('all', 'teen', 'adult')",
            name="ck_movies_content_rating",
        ),
        Index("ix_movies_release_year", "release_year"),
        Index("ix_movies_language_kind", "language_code", "kind"),
        CheckConstraint(
            "consecutive_source_failures >= 0",
            name="ck_movies_nonnegative_source_failures",
        ),
        CheckConstraint(
            "verification_status != 'VERIFIED' OR "
            "(rights_approved_at IS NOT NULL AND technical_verified_at IS NOT NULL "
            "AND browser_playback_verified_at IS NOT NULL AND verified_at IS NOT NULL "
            "AND rights_review_id IS NOT NULL AND source_verification_id IS NOT NULL "
            "AND playback_verification_id IS NOT NULL "
            "AND length(trim(source_provider)) > 0 AND length(trim(source_url)) > 0 "
            "AND length(trim(license_type)) > 0 AND length(trim(license_url)) > 0 "
            "AND length(trim(rights_holder)) > 0 AND length(trim(attribution)) > 0)",
            name="ck_movies_verified_has_complete_evidence",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title: Mapped[str] = mapped_column(String(240), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    release_year: Mapped[int | None]
    genres: Mapped[str] = mapped_column(Text, nullable=False, default="")
    kind: Mapped[str] = mapped_column(
        String(12), nullable=False, default="film", server_default="film"
    )
    language_code: Mapped[str | None] = mapped_column(
        ForeignKey("languages.code", name="fk_movies_language_code")
    )
    content_rating: Mapped[str | None] = mapped_column(String(12))
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    review_reference: Mapped[str | None] = mapped_column(Text)
    normalized_genres: Mapped[list["Genre"]] = relationship(
        secondary="movie_genres", lazy="selectin"
    )
    credit_links: Mapped[list["MovieCredit"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan"
    )
    poster_url: Mapped[str | None] = mapped_column(Text)
    playback_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_media_url: Mapped[str | None] = mapped_column(Text)
    asset_sha256: Mapped[str | None] = mapped_column(String(64))
    source_provider: Mapped[str] = mapped_column(String(80), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    license_type: Mapped[str] = mapped_column(String(120), nullable=False)
    license_url: Mapped[str] = mapped_column(Text, nullable=False)
    rights_holder: Mapped[str] = mapped_column(String(240), nullable=False)
    attribution: Mapped[str] = mapped_column(Text, nullable=False)
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus, native_enum=False),
        nullable=False,
        default=VerificationStatus.PENDING_REVIEW,
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rights_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    technical_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    browser_playback_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rights_review_id: Mapped[str | None] = mapped_column(String(36))
    source_verification_id: Mapped[str | None] = mapped_column(String(36))
    playback_verification_id: Mapped[str | None] = mapped_column(String(36))
    consecutive_source_failures: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RightsReview(Base):
    __tablename__ = "rights_reviews"
    __table_args__ = (Index("ix_rights_reviews_movie_reviewed", "movie_id", "reviewed_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    movie_id: Mapped[str] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), nullable=False
    )
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reviewer: Mapped[str] = mapped_column(String(240), nullable=False)
    source_provider: Mapped[str] = mapped_column(String(80), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    license_type: Mapped[str] = mapped_column(String(120), nullable=False)
    license_url: Mapped[str] = mapped_column(Text, nullable=False)
    rights_holder: Mapped[str] = mapped_column(String(240), nullable=False)
    attribution: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class SourceVerification(Base):
    __tablename__ = "source_verifications"
    __table_args__ = (Index("ix_source_verifications_movie_checked", "movie_id", "checked_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    movie_id: Mapped[str] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), nullable=False
    )
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_provider: Mapped[str] = mapped_column(String(80), nullable=False)
    playback_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_host: Mapped[str] = mapped_column(String(253), nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    transport_status: Mapped[int | None] = mapped_column(Integer)
    content_type: Mapped[str | None] = mapped_column(String(160))
    range_supported: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source_kind: Mapped[str] = mapped_column(
        String(20), nullable=False, default="direct", server_default="direct"
    )
    manifest_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    manifest_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    segment_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    source_media_url: Mapped[str | None] = mapped_column(Text)
    asset_sha256: Mapped[str | None] = mapped_column(String(64))
    byte_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_bytes: Mapped[int | None] = mapped_column(Integer)
    ffprobe_passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    video_codec: Mapped[str | None] = mapped_column(String(40))
    audio_codec: Mapped[str | None] = mapped_column(String(40))
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)


class PlaybackVerification(Base):
    __tablename__ = "playback_verifications"
    __table_args__ = (Index("ix_playback_verifications_movie_checked", "movie_id", "checked_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    movie_id: Mapped[str] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), nullable=False
    )
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    playback_url: Mapped[str] = mapped_column(Text, nullable=False)
    playback_started: Mapped[bool] = mapped_column(Boolean, nullable=False)
    time_advanced: Mapped[bool] = mapped_column(Boolean, nullable=False)
    played_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    seek_attempted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    seek_succeeded: Mapped[bool] = mapped_column(Boolean, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)


class Language(Base):
    __tablename__ = "languages"
    code: Mapped[str] = mapped_column(String(12), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)


class Genre(Base):
    __tablename__ = "genres"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))


class MovieGenre(Base):
    __tablename__ = "movie_genres"
    __table_args__ = (Index("ix_movie_genres_genre_key", "genre_key"),)
    movie_id: Mapped[str] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), primary_key=True
    )
    genre_key: Mapped[str] = mapped_column(
        ForeignKey("genres.key", ondelete="CASCADE"), primary_key=True
    )


class Person(Base):
    __tablename__ = "people"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(160), index=True)


class MovieCredit(Base):
    __tablename__ = "movie_credits"
    __table_args__ = (
        CheckConstraint("role IN ('actor', 'director')", name="ck_movie_credits_role"),
        Index("ix_movie_credits_person_role", "person_id", "role", "movie_id"),
    )
    movie_id: Mapped[str] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), primary_key=True
    )
    person_id: Mapped[str] = mapped_column(
        ForeignKey("people.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(12), primary_key=True)
    person: Mapped[Person] = relationship(lazy="joined")


class Series(Base):
    __tablename__ = "series"
    __table_args__ = (
        Index("ix_series_release_year", "release_year"),
        Index("ix_series_language", "language_code"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title: Mapped[str] = mapped_column(String(240), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    release_year: Mapped[int | None]
    language_code: Mapped[str | None] = mapped_column(ForeignKey("languages.code"))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    normalized_genres: Mapped[list[Genre]] = relationship(
        secondary="series_genres", lazy="selectin"
    )


class SeriesGenre(Base):
    __tablename__ = "series_genres"
    __table_args__ = (Index("ix_series_genres_genre_key", "genre_key"),)
    series_id: Mapped[str] = mapped_column(
        ForeignKey("series.id", ondelete="CASCADE"), primary_key=True
    )
    genre_key: Mapped[str] = mapped_column(
        ForeignKey("genres.key", ondelete="CASCADE"), primary_key=True
    )


class Season(Base):
    __tablename__ = "seasons"
    __table_args__ = (
        UniqueConstraint("series_id", "number", name="uq_seasons_series_number"),
        CheckConstraint("number > 0", name="ck_seasons_number"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    series_id: Mapped[str] = mapped_column(ForeignKey("series.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(240), default="")


class Episode(Base):
    __tablename__ = "episodes"
    __table_args__ = (
        UniqueConstraint("season_id", "number", name="uq_episodes_season_number"),
        CheckConstraint("number > 0", name="ck_episodes_number"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    season_id: Mapped[str] = mapped_column(ForeignKey("seasons.id", ondelete="CASCADE"), index=True)
    movie_id: Mapped[str] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"), unique=True)
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text, default="")


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(64))
    resource_type: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[str] = mapped_column(String(36))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), index=True
    )


class SearchPopularity(Base):
    __tablename__ = "search_popularity"
    __table_args__ = (
        CheckConstraint("search_count >= 1", name="ck_search_popularity_positive_count"),
        Index("ix_search_popularity_rank", "search_count", "last_searched_at"),
    )
    term: Mapped[str] = mapped_column(String(80), primary_key=True)
    search_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_searched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )
