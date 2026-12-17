"""Store authorized creator posters.

Revision ID: 20261217_14
Revises: 20261217_13
"""
import sqlalchemy as sa

from alembic import op

revision = "20261217_14"
down_revision = "20261217_13"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "creator_posters",
        sa.Column("movie_id", sa.String(36), sa.ForeignKey("creator_submissions.movie_id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("png", sa.LargeBinary(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("creator_posters")
