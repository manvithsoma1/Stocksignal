"""add product barcodes, pricing and tax configuration

Revision ID: 0005_product_barcode_pricing
Revises: 0004_data_upload_batches
Create Date: 2026-11-22
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0005_product_barcode_pricing"
down_revision = "0004_data_upload_batches"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)

    # 1. Add pricing, brand, and tax fields to `products`
    existing_prod_cols = [c["name"] for c in inspector.get_columns("products")]
    if "brand" not in existing_prod_cols:
        op.add_column("products", sa.Column("brand", sa.String(120), nullable=True))
    if "base_purchase_price" not in existing_prod_cols:
        op.add_column("products", sa.Column("base_purchase_price", sa.Numeric(12, 3), nullable=False, server_default="0.000"))
    if "base_selling_price" not in existing_prod_cols:
        op.add_column("products", sa.Column("base_selling_price", sa.Numeric(12, 3), nullable=False, server_default="0.000"))
    if "tax_rate_pct" not in existing_prod_cols:
        op.add_column("products", sa.Column("tax_rate_pct", sa.Numeric(5, 2), nullable=False, server_default="0.00"))

    # 2. Add store-specific selling price to `store_products`
    existing_sp_cols = [c["name"] for c in inspector.get_columns("store_products")]
    if "store_selling_price" not in existing_sp_cols:
        op.add_column("store_products", sa.Column("store_selling_price", sa.Numeric(12, 3), nullable=True))

    # 3. Create `product_barcodes` table with tenant-safe composite foreign key
    existing_tables = inspector.get_table_names()
    if "product_barcodes" not in existing_tables:
        op.create_table(
            "product_barcodes",
            sa.Column("id", UUID(as_uuid=True), primary_key=True),
            sa.Column("organization_id", UUID(as_uuid=True), nullable=False),
            sa.Column("product_id", UUID(as_uuid=True), nullable=False),
            sa.Column("barcode", sa.String(100), nullable=False),
            sa.Column("barcode_type", sa.String(20), nullable=False, server_default="EAN13"),
            sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("NOW()"), nullable=False),
            sa.ForeignKeyConstraint(
                ["organization_id", "product_id"],
                ["products.organization_id", "products.id"],
                name="fk_product_barcodes_product",
                ondelete="CASCADE",
            ),
            sa.UniqueConstraint("organization_id", "barcode", name="uq_product_barcodes_org_barcode"),
        )
        op.create_index(
            "ix_product_barcodes_lookup",
            "product_barcodes",
            ["organization_id", "barcode"],
        )
        # Partial unique index: at most one active primary barcode per product
        op.create_index(
            "uq_product_barcodes_one_primary_active",
            "product_barcodes",
            ["organization_id", "product_id"],
            unique=True,
            postgresql_where=sa.text("is_primary = TRUE AND is_active = TRUE"),
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    existing_tables = inspector.get_table_names()

    if "product_barcodes" in existing_tables:
        op.drop_table("product_barcodes")

    existing_sp_cols = [c["name"] for c in inspector.get_columns("store_products")]
    if "store_selling_price" in existing_sp_cols:
        op.drop_column("store_products", "store_selling_price")

    existing_prod_cols = [c["name"] for c in inspector.get_columns("products")]
    if "tax_rate_pct" in existing_prod_cols:
        op.drop_column("products", "tax_rate_pct")
    if "base_selling_price" in existing_prod_cols:
        op.drop_column("products", "base_selling_price")
    if "base_purchase_price" in existing_prod_cols:
        op.drop_column("products", "base_purchase_price")
    if "brand" in existing_prod_cols:
        op.drop_column("products", "brand")

