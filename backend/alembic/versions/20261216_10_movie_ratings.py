"""Add profile movie ratings.

Revision ID: 20261216_10
Revises: 20261216_09
"""

import sqlalchemy as sa

from alembic import op

revision = "20261216_10"
down_revision = "20261216_09"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "movie_ratings",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("profile_id", sa.String(36), sa.ForeignKey("viewer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("movie_id", sa.String(36), sa.ForeignKey("movies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("profile_id", "movie_id", name="uq_rating_profile_movie"),
        sa.CheckConstraint("rating >= 1 AND rating <= 5", name="ck_rating_range"),
    )
    op.create_index("ix_ratings_movie", "movie_ratings", ["movie_id"])


def downgrade() -> None:
    op.drop_index("ix_ratings_movie", table_name="movie_ratings")
    op.drop_table("movie_ratings")
