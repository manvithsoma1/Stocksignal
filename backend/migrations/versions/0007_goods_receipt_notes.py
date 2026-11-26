"""add goods receipt notes and goods receipt note lines

Revision ID: 0007_goods_receipt_notes
Revises: 0006_suppliers_and_procurement
Create Date: 2026-11-23
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0007_goods_receipt_notes"
down_revision = "0006_suppliers_and_procurement"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    # 1. Ensure `purchase_order_lines` has composite unique constraint (organization_id, id) for tenant-safe FK references
    po_lines_uqs = [uq["name"] for uq in inspector.get_unique_constraints("purchase_order_lines")]
    if "uq_po_lines_org_id" not in po_lines_uqs:
        op.create_unique_constraint("uq_po_lines_org_id", "purchase_order_lines", ["organization_id", "id"])

    # 2. Create `goods_receipt_notes` table
    if "goods_receipt_notes" not in existing_tables:
        op.create_table(
            "goods_receipt_notes",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("store_id", UUID(as_uuid=True), nullable=False),
            sa.Column("supplier_id", UUID(as_uuid=True), nullable=False),
            sa.Column("purchase_order_id", UUID(as_uuid=True), nullable=True),
            sa.Column("grn_number", sa.String(80), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="DRAFT"),
            sa.Column("received_date", sa.Date(), nullable=False, server_default=sa.text("CURRENT_DATE")),
            sa.Column("supplier_invoice_number", sa.String(100), nullable=True),
            sa.Column("total_received_units", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
            sa.Column("total_rejected_units", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
            sa.Column("total_received_amount", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id", "store_id"],
                ["stores.organization_id", "stores.id"],
                name="fk_grn_store",
                ondelete="RESTRICT",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id", "supplier_id"],
                ["suppliers.organization_id", "suppliers.id"],
                name="fk_grn_supplier",
                ondelete="RESTRICT",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id", "purchase_order_id"],
                ["purchase_orders.organization_id", "purchase_orders.id"],
                name="fk_grn_purchase_order",
                ondelete="SET NULL",
            ),
            sa.UniqueConstraint("organization_id", "grn_number", name="uq_goods_receipt_notes_org_grn_num"),
            sa.UniqueConstraint("organization_id", "id", name="uq_goods_receipt_notes_org_id"),
        )
        op.create_index("idx_grn_org_status", "goods_receipt_notes", ["organization_id", "status"])
        op.create_index("idx_grn_org_store", "goods_receipt_notes", ["organization_id", "store_id"])

    # 3. Create `goods_receipt_note_lines` table
    if "goods_receipt_note_lines" not in existing_tables:
        op.create_table(
            "goods_receipt_note_lines",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("grn_id", UUID(as_uuid=True), nullable=False),
            sa.Column("po_line_id", UUID(as_uuid=True), nullable=True),
            sa.Column("product_id", UUID(as_uuid=True), nullable=False),
            sa.Column("batch_id", UUID(as_uuid=True), nullable=True),
            sa.Column("received_quantity", sa.Numeric(12, 3), nullable=False),
            sa.Column("rejected_quantity", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
            sa.Column("unit_cost", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
            sa.Column("tax_rate_pct", sa.Numeric(5, 2), nullable=False, server_default="0.00"),
            sa.Column("line_total", sa.Numeric(14, 3), nullable=False, server_default="0.000"),
            sa.Column("batch_code", sa.String(100), nullable=True),
            sa.Column("expiry_date", sa.Date(), nullable=True),
            sa.Column("notes", sa.String(255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id", "grn_id"],
                ["goods_receipt_notes.organization_id", "goods_receipt_notes.id"],
                name="fk_grn_lines_grn",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id", "product_id"],
                ["products.organization_id", "products.id"],
                name="fk_grn_lines_product",
                ondelete="RESTRICT",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id", "po_line_id"],
                ["purchase_order_lines.organization_id", "purchase_order_lines.id"],
                name="fk_grn_lines_po_line",
                ondelete="SET NULL",
            ),
            sa.UniqueConstraint("organization_id", "id", name="uq_grn_lines_org_id"),
            sa.CheckConstraint("received_quantity > 0", name="ck_grn_lines_received_qty_positive"),
            sa.CheckConstraint("rejected_quantity >= 0", name="ck_grn_lines_rejected_qty_non_negative"),
            sa.CheckConstraint("unit_cost >= 0", name="ck_grn_lines_unit_cost_non_negative"),
            sa.CheckConstraint("tax_rate_pct >= 0 AND tax_rate_pct <= 100", name="ck_grn_lines_tax_rate_valid"),
        )
        op.create_index("idx_grn_lines_org_grn", "goods_receipt_note_lines", ["organization_id", "grn_id"])
        op.create_index("idx_grn_lines_org_product", "goods_receipt_note_lines", ["organization_id", "product_id"])


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    if "goods_receipt_note_lines" in existing_tables:
        op.drop_table("goods_receipt_note_lines")

    if "goods_receipt_notes" in existing_tables:
        op.drop_table("goods_receipt_notes")

    po_lines_uqs = [uq["name"] for uq in inspector.get_unique_constraints("purchase_order_lines")]
    if "uq_po_lines_org_id" in po_lines_uqs:
        op.drop_constraint("uq_po_lines_org_id", "purchase_order_lines", type_="unique")
