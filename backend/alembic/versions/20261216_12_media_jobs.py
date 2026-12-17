"""Durable media verification jobs.

Revision ID: 20261216_12
Revises: 20261216_11
"""
import sqlalchemy as sa

from alembic import op

revision = "20261216_12"
down_revision = "20261216_11"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "media_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("movie_id", sa.String(36), sa.ForeignKey("movies.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("allow_temporary_copy", sa.Boolean(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("error", sa.Text()),
    )
    op.create_index("ix_media_jobs_status", "media_jobs", ["status"])


def downgrade() -> None:
    op.drop_table("media_jobs")
