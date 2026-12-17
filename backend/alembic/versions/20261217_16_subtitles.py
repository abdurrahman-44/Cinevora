"""Persist separately licensed subtitle tracks.

Revision ID: 20261217_16
Revises: 20261217_15
"""
import sqlalchemy as sa

from alembic import op

revision = "20261217_16"
down_revision = "20261217_15"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "subtitle_tracks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("movie_id", sa.String(36), sa.ForeignKey("movies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language_code", sa.String(12), sa.ForeignKey("languages.code"), nullable=False),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("webvtt", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("license_type", sa.String(120), nullable=False),
        sa.Column("license_url", sa.Text(), nullable=False),
        sa.Column("rights_holder", sa.String(240), nullable=False),
        sa.Column("attribution", sa.Text(), nullable=False),
        sa.Column("submitted_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reviewed_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("review_notes", sa.Text()),
        sa.UniqueConstraint("movie_id", "language_code", "label", name="uq_subtitle_movie_language_label"),
    )
    op.create_index("ix_subtitle_tracks_movie_status", "subtitle_tracks", ["movie_id", "status"])


def downgrade() -> None:
    op.drop_table("subtitle_tracks")
