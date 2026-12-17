"""Creator applications and film submissions.

Revision ID: 20261217_13
Revises: 20261216_12
"""
import sqlalchemy as sa

from alembic import op

revision = "20261217_13"
down_revision = "20261216_12"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "creator_profiles",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("bio", sa.Text(), nullable=False),
        sa.Column("website", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("review_notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_creator_profiles_status", "creator_profiles", ["status"])
    op.create_table(
        "creator_submissions",
        sa.Column("movie_id", sa.String(36), sa.ForeignKey("movies.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("creator_id", sa.String(36), sa.ForeignKey("creator_profiles.user_id", ondelete="SET NULL")),
        sa.Column("declaration", sa.Text(), nullable=False),
        sa.Column("rights_reference", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("review_notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_creator_submissions_status", "creator_submissions", ["status"])
    op.create_index("ix_creator_submissions_creator_id", "creator_submissions", ["creator_id"])


def downgrade() -> None:
    op.drop_table("creator_submissions")
    op.drop_table("creator_profiles")
