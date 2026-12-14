"""Create the initial movie catalog table.

Revision ID: 20261214_01
Revises:
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261214_01"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "movies",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("release_year", sa.Integer(), nullable=True),
        sa.Column("genres", sa.Text(), nullable=False),
        sa.Column("poster_url", sa.Text(), nullable=True),
        sa.Column("playback_url", sa.Text(), nullable=False),
        sa.Column("source_provider", sa.String(length=80), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("license_type", sa.String(length=120), nullable=False),
        sa.Column("license_url", sa.Text(), nullable=False),
        sa.Column("rights_holder", sa.String(length=240), nullable=False),
        sa.Column("attribution", sa.Text(), nullable=False),
        sa.Column(
            "verification_status",
            sa.Enum(
                "PENDING_REVIEW",
                "PENDING_VERIFICATION",
                "VERIFIED",
                "TEMPORARILY_UNAVAILABLE",
                "FAILED",
                "RIGHTS_REVIEW_REQUIRED",
                "DISABLED",
                name="verificationstatus",
                native_enum=False,
                length=25,
            ),
            nullable=False,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_movies_title", "movies", ["title"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_movies_title", table_name="movies")
    op.drop_table("movies")
