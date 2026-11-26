"""add physical stock count sessions and items

Revision ID: 0010_physical_stock_counts
Revises: 0009_returns_and_refunds
Create Date: 2026-11-26
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0010_physical_stock_counts"
down_revision = "0009_returns_and_refunds"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    # 1. Create `stock_count_sessions` table
    if "stock_count_sessions" not in existing_tables:
        op.create_table(
            "stock_count_sessions",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("store_id", UUID(as_uuid=True), nullable=False),
            sa.Column("session_code", sa.String(80), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="OPEN"),
            sa.Column("counted_by", sa.String(100), nullable=True),
            sa.Column("approved_by", sa.String(100), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id", "store_id"],
                ["stores.organization_id", "stores.id"],
                name="fk_stock_count_sessions_store",
                ondelete="RESTRICT",
            ),
            sa.UniqueConstraint("organization_id", "session_code", name="uq_stock_count_sessions_org_code"),
            sa.UniqueConstraint("organization_id", "id", name="uq_stock_count_sessions_org_id"),
        )
        op.create_index("idx_stock_count_sessions_org_store", "stock_count_sessions", ["organization_id", "store_id"])
        op.create_index("idx_stock_count_sessions_org_status", "stock_count_sessions", ["organization_id", "status"])

    # 2. Create `stock_count_items` table
    if "stock_count_items" not in existing_tables:
        op.create_table(
            "stock_count_items",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("session_id", UUID(as_uuid=True), nullable=False),
            sa.Column("product_id", UUID(as_uuid=True), nullable=False),
            sa.Column("batch_id", UUID(as_uuid=True), nullable=True),
            sa.Column("system_sellable", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
            sa.Column("system_quarantined", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
            sa.Column("counted_sellable", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
            sa.Column("counted_quarantined", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
            sa.Column("variance_sellable", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
            sa.Column("variance_quarantined", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
            sa.Column("discrepancy_class", sa.String(50), nullable=False, server_default="NONE"),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id", "session_id"],
                ["stock_count_sessions.organization_id", "stock_count_sessions.id"],
                name="fk_stock_count_items_session",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id", "product_id"],
                ["products.organization_id", "products.id"],
                name="fk_stock_count_items_product",
                ondelete="RESTRICT",
            ),
            sa.UniqueConstraint("organization_id", "id", name="uq_stock_count_items_org_id"),
        )
        op.create_index("idx_stock_count_items_org_session", "stock_count_items", ["organization_id", "session_id"])
        op.create_index("idx_stock_count_items_org_prod", "stock_count_items", ["organization_id", "product_id"])


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    if "stock_count_items" in existing_tables:
        op.drop_table("stock_count_items")
    if "stock_count_sessions" in existing_tables:
        op.drop_table("stock_count_sessions")
