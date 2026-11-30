"""add auth sessions, login history, password reset tokens, and rbac extensions

Revision ID: 0012_auth_sessions_and_rbac
Revises: 0011_users_and_saas_tenancy
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0012_auth_sessions_and_rbac"
down_revision = "0011_users_and_saas_tenancy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    # 1. Extend `users` table additively
    if "users" in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns("users")}
        if "username" not in existing_cols:
            op.add_column("users", sa.Column("username", sa.String(100), nullable=True))
        if "custom_permissions" not in existing_cols:
            op.add_column("users", sa.Column("custom_permissions", JSONB, nullable=True))
        if "failed_login_attempts" not in existing_cols:
            op.add_column("users", sa.Column("failed_login_attempts", sa.Integer, nullable=False, server_default="0"))
        if "locked_until" not in existing_cols:
            op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
        if "last_login_at" not in existing_cols:
            op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
        if "password_changed_at" not in existing_cols:
            op.add_column("users", sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True))

    # 2. Create `user_store_assignments` table
    if "user_store_assignments" not in existing_tables:
        op.create_table(
            "user_store_assignments",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("user_id", UUID(as_uuid=True), nullable=False),
            sa.Column("store_id", UUID(as_uuid=True), nullable=False),
            sa.Column("is_primary", sa.Boolean, nullable=False, server_default=sa.text("false")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"], name="fk_usa_user", ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["organization_id", "store_id"], ["stores.organization_id", "stores.id"], name="fk_usa_store", ondelete="CASCADE"),
            sa.UniqueConstraint("organization_id", "user_id", "store_id", name="uq_user_store_assignments"),
        )

    # 3. Create `user_sessions` table
    if "user_sessions" not in existing_tables:
        op.create_table(
            "user_sessions",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("user_id", UUID(as_uuid=True), nullable=False),
            sa.Column("ip_address", sa.String(45), nullable=True),
            sa.Column("user_agent", sa.String(255), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_reason", sa.String(120), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"], name="fk_user_sessions_user", ondelete="CASCADE"),
        )
        op.create_index("ix_user_sessions_user_active", "user_sessions", ["user_id", "revoked_at", "expires_at"])

    # 4. Create `login_history` table
    if "login_history" not in existing_tables:
        op.create_table(
            "login_history",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=True),
            sa.Column("user_id", UUID(as_uuid=True), nullable=True),
            sa.Column("email_attempted", sa.String(200), nullable=False),
            sa.Column("success", sa.Boolean, nullable=False),
            sa.Column("failure_reason", sa.String(120), nullable=True),
            sa.Column("ip_address", sa.String(45), nullable=True),
            sa.Column("user_agent", sa.String(255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )

    # 5. Create `password_reset_tokens` table
    if "password_reset_tokens" not in existing_tables:
        op.create_table(
            "password_reset_tokens",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("user_id", UUID(as_uuid=True), nullable=False),
            sa.Column("token_hash", sa.String(128), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_by", UUID(as_uuid=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"], name="fk_pwd_reset_user", ondelete="CASCADE"),
            sa.UniqueConstraint("token_hash", name="uq_pwd_reset_token_hash"),
        )


def downgrade() -> None:
    # Additive migration: preserve data on downgrade unless explicitly dropped
    pass
