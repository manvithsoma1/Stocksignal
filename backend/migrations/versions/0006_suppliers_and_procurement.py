"""add suppliers, purchase orders and purchase order lines

Revision ID: 0006_suppliers_and_procurement
Revises: 0005_product_barcode_pricing
Create Date: 2026-11-23
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0006_suppliers_and_procurement"
down_revision = "0005_product_barcode_pricing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    # 1. Create `suppliers` table with composite organization unique constraints
    if "suppliers" not in existing_tables:
        op.create_table(
            "suppliers",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("supplier_code", sa.String(60), nullable=False),
            sa.Column("name", sa.String(255), nullable=False),
            sa.Column("contact_person", sa.String(120), nullable=True),
            sa.Column("email", sa.String(255), nullable=True),
            sa.Column("phone", sa.String(50), nullable=True),
            sa.Column("address", sa.Text(), nullable=True),
            sa.Column("gstin", sa.String(20), nullable=True),
            sa.Column("payment_terms_days", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id"],
                ["organizations.id"],
                name="fk_suppliers_organization",
                ondelete="CASCADE",
            ),
            sa.UniqueConstraint("organization_id", "supplier_code", name="uq_suppliers_org_code"),
            sa.UniqueConstraint("organization_id", "id", name="uq_suppliers_org_id"),
        )
        op.create_index("idx_suppliers_org_active", "suppliers", ["organization_id", "is_active"])

    # 2. Create `purchase_orders` table
    if "purchase_orders" not in existing_tables:
        op.create_table(
            "purchase_orders",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("store_id", UUID(as_uuid=True), nullable=False),
            sa.Column("supplier_id", UUID(as_uuid=True), nullable=False),
            sa.Column("po_number", sa.String(80), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="DRAFT"),
            sa.Column("order_date", sa.Date(), nullable=False, server_default=sa.text("CURRENT_DATE")),
            sa.Column("expected_delivery_date", sa.Date(), nullable=True),
            sa.Column("subtotal_amount", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("tax_amount", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("total_amount", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id", "store_id"],
                ["stores.organization_id", "stores.id"],
                name="fk_po_store",
                ondelete="RESTRICT",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id", "supplier_id"],
                ["suppliers.organization_id", "suppliers.id"],
                name="fk_po_supplier",
                ondelete="RESTRICT",
            ),
            sa.UniqueConstraint("organization_id", "po_number", name="uq_purchase_orders_org_po_num"),
            sa.UniqueConstraint("organization_id", "id", name="uq_purchase_orders_org_id"),
        )
        op.create_index("idx_po_org_status", "purchase_orders", ["organization_id", "status"])
        op.create_index("idx_po_org_store", "purchase_orders", ["organization_id", "store_id"])

    # 3. Create `purchase_order_lines` table
    if "purchase_order_lines" not in existing_tables:
        op.create_table(
            "purchase_order_lines",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("purchase_order_id", UUID(as_uuid=True), nullable=False),
            sa.Column("product_id", UUID(as_uuid=True), nullable=False),
            sa.Column("ordered_quantity", sa.Numeric(12, 3), nullable=False),
            sa.Column("received_quantity", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
            sa.Column("unit_cost", sa.Numeric(12, 3), nullable=False),
            sa.Column("tax_rate_pct", sa.Numeric(5, 2), nullable=False, server_default="0.00"),
            sa.Column("line_total", sa.Numeric(14, 3), nullable=False),
            sa.Column("notes", sa.String(255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id", "purchase_order_id"],
                ["purchase_orders.organization_id", "purchase_orders.id"],
                name="fk_po_lines_po",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id", "product_id"],
                ["products.organization_id", "products.id"],
                name="fk_po_lines_product",
                ondelete="RESTRICT",
            ),
            sa.CheckConstraint("ordered_quantity > 0", name="ck_po_lines_ordered_qty_positive"),
            sa.CheckConstraint("received_quantity >= 0", name="ck_po_lines_received_qty_non_negative"),
            sa.CheckConstraint("unit_cost >= 0", name="ck_po_lines_unit_cost_non_negative"),
            sa.CheckConstraint("tax_rate_pct >= 0 AND tax_rate_pct <= 100", name="ck_po_lines_tax_rate_valid"),
        )
        op.create_index("idx_po_lines_po_id", "purchase_order_lines", ["purchase_order_id"])


def downgrade() -> None:
    op.drop_table("purchase_order_lines")
    op.drop_table("purchase_orders")
    op.drop_table("suppliers")

