from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.accounts.models import utcnow
from app.db import Base


class CreatorProfile(Base):
    __tablename__ = "creator_profiles"

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
    )
    name: Mapped[str] = mapped_column(String(120))
    bio: Mapped[str] = mapped_column(Text)
    website: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), index=True, default="pending")
    review_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CreatorSubmission(Base):
    __tablename__ = "creator_submissions"

    movie_id: Mapped[str] = mapped_column(
        ForeignKey("movies.id", ondelete="CASCADE"), primary_key=True,
    )
    creator_id: Mapped[str | None] = mapped_column(
        ForeignKey("creator_profiles.user_id", ondelete="SET NULL"), index=True,
    )
    declaration: Mapped[str] = mapped_column(Text)
    rights_reference: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), index=True, default="draft")
    review_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CreatorPoster(Base):
    __tablename__ = "creator_posters"

    movie_id: Mapped[str] = mapped_column(
        ForeignKey("creator_submissions.movie_id", ondelete="CASCADE"), primary_key=True,
    )
    png: Mapped[bytes] = mapped_column(LargeBinary)
    sha256: Mapped[str] = mapped_column(String(64))
