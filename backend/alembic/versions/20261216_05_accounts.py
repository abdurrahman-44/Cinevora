"""Accounts, role permissions, sessions and viewer profiles.

Revision ID: 20261216_05
Revises: 20261215_04
"""

import sqlalchemy as sa

from alembic import op

revision = "20261216_05"
down_revision = "20261215_04"
branch_labels = None
depends_on = None

ROLE_PERMISSIONS = {
    "guest": [],
    "viewer": ["library:use"],
    "creator": ["library:use", "creator:submit"],
    "moderator": ["library:use", "reports:moderate"],
    "administrator": [
        "library:use",
        "reports:moderate",
        "catalog:manage",
        "users:manage",
        "platform:manage",
    ],
    "super_administrator": [
        "library:use",
        "reports:moderate",
        "catalog:manage",
        "users:manage",
        "platform:manage",
        "roles:manage",
    ],
}


def upgrade() -> None:
    op.create_table("roles", sa.Column("key", sa.String(32), primary_key=True))
    op.create_table("permissions", sa.Column("key", sa.String(64), primary_key=True))
    op.create_table(
        "role_permissions",
        sa.Column(
            "role_key",
            sa.String(32),
            sa.ForeignKey("roles.key", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "permission_key",
            sa.String(64),
            sa.ForeignKey("permissions.key", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    roles = sa.table("roles", sa.column("key", sa.String))
    permissions = sa.table("permissions", sa.column("key", sa.String))
    grants = sa.table(
        "role_permissions", sa.column("role_key", sa.String), sa.column("permission_key", sa.String)
    )
    op.bulk_insert(roles, [{"key": key} for key in ROLE_PERMISSIONS])
    op.bulk_insert(
        permissions,
        [{"key": key} for key in sorted({p for ps in ROLE_PERMISSIONS.values() for p in ps})],
    )
    op.bulk_insert(
        grants,
        [
            {"role_key": role, "permission_key": p}
            for role, ps in ROLE_PERMISSIONS.items()
            for p in ps
        ],
    )
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(512), nullable=False),
        sa.Column("role_key", sa.String(32), sa.ForeignKey("roles.key"), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("access_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("access_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("device", sa.String(256), nullable=False),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_table(
        "refresh_tokens",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column(
            "session_id",
            sa.String(36),
            sa.ForeignKey("user_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_refresh_tokens_session_id", "refresh_tokens", ["session_id"])
    op.create_table(
        "password_reset_tokens",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column(
            "user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])
    op.create_table(
        "viewer_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("display_name", sa.String(60), nullable=False),
        sa.Column("avatar", sa.String(24), nullable=False),
        sa.Column("languages", sa.JSON(), nullable=False),
        sa.Column("genres", sa.JSON(), nullable=False),
        sa.Column("age_limit", sa.String(12), nullable=False),
        sa.Column("pin_hash", sa.String(512)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_viewer_profiles_user_id", "viewer_profiles", ["user_id"])
    op.create_table(
        "profile_unlocks",
        sa.Column(
            "session_id",
            sa.String(36),
            sa.ForeignKey("user_sessions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "profile_id",
            sa.String(36),
            sa.ForeignKey("viewer_profiles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "auth_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("subject_hash", sa.String(64), nullable=False),
        sa.Column("address_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_auth_attempts_subject_time", "auth_attempts", ["subject_hash", "created_at"]
    )
    op.create_index(
        "ix_auth_attempts_address_time", "auth_attempts", ["address_hash", "created_at"]
    )


def downgrade() -> None:
    for table in (
        "auth_attempts",
        "profile_unlocks",
        "viewer_profiles",
        "password_reset_tokens",
        "refresh_tokens",
        "user_sessions",
        "users",
        "role_permissions",
        "permissions",
        "roles",
    ):
        op.drop_table(table)
