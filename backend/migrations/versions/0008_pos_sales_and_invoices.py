"""add pos sales invoices and invoice lines

Revision ID: 0008_pos_sales_and_invoices
Revises: 0007_goods_receipt_notes
Create Date: 2026-11-24
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0008_pos_sales_and_invoices"
down_revision = "0007_goods_receipt_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    # 1. Create `invoices` table
    if "invoices" not in existing_tables:
        op.create_table(
            "invoices",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("store_id", UUID(as_uuid=True), nullable=False),
            sa.Column("invoice_number", sa.String(80), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="COMPLETED"),
            sa.Column("sale_datetime", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("payment_method", sa.String(50), nullable=False, server_default="CASH"),
            sa.Column("customer_name", sa.String(120), nullable=True),
            sa.Column("customer_phone", sa.String(50), nullable=True),
            sa.Column("cashier_name", sa.String(100), nullable=True),
            sa.Column("subtotal_amount", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("discount_amount", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("tax_amount", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("total_amount", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("amount_paid", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("change_returned", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id", "store_id"],
                ["stores.organization_id", "stores.id"],
                name="fk_invoices_store",
                ondelete="RESTRICT",
            ),
            sa.UniqueConstraint("organization_id", "invoice_number", name="uq_invoices_org_invoice_num"),
            sa.UniqueConstraint("organization_id", "id", name="uq_invoices_org_id"),
        )
        op.create_index("idx_invoices_org_store", "invoices", ["organization_id", "store_id"])
        op.create_index("idx_invoices_org_date", "invoices", ["organization_id", "sale_datetime"])

    # 2. Create `invoice_lines` table
    if "invoice_lines" not in existing_tables:
        op.create_table(
            "invoice_lines",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("invoice_id", UUID(as_uuid=True), nullable=False),
            sa.Column("product_id", UUID(as_uuid=True), nullable=False),
            sa.Column("batch_id", UUID(as_uuid=True), nullable=True),
            sa.Column("quantity", sa.Numeric(12, 3), nullable=False),
            sa.Column("unit_price", sa.Numeric(12, 3), nullable=False),
            sa.Column("tax_rate_pct", sa.Numeric(5, 2), nullable=False, server_default="0.00"),
            sa.Column("discount_amount", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("line_subtotal", sa.Numeric(14, 3), nullable=False),
            sa.Column("tax_amount", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("line_total", sa.Numeric(14, 3), nullable=False),
            sa.Column("barcode_scanned", sa.String(100), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id", "invoice_id"],
                ["invoices.organization_id", "invoices.id"],
                name="fk_invoice_lines_invoice",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id", "product_id"],
                ["products.organization_id", "products.id"],
                name="fk_invoice_lines_product",
                ondelete="RESTRICT",
            ),
            sa.UniqueConstraint("organization_id", "id", name="uq_invoice_lines_org_id"),
            sa.CheckConstraint("quantity > 0", name="ck_invoice_lines_qty_positive"),
            sa.CheckConstraint("unit_price >= 0", name="ck_invoice_lines_unit_price_non_neg"),
            sa.CheckConstraint("tax_rate_pct >= 0 AND tax_rate_pct <= 100", name="ck_invoice_lines_tax_rate_valid"),
        )
        op.create_index("idx_invoice_lines_org_invoice", "invoice_lines", ["organization_id", "invoice_id"])
        op.create_index("idx_invoice_lines_org_product", "invoice_lines", ["organization_id", "product_id"])


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    if "invoice_lines" in existing_tables:
        op.drop_table("invoice_lines")

    if "invoices" in existing_tables:
        op.drop_table("invoices")
