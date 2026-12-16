"""Add profile-scoped watchlists and cross-device playback progress.

Revision ID: 20261216_08
Revises: 20261216_07
"""

import sqlalchemy as sa

from alembic import op

revision = "20261216_08"
down_revision = "20261216_07"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "watchlist_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("viewer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "movie_id",
            sa.String(36),
            sa.ForeignKey("movies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("profile_id", "movie_id", name="uq_watchlist_profile_movie"),
    )
    op.create_index("ix_watchlist_profile_added", "watchlist_entries", ["profile_id", "added_at"])
    op.create_table(
        "playback_progress",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("viewer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "movie_id",
            sa.String(36),
            sa.ForeignKey("movies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("current_time", sa.Float(), nullable=False),
        sa.Column("duration", sa.Float(), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.Column("last_watched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("profile_id", "movie_id", name="uq_progress_profile_movie"),
        sa.CheckConstraint("current_time >= 0", name="ck_progress_nonnegative_current_time"),
        sa.CheckConstraint("duration >= 0", name="ck_progress_nonnegative_duration"),
    )
    op.create_index("ix_progress_profile_watched", "playback_progress", ["profile_id", "last_watched_at"])


def downgrade() -> None:
    op.drop_index("ix_progress_profile_watched", table_name="playback_progress")
    op.drop_table("playback_progress")
    op.drop_index("ix_watchlist_profile_added", table_name="watchlist_entries")
    op.drop_table("watchlist_entries")
