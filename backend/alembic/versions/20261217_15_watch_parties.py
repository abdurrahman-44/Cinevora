"""Store private watch parties, memberships and chat.

Revision ID: 20261217_15
Revises: 20261217_14
"""
import sqlalchemy as sa

from alembic import op

revision = "20261217_15"
down_revision = "20261217_14"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "watch_parties",
        sa.Column("code", sa.String(24), primary_key=True),
        sa.Column("host_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("movie_id", sa.String(36), sa.ForeignKey("movies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("playing", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Float(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("revision", sa.Integer(), nullable=False),
    )
    op.create_index("ix_watch_parties_host_created", "watch_parties", ["host_id", "created_at"])
    op.create_index("ix_watch_parties_expires_at", "watch_parties", ["expires_at"])
    op.create_table(
        "watch_party_members",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("party_code", sa.String(24), sa.ForeignKey("watch_parties.code", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("profile_id", sa.String(36), sa.ForeignKey("viewer_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("muted", sa.Boolean(), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_chat_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("party_code", "user_id", name="uq_party_member_user"),
    )
    op.create_index("ix_watch_party_members_party_code", "watch_party_members", ["party_code"])
    op.create_table(
        "watch_party_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("party_code", sa.String(24), sa.ForeignKey("watch_parties.code", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.String(36), sa.ForeignKey("watch_party_members.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author", sa.String(60), nullable=False),
        sa.Column("text", sa.String(400), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_party_messages_room_time", "watch_party_messages", ["party_code", "created_at"])


def downgrade() -> None:
    op.drop_table("watch_party_messages")
    op.drop_table("watch_party_members")
    op.drop_table("watch_parties")
