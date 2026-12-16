"""Add profile watchlists for series.

Revision ID: 20261216_09
Revises: 20261216_08
"""

import sqlalchemy as sa

from alembic import op

revision = "20261216_09"
down_revision = "20261216_08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "series_watchlist_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "profile_id", sa.String(36), sa.ForeignKey("viewer_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "series_id", sa.String(36), sa.ForeignKey("series.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("profile_id", "series_id", name="uq_watchlist_profile_series"),
    )
    op.create_index(
        "ix_series_watchlist_profile_added", "series_watchlist_entries", ["profile_id", "added_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_series_watchlist_profile_added", table_name="series_watchlist_entries")
    op.drop_table("series_watchlist_entries")
