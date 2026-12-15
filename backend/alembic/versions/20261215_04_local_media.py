"""Track the origin and checksum of authorized local media.

Revision ID: 20261215_04
Revises: 20261215_03
"""

import sqlalchemy as sa

from alembic import op

revision = "20261215_04"
down_revision = "20261215_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("movies", "source_verifications"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("source_media_url", sa.Text(), nullable=True))
            batch.add_column(sa.Column("asset_sha256", sa.String(64), nullable=True))


def downgrade() -> None:
    op.execute(
        "UPDATE movies SET verification_status = 'PENDING_REVIEW', verified_at = NULL, "
        "technical_verified_at = NULL, source_verification_id = NULL WHERE asset_sha256 IS NOT NULL"
    )
    for table in ("source_verifications", "movies"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("asset_sha256")
            batch.drop_column("source_media_url")
