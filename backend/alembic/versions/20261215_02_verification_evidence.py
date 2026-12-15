"""Persist review evidence and require it before publishing a movie.

Revision ID: 20261215_02
Revises: 20261214_01
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261215_02"
down_revision: str | Sequence[str] | None = "20261214_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Prior VERIFIED rows had no independently recorded rights, technical, or
    # browser evidence. Keep them in the catalog, but safely hide them.
    op.execute(
        "UPDATE movies SET verification_status = 'PENDING_REVIEW', verified_at = NULL "
        "WHERE verification_status = 'VERIFIED'"
    )

    op.create_table(
        "rights_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("movie_id", sa.String(length=36), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("reviewer", sa.String(length=240), nullable=False),
        sa.Column("source_provider", sa.String(length=80), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("license_type", sa.String(length=120), nullable=False),
        sa.Column("license_url", sa.Text(), nullable=False),
        sa.Column("rights_holder", sa.String(length=240), nullable=False),
        sa.Column("attribution", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["movie_id"], ["movies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_rights_reviews_movie_reviewed", "rights_reviews", ["movie_id", "reviewed_at"])

    op.create_table(
        "source_verifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("movie_id", sa.String(length=36), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_provider", sa.String(length=80), nullable=False),
        sa.Column("playback_url", sa.Text(), nullable=False),
        sa.Column("source_host", sa.String(length=253), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("transport_status", sa.Integer(), nullable=True),
        sa.Column("content_type", sa.String(length=160), nullable=True),
        sa.Column("range_supported", sa.Boolean(), nullable=False),
        sa.Column("byte_count", sa.Integer(), nullable=False),
        sa.Column("total_bytes", sa.Integer(), nullable=True),
        sa.Column("ffprobe_passed", sa.Boolean(), nullable=False),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("video_codec", sa.String(length=40), nullable=True),
        sa.Column("audio_codec", sa.String(length=40), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["movie_id"], ["movies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_source_verifications_movie_checked", "source_verifications", ["movie_id", "checked_at"]
    )

    op.create_table(
        "playback_verifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("movie_id", sa.String(length=36), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("playback_url", sa.Text(), nullable=False),
        sa.Column("playback_started", sa.Boolean(), nullable=False),
        sa.Column("time_advanced", sa.Boolean(), nullable=False),
        sa.Column("played_seconds", sa.Float(), nullable=False),
        sa.Column("seek_attempted", sa.Boolean(), nullable=False),
        sa.Column("seek_succeeded", sa.Boolean(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["movie_id"], ["movies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_playback_verifications_movie_checked", "playback_verifications", ["movie_id", "checked_at"]
    )

    with op.batch_alter_table("movies") as batch_op:
        batch_op.add_column(sa.Column("rights_approved_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("technical_verified_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("browser_playback_verified_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("rights_review_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("source_verification_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("playback_verification_id", sa.String(length=36), nullable=True))
        batch_op.add_column(
            sa.Column("consecutive_source_failures", sa.Integer(), server_default="0", nullable=False)
        )
        batch_op.create_check_constraint(
            "ck_movies_nonnegative_source_failures", "consecutive_source_failures >= 0"
        )
        batch_op.create_check_constraint(
            "ck_movies_verified_has_complete_evidence",
            "verification_status != 'VERIFIED' OR "
            "(rights_approved_at IS NOT NULL AND technical_verified_at IS NOT NULL "
            "AND browser_playback_verified_at IS NOT NULL AND verified_at IS NOT NULL "
            "AND rights_review_id IS NOT NULL AND source_verification_id IS NOT NULL "
            "AND playback_verification_id IS NOT NULL "
            "AND length(trim(source_provider)) > 0 AND length(trim(source_url)) > 0 "
            "AND length(trim(license_type)) > 0 AND length(trim(license_url)) > 0 "
            "AND length(trim(rights_holder)) > 0 AND length(trim(attribution)) > 0)",
        )


def downgrade() -> None:
    op.drop_index("ix_playback_verifications_movie_checked", table_name="playback_verifications")
    op.drop_table("playback_verifications")
    op.drop_index("ix_source_verifications_movie_checked", table_name="source_verifications")
    op.drop_table("source_verifications")
    op.drop_index("ix_rights_reviews_movie_reviewed", table_name="rights_reviews")
    op.drop_table("rights_reviews")
    with op.batch_alter_table("movies") as batch_op:
        batch_op.drop_constraint("ck_movies_verified_has_complete_evidence", type_="check")
        batch_op.drop_constraint("ck_movies_nonnegative_source_failures", type_="check")
        batch_op.drop_column("consecutive_source_failures")
        batch_op.drop_column("playback_verification_id")
        batch_op.drop_column("source_verification_id")
        batch_op.drop_column("rights_review_id")
        batch_op.drop_column("browser_playback_verified_at")
        batch_op.drop_column("technical_verified_at")
        batch_op.drop_column("rights_approved_at")
