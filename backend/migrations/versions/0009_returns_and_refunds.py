"""add returns and refund orders

Revision ID: 0009_returns_and_refunds
Revises: 0008_pos_sales_and_invoices
Create Date: 2026-11-26
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0009_returns_and_refunds"
down_revision = "0008_pos_sales_and_invoices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    # 1. Create `return_orders` table
    if "return_orders" not in existing_tables:
        op.create_table(
            "return_orders",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("store_id", UUID(as_uuid=True), nullable=False),
            sa.Column("original_invoice_id", UUID(as_uuid=True), nullable=False),
            sa.Column("return_number", sa.String(80), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="COMPLETED"),
            sa.Column("return_datetime", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("refund_method", sa.String(50), nullable=False, server_default="CASH"),
            sa.Column("total_refund_amount", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("reason", sa.String(200), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("processed_by", sa.String(100), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id", "store_id"],
                ["stores.organization_id", "stores.id"],
                name="fk_return_orders_store",
                ondelete="RESTRICT",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id", "original_invoice_id"],
                ["invoices.organization_id", "invoices.id"],
                name="fk_return_orders_invoice",
                ondelete="RESTRICT",
            ),
            sa.UniqueConstraint("organization_id", "return_number", name="uq_return_orders_org_ret_num"),
            sa.UniqueConstraint("organization_id", "id", name="uq_return_orders_org_id"),
        )
        op.create_index("idx_return_orders_org_store", "return_orders", ["organization_id", "store_id"])
        op.create_index("idx_return_orders_org_invoice", "return_orders", ["organization_id", "original_invoice_id"])
        op.create_index("idx_return_orders_org_date", "return_orders", ["organization_id", "return_datetime"])

    # 2. Create `return_order_lines` table
    if "return_order_lines" not in existing_tables:
        op.create_table(
            "return_order_lines",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("return_order_id", UUID(as_uuid=True), nullable=False),
            sa.Column("original_invoice_line_id", UUID(as_uuid=True), nullable=False),
            sa.Column("product_id", UUID(as_uuid=True), nullable=False),
            sa.Column("batch_id", UUID(as_uuid=True), nullable=True),
            sa.Column("quantity", sa.Numeric(12, 3), nullable=False),
            sa.Column("refund_unit_price", sa.Numeric(12, 3), nullable=False),
            sa.Column("tax_rate_pct", sa.Numeric(5, 2), nullable=False, server_default="0.00"),
            sa.Column("tax_refund_amount", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("line_refund_total", sa.Numeric(14, 3), nullable=False),
            sa.Column("condition", sa.String(30), nullable=False, server_default="SELLABLE"),
            sa.Column("reason", sa.String(200), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id", "return_order_id"],
                ["return_orders.organization_id", "return_orders.id"],
                name="fk_return_lines_return_order",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id", "original_invoice_line_id"],
                ["invoice_lines.organization_id", "invoice_lines.id"],
                name="fk_return_lines_invoice_line",
                ondelete="RESTRICT",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id", "product_id"],
                ["products.organization_id", "products.id"],
                name="fk_return_lines_product",
                ondelete="RESTRICT",
            ),
            sa.UniqueConstraint("organization_id", "id", name="uq_return_lines_org_id"),
            sa.CheckConstraint("quantity > 0", name="ck_return_lines_qty_positive"),
            sa.CheckConstraint("refund_unit_price >= 0", name="ck_return_lines_refund_price_non_neg"),
            sa.CheckConstraint("condition IN ('SELLABLE', 'DAMAGED_UNSELLABLE')", name="ck_return_lines_condition_valid"),
        )
        op.create_index("idx_return_lines_org_return", "return_order_lines", ["organization_id", "return_order_id"])
        op.create_index("idx_return_lines_org_inv_line", "return_order_lines", ["organization_id", "original_invoice_line_id"])
        op.create_index("idx_return_lines_org_product", "return_order_lines", ["organization_id", "product_id"])


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    if "return_order_lines" in existing_tables:
        op.drop_table("return_order_lines")
    if "return_orders" in existing_tables:
        op.drop_table("return_orders")
