"""add users, roles, saas subscriptions and audit logs

Revision ID: 0011_users_and_saas_tenancy
Revises: 0010_physical_stock_counts
Create Date: 2026-11-26
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0011_users_and_saas_tenancy"
down_revision = "0010_physical_stock_counts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    # 1. Create `users` table
    if "users" not in existing_tables:
        op.create_table(
            "users",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("store_id", UUID(as_uuid=True), nullable=True),
            sa.Column("email", sa.String(200), nullable=False),
            sa.Column("hashed_password", sa.String(255), nullable=False),
            sa.Column("full_name", sa.String(150), nullable=False),
            sa.Column("role", sa.String(50), nullable=False, server_default="CASHIER"),
            sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id"],
                ["organizations.id"],
                name="fk_users_organization",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id", "store_id"],
                ["stores.organization_id", "stores.id"],
                name="fk_users_store",
                ondelete="SET NULL",
            ),
            sa.UniqueConstraint("organization_id", "email", name="uq_users_org_email"),
            sa.UniqueConstraint("organization_id", "id", name="uq_users_org_id"),
        )
        op.create_index("idx_users_org_role", "users", ["organization_id", "role"])
        op.create_index("idx_users_org_store", "users", ["organization_id", "store_id"])

    # 2. Create `saas_subscriptions` table
    if "saas_subscriptions" not in existing_tables:
        op.create_table(
            "saas_subscriptions",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("plan_name", sa.String(50), nullable=False, server_default="GROWTH"),
            sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"),
            sa.Column("max_stores", sa.Integer(), nullable=False, server_default="5"),
            sa.Column("max_users", sa.Integer(), nullable=False, server_default="25"),
            sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id"],
                ["organizations.id"],
                name="fk_saas_subscriptions_org",
                ondelete="CASCADE",
            ),
            sa.UniqueConstraint("organization_id", "id", name="uq_saas_subscriptions_org_id"),
        )
        op.create_index("idx_saas_subscriptions_org", "saas_subscriptions", ["organization_id"])

    # 3. Create `platform_audit_logs` table
    if "platform_audit_logs" not in existing_tables:
        op.create_table(
            "platform_audit_logs",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("actor_id", UUID(as_uuid=True), nullable=True),
            sa.Column("actor_name", sa.String(150), nullable=False, server_default="System"),
            sa.Column("action", sa.String(100), nullable=False),
            sa.Column("resource", sa.String(100), nullable=False),
            sa.Column("details", sa.Text(), nullable=True),
            sa.Column("ip_address", sa.String(45), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id"],
                ["organizations.id"],
                name="fk_platform_audit_logs_org",
                ondelete="CASCADE",
            ),
            sa.UniqueConstraint("organization_id", "id", name="uq_platform_audit_logs_org_id"),
        )
        op.create_index("idx_platform_audit_logs_org_action", "platform_audit_logs", ["organization_id", "action"])
        op.create_index("idx_platform_audit_logs_org_date", "platform_audit_logs", ["organization_id", "created_at"])


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    if "platform_audit_logs" in existing_tables:
        op.drop_table("platform_audit_logs")
    if "saas_subscriptions" in existing_tables:
        op.drop_table("saas_subscriptions")
    if "users" in existing_tables:
        op.drop_table("users")
