from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.accounts.models import new_id, utcnow
from app.db import Base


class WatchParty(Base):
    __tablename__ = "watch_parties"
    __table_args__ = (Index("ix_watch_parties_host_created", "host_id", "created_at"),)

    code: Mapped[str] = mapped_column(String(24), primary_key=True)
    host_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    movie_id: Mapped[str] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"))
    playing: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[float] = mapped_column(Float, default=0)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(Integer, default=1)


class PartyMember(Base):
    __tablename__ = "watch_party_members"
    __table_args__ = (UniqueConstraint("party_code", "user_id", name="uq_party_member_user"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    party_code: Mapped[str] = mapped_column(ForeignKey("watch_parties.code", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    profile_id: Mapped[str] = mapped_column(ForeignKey("viewer_profiles.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10), default="joined")
    muted: Mapped[bool] = mapped_column(Boolean, default=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_chat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PartyMessage(Base):
    __tablename__ = "watch_party_messages"
    __table_args__ = (Index("ix_party_messages_room_time", "party_code", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    party_code: Mapped[str] = mapped_column(ForeignKey("watch_parties.code", ondelete="CASCADE"))
    member_id: Mapped[str] = mapped_column(ForeignKey("watch_party_members.id", ondelete="CASCADE"))
    author: Mapped[str] = mapped_column(String(60))
    text: Mapped[str] = mapped_column(String(400))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
