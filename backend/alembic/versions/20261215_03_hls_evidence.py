"""Record HLS manifest and segment verification evidence.

Revision ID: 20261215_03
Revises: 20261215_02
"""

import sqlalchemy as sa

from alembic import op

revision = "20261215_03"
down_revision = "20261215_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("source_verifications") as batch:
        batch.add_column(sa.Column("source_kind", sa.String(20), nullable=False, server_default="direct"))
        batch.add_column(sa.Column("manifest_verified", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("manifest_count", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("segment_count", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    # HLS evidence cannot be represented by the old schema; hide affected titles first.
    op.execute(
        "UPDATE movies SET verification_status = 'PENDING_REVIEW', verified_at = NULL, "
        "technical_verified_at = NULL, source_verification_id = NULL WHERE source_verification_id IN "
        "(SELECT id FROM source_verifications WHERE source_kind = 'hls')"
    )
    with op.batch_alter_table("source_verifications") as batch:
        batch.drop_column("segment_count")
        batch.drop_column("manifest_count")
        batch.drop_column("manifest_verified")
        batch.drop_column("source_kind")
