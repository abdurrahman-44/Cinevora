"""Persist platform settings.

Revision ID: 20261216_11
Revises: 20261216_10
"""
import sqlalchemy as sa

from alembic import op

revision = "20261216_11"
down_revision = "20261216_10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("brand_name", sa.String(60), nullable=False),
        sa.Column("maintenance", sa.Boolean(), nullable=False),
        sa.Column("featured_movie_ids", sa.JSON(), nullable=False),
    )
    settings = sa.table("platform_settings", sa.column("id", sa.Integer),
                        sa.column("brand_name", sa.String), sa.column("maintenance", sa.Boolean),
                        sa.column("featured_movie_ids", sa.JSON))
    op.bulk_insert(settings, [{"id": 1, "brand_name": "Cinevora", "maintenance": False,
                               "featured_movie_ids": []}])


def downgrade() -> None:
    op.drop_table("platform_settings")
