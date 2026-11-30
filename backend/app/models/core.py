import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, Enum, ForeignKey,
    ForeignKeyConstraint, Index, Integer, JSON, Numeric, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


class MovementType(str, enum.Enum):
    SALE = "SALE"
    RETURN_SELLABLE = "RETURN_SELLABLE"
    RETURN_UNSELLABLE = "RETURN_UNSELLABLE"
    GRN_RECEIPT = "GRN_RECEIPT"
    DAMAGE = "DAMAGE"
    THEFT_OR_LOSS = "THEFT_OR_LOSS"
    ADJUSTMENT_CORRECTION = "ADJUSTMENT_CORRECTION"
    TRANSFER_OUT = "TRANSFER_OUT"
    TRANSFER_IN = "TRANSFER_IN"
    EXPIRY_WRITEOFF = "EXPIRY_WRITEOFF"
    PHYSICAL_COUNT_ADJUSTMENT = "PHYSICAL_COUNT_ADJUSTMENT"
    REVERSAL = "REVERSAL"
    RETURN_TO_SUPPLIER = "RETURN_TO_SUPPLIER"
    RECLASSIFY = "RECLASSIFY"


class BucketType(str, enum.Enum):
    SELLABLE = "SELLABLE"
    QUARANTINED = "QUARANTINED"


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (UniqueConstraint("code", name="uq_organizations_code"),)


class Store(Base):
    __tablename__ = "stores"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False)
    store_code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    payment_qr_data_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_stores_org_id"),
        UniqueConstraint("organization_id", "store_code", name="uq_stores_org_code"),
    )


class Product(Base):
    __tablename__ = "products"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False)
    sku: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(250), nullable=False)
    category: Mapped[str | None] = mapped_column(String(120))
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    unit_of_measure: Mapped[str] = mapped_column(String(30), nullable=False, default="unit")
    base_purchase_price: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    base_selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    tax_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    is_perishable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    barcodes: Mapped[list["ProductBarcode"]] = relationship(
        "ProductBarcode",
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_products_org_id"),
        UniqueConstraint("organization_id", "sku", name="uq_products_org_sku"),
        CheckConstraint("base_purchase_price >= 0", name="ck_products_base_purchase_price_non_neg"),
        CheckConstraint("base_selling_price >= 0", name="ck_products_base_selling_price_non_neg"),
        CheckConstraint("tax_rate_pct >= 0 AND tax_rate_pct <= 100", name="ck_products_tax_rate_pct_range"),
    )


class ProductBarcode(Base):
    __tablename__ = "product_barcodes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    barcode: Mapped[str] = mapped_column(String(100), nullable=False)
    barcode_type: Mapped[str] = mapped_column(String(20), nullable=False, default="EAN13")
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    product: Mapped["Product"] = relationship("Product", back_populates="barcodes")

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["products.organization_id", "products.id"],
            name="fk_product_barcodes_product",
            ondelete="CASCADE",
        ),
        UniqueConstraint("organization_id", "barcode", name="uq_product_barcodes_org_barcode"),
        Index("ix_product_barcodes_lookup", "organization_id", "barcode"),
    )


class StoreProduct(Base):
    __tablename__ = "store_products"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    store_selling_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    reorder_level: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    target_stock_level: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "store_id"], ["stores.organization_id", "stores.id"], name="fk_store_products_store"),
        ForeignKeyConstraint(["organization_id", "product_id"], ["products.organization_id", "products.id"], name="fk_store_products_product"),
        UniqueConstraint("organization_id", "store_id", "product_id", name="uq_store_products_store_product"),
        CheckConstraint("store_selling_price IS NULL OR store_selling_price >= 0", name="ck_store_products_selling_price_non_neg"),
    )


class Batch(Base):
    __tablename__ = "batches"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    batch_code: Mapped[str | None] = mapped_column(String(100))
    expiry_date: Mapped[date | None] = mapped_column(Date)
    received_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "store_id"], ["stores.organization_id", "stores.id"], name="fk_batches_store"),
        ForeignKeyConstraint(["organization_id", "product_id"], ["products.organization_id", "products.id"], name="fk_batches_product"),
        UniqueConstraint("organization_id", "store_id", "product_id", "id", name="uq_batches_org_store_product_id"),
    )


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    batch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    movement_type: Mapped[MovementType] = mapped_column(
        Enum(MovementType, name="movement_type", values_callable=lambda e: [x.value for x in e]),
        nullable=False,
    )
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    source_system: Mapped[str] = mapped_column(String(80), nullable=False)
    external_document_id: Mapped[str | None] = mapped_column(String(160))
    source_line_number: Mapped[str | None] = mapped_column(String(80))
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    reversed_movement_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    postings: Mapped[list["InventoryMovementPosting"]] = relationship(
        "InventoryMovementPosting",
        primaryjoin="InventoryMovement.id == InventoryMovementPosting.movement_id",
        foreign_keys="[InventoryMovementPosting.movement_id]",
        lazy="selectin",
        back_populates="movement",
    )

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "store_id"], ["stores.organization_id", "stores.id"], name="fk_movements_store"),
        ForeignKeyConstraint(["organization_id", "product_id"], ["products.organization_id", "products.id"], name="fk_movements_product"),
        ForeignKeyConstraint(["organization_id", "store_id", "product_id", "batch_id"], ["batches.organization_id", "batches.store_id", "batches.product_id", "batches.id"], name="fk_movements_batch"),
        UniqueConstraint("organization_id", "id", name="uq_movements_org_id"),
        UniqueConstraint("organization_id", "idempotency_key", name="uq_movements_idempotency"),
        # Composite self-referencing foreign key guaranteeing tenant safety:
        ForeignKeyConstraint(
            ["organization_id", "reversed_movement_id"],
            ["inventory_movements.organization_id", "inventory_movements.id"],
            name="fk_movements_reversal_source",
        ),
        # Partial unique index ensuring a movement is reversed at most once:
        Index(
            "uq_movements_reversed_once",
            "reversed_movement_id",
            unique=True,
            postgresql_where=text("reversed_movement_id IS NOT NULL"),
        ),
        # Delta rules:
        CheckConstraint(
            "(CAST(movement_type AS TEXT) = 'RECLASSIFY' AND quantity_delta = 0)"
            " OR (CAST(movement_type AS TEXT) = 'REVERSAL')"
            " OR (CAST(movement_type AS TEXT) NOT IN ('RECLASSIFY', 'REVERSAL') AND quantity_delta <> 0)",
            name="ck_movement_delta_rules",
        ),
        # Reversal reference integrity:
        CheckConstraint(
            "(CAST(movement_type AS TEXT) = 'REVERSAL' AND reversed_movement_id IS NOT NULL AND reversed_movement_id <> id)"
            " OR (CAST(movement_type AS TEXT) <> 'REVERSAL' AND reversed_movement_id IS NULL)",
            name="ck_movement_reversal_reference",
        ),
    )


class InventoryMovementPosting(Base):
    __tablename__ = "inventory_movement_postings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    movement_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    bucket_type: Mapped[BucketType] = mapped_column(
        Enum(BucketType, name="bucket_type", values_callable=lambda e: [x.value for x in e]),
        nullable=False,
    )
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    movement: Mapped["InventoryMovement"] = relationship(
        "InventoryMovement",
        primaryjoin="InventoryMovementPosting.movement_id == InventoryMovement.id",
        foreign_keys="[InventoryMovementPosting.movement_id]",
        back_populates="postings",
    )

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "movement_id"], ["inventory_movements.organization_id", "inventory_movements.id"], name="fk_postings_movement"),
        CheckConstraint("quantity_delta <> 0", name="ck_posting_nonzero_delta"),
        UniqueConstraint("movement_id", "bucket_type", name="uq_posting_movement_bucket"),
    )


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    supplier_code: Mapped[str] = mapped_column(String(60), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    contact_person: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    gstin: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    payment_terms_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    purchase_orders: Mapped[List["PurchaseOrder"]] = relationship("PurchaseOrder", back_populates="supplier")

    __table_args__ = (
        ForeignKeyConstraint(["organization_id"], ["organizations.id"], name="fk_suppliers_organization", ondelete="CASCADE"),
        UniqueConstraint("organization_id", "supplier_code", name="uq_suppliers_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_suppliers_org_id"),
    )


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    supplier_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    po_number: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="DRAFT")  # DRAFT, ISSUED, PARTIALLY_RECEIVED, COMPLETED, CANCELLED
    order_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    expected_delivery_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    subtotal_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    supplier: Mapped["Supplier"] = relationship("Supplier", back_populates="purchase_orders")
    store: Mapped["Store"] = relationship("Store", overlaps="purchase_orders,supplier")
    lines: Mapped[List["PurchaseOrderLine"]] = relationship("PurchaseOrderLine", back_populates="purchase_order", cascade="all, delete-orphan")

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "store_id"], ["stores.organization_id", "stores.id"], name="fk_po_store", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "supplier_id"], ["suppliers.organization_id", "suppliers.id"], name="fk_po_supplier", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "po_number", name="uq_purchase_orders_org_po_num"),
        UniqueConstraint("organization_id", "id", name="uq_purchase_orders_org_id"),
    )


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_lines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    ordered_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    received_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    tax_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    purchase_order: Mapped["PurchaseOrder"] = relationship("PurchaseOrder", back_populates="lines")
    product: Mapped["Product"] = relationship("Product", overlaps="lines,purchase_order")

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "purchase_order_id"], ["purchase_orders.organization_id", "purchase_orders.id"], name="fk_po_lines_po", ondelete="CASCADE"),
        ForeignKeyConstraint(["organization_id", "product_id"], ["products.organization_id", "products.id"], name="fk_po_lines_product", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "id", name="uq_purchase_order_lines_org_id"),
        CheckConstraint("ordered_quantity > 0", name="ck_po_lines_ordered_qty_positive"),
        CheckConstraint("received_quantity >= 0", name="ck_po_lines_received_qty_non_negative"),
        CheckConstraint("unit_cost >= 0", name="ck_po_lines_unit_cost_non_negative"),
        CheckConstraint("tax_rate_pct >= 0 AND tax_rate_pct <= 100", name="ck_po_lines_tax_rate_valid"),
    )


class GoodsReceiptNote(Base):
    __tablename__ = "goods_receipt_notes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    supplier_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    purchase_order_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    grn_number: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="DRAFT")  # DRAFT, RECEIVED, CANCELLED
    received_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    supplier_invoice_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    total_received_units: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    total_rejected_units: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    total_received_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    supplier: Mapped["Supplier"] = relationship("Supplier")
    store: Mapped["Store"] = relationship("Store", overlaps="supplier")
    purchase_order: Mapped[Optional["PurchaseOrder"]] = relationship("PurchaseOrder", overlaps="store,supplier")
    lines: Mapped[List["GoodsReceiptNoteLine"]] = relationship("GoodsReceiptNoteLine", back_populates="grn", cascade="all, delete-orphan")

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "store_id"], ["stores.organization_id", "stores.id"], name="fk_grn_store", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "supplier_id"], ["suppliers.organization_id", "suppliers.id"], name="fk_grn_supplier", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "purchase_order_id"], ["purchase_orders.organization_id", "purchase_orders.id"], name="fk_grn_purchase_order", ondelete="SET NULL"),
        UniqueConstraint("organization_id", "grn_number", name="uq_goods_receipt_notes_org_grn_num"),
        UniqueConstraint("organization_id", "id", name="uq_goods_receipt_notes_org_id"),
    )


class GoodsReceiptNoteLine(Base):
    __tablename__ = "goods_receipt_note_lines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    grn_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    po_line_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    received_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    rejected_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    tax_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    batch_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    expiry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    grn: Mapped["GoodsReceiptNote"] = relationship("GoodsReceiptNote", back_populates="lines")
    product: Mapped["Product"] = relationship("Product", overlaps="lines,grn")
    po_line: Mapped[Optional["PurchaseOrderLine"]] = relationship("PurchaseOrderLine", overlaps="lines,grn,product")

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "grn_id"], ["goods_receipt_notes.organization_id", "goods_receipt_notes.id"], name="fk_grn_lines_grn", ondelete="CASCADE"),
        ForeignKeyConstraint(["organization_id", "product_id"], ["products.organization_id", "products.id"], name="fk_grn_lines_product", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "po_line_id"], ["purchase_order_lines.organization_id", "purchase_order_lines.id"], name="fk_grn_lines_po_line", ondelete="SET NULL"),
        UniqueConstraint("organization_id", "id", name="uq_grn_lines_org_id"),
        CheckConstraint("received_quantity > 0", name="ck_grn_lines_received_qty_positive"),
        CheckConstraint("rejected_quantity >= 0", name="ck_grn_lines_rejected_qty_non_negative"),
        CheckConstraint("unit_cost >= 0", name="ck_grn_lines_unit_cost_non_negative"),
        CheckConstraint("tax_rate_pct >= 0 AND tax_rate_pct <= 100", name="ck_grn_lines_tax_rate_valid"),
    )


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    invoice_number: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="COMPLETED")  # COMPLETED, VOIDED, REFUNDED
    sale_datetime: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(50), nullable=False, default="CASH")  # CASH, UPI, CARD, SPLIT
    customer_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    customer_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    cashier_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    subtotal_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    amount_paid: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    change_returned: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    store: Mapped["Store"] = relationship("Store")
    lines: Mapped[List["InvoiceLine"]] = relationship("InvoiceLine", back_populates="invoice", cascade="all, delete-orphan")

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "store_id"], ["stores.organization_id", "stores.id"], name="fk_invoices_store", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "invoice_number", name="uq_invoices_org_invoice_num"),
        UniqueConstraint("organization_id", "id", name="uq_invoices_org_id"),
    )


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    tax_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    line_subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    barcode_scanned: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    invoice: Mapped["Invoice"] = relationship("Invoice", back_populates="lines")
    product: Mapped["Product"] = relationship("Product", overlaps="invoice,lines")

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "invoice_id"], ["invoices.organization_id", "invoices.id"], name="fk_invoice_lines_invoice", ondelete="CASCADE"),
        ForeignKeyConstraint(["organization_id", "product_id"], ["products.organization_id", "products.id"], name="fk_invoice_lines_product", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "id", name="uq_invoice_lines_org_id"),
        CheckConstraint("quantity > 0", name="ck_invoice_lines_qty_positive"),
        CheckConstraint("unit_price >= 0", name="ck_invoice_lines_unit_price_non_neg"),
        CheckConstraint("tax_rate_pct >= 0 AND tax_rate_pct <= 100", name="ck_invoice_lines_tax_rate_valid"),
    )


class ReturnOrder(Base):
    __tablename__ = "return_orders"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    original_invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    return_number: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="COMPLETED")  # COMPLETED, DRAFT
    return_datetime: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    refund_method: Mapped[str] = mapped_column(String(50), nullable=False, default="CASH")  # CASH, ORIGINAL_PAYMENT, STORE_CREDIT, UPI, CARD
    total_refund_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    reason: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    processed_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    store: Mapped["Store"] = relationship("Store")
    original_invoice: Mapped["Invoice"] = relationship("Invoice", overlaps="store")
    lines: Mapped[List["ReturnOrderLine"]] = relationship("ReturnOrderLine", back_populates="return_order", cascade="all, delete-orphan")

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "store_id"], ["stores.organization_id", "stores.id"], name="fk_return_orders_store", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "original_invoice_id"], ["invoices.organization_id", "invoices.id"], name="fk_return_orders_invoice", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "return_number", name="uq_return_orders_org_ret_num"),
        UniqueConstraint("organization_id", "id", name="uq_return_orders_org_id"),
    )


class ReturnOrderLine(Base):
    __tablename__ = "return_order_lines"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    return_order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    original_invoice_line_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    refund_unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    tax_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    tax_refund_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0.000"))
    line_refund_total: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    condition: Mapped[str] = mapped_column(String(30), nullable=False, default="SELLABLE")  # SELLABLE, DAMAGED_UNSELLABLE
    reason: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    return_order: Mapped["ReturnOrder"] = relationship("ReturnOrder", back_populates="lines")
    original_invoice_line: Mapped["InvoiceLine"] = relationship("InvoiceLine", overlaps="lines,return_order")
    product: Mapped["Product"] = relationship("Product", overlaps="lines,return_order,original_invoice_line")

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "return_order_id"], ["return_orders.organization_id", "return_orders.id"], name="fk_return_lines_return_order", ondelete="CASCADE"),
        ForeignKeyConstraint(["organization_id", "original_invoice_line_id"], ["invoice_lines.organization_id", "invoice_lines.id"], name="fk_return_lines_invoice_line", ondelete="RESTRICT"),
        ForeignKeyConstraint(["organization_id", "product_id"], ["products.organization_id", "products.id"], name="fk_return_lines_product", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "id", name="uq_return_lines_org_id"),
        CheckConstraint("quantity > 0", name="ck_return_lines_qty_positive"),
        CheckConstraint("refund_unit_price >= 0", name="ck_return_lines_refund_price_non_neg"),
        CheckConstraint("condition IN ('SELLABLE', 'DAMAGED_UNSELLABLE')", name="ck_return_lines_condition_valid"),
    )


class StockCountSession(Base):
    __tablename__ = "stock_count_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    session_code: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="OPEN")  # OPEN, COUNTED, REVIEWED, COMMITTED, CANCELLED
    counted_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    approved_by: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    store: Mapped["Store"] = relationship("Store")
    items: Mapped[List["StockCountItem"]] = relationship("StockCountItem", back_populates="session", cascade="all, delete-orphan")

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "store_id"], ["stores.organization_id", "stores.id"], name="fk_stock_count_sessions_store", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "session_code", name="uq_stock_count_sessions_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_stock_count_sessions_org_id"),
    )


class StockCountItem(Base):
    __tablename__ = "stock_count_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    system_sellable: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    system_quarantined: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    counted_sellable: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    counted_quarantined: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    variance_sellable: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    variance_quarantined: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0.000"))
    discrepancy_class: Mapped[str] = mapped_column(String(50), nullable=False, default="NONE")  # NONE, SHRINKAGE, SURPLUS, MISCLASSIFICATION, GHOST_STOCK_PHANTOM
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    session: Mapped["StockCountSession"] = relationship("StockCountSession", back_populates="items")
    product: Mapped["Product"] = relationship("Product", overlaps="items,session")

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "session_id"], ["stock_count_sessions.organization_id", "stock_count_sessions.id"], name="fk_stock_count_items_session", ondelete="CASCADE"),
        ForeignKeyConstraint(["organization_id", "product_id"], ["products.organization_id", "products.id"], name="fk_stock_count_items_product", ondelete="RESTRICT"),
        UniqueConstraint("organization_id", "id", name="uq_stock_count_items_org_id"),
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    store_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    email: Mapped[str] = mapped_column(String(200), nullable=False)
    username: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    role: Mapped[str] = mapped_column(String(50), nullable=False, default="CASHIER")  # CASHIER, STORE_MANAGER, RETAILER_ADMIN, SUPER_ADMIN, INVENTORY_EXECUTIVE, PROCUREMENT_EXECUTIVE, SUPERVISOR
    custom_permissions: Mapped[Optional[list]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    failed_login_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    password_changed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    organization: Mapped["Organization"] = relationship("Organization")
    store: Mapped[Optional["Store"]] = relationship("Store", overlaps="organization")

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "store_id"], ["stores.organization_id", "stores.id"], name="fk_users_store", ondelete="SET NULL"),
        UniqueConstraint("organization_id", "email", name="uq_users_org_email"),
        UniqueConstraint("organization_id", "id", name="uq_users_org_id"),
    )


class SaaSSubscription(Base):
    __tablename__ = "saas_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    plan_name: Mapped[str] = mapped_column(String(50), nullable=False, default="GROWTH")  # STARTER, GROWTH, ENTERPRISE
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    max_stores: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    max_users: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    monthly_cost_inr: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False, default=7999.00)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cost_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cost_update_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    billing_qr_data_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    organization: Mapped["Organization"] = relationship("Organization")

    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_saas_subscriptions_org_id"),
    )


class PlatformAuditLog(Base):
    __tablename__ = "platform_audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    actor_name: Mapped[str] = mapped_column(String(150), nullable=False, default="System")
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_platform_audit_logs_org_id"),
    )


class UserStoreAssignment(Base):
    __tablename__ = "user_store_assignments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"], name="fk_usa_user", ondelete="CASCADE"),
        ForeignKeyConstraint(["organization_id", "store_id"], ["stores.organization_id", "stores.id"], name="fk_usa_store", ondelete="CASCADE"),
        UniqueConstraint("organization_id", "user_id", "store_id", name="uq_user_store_assignments"),
    )


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_reason: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"], name="fk_user_sessions_user", ondelete="CASCADE"),
        Index("ix_user_sessions_user_active", "user_id", "revoked_at", "expires_at"),
    )


class LoginHistory(Base):
    __tablename__ = "login_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    email_attempted: Mapped[str] = mapped_column(String(200), nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    failure_reason: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "user_id"], ["users.organization_id", "users.id"], name="fk_pwd_reset_user", ondelete="CASCADE"),
        UniqueConstraint("token_hash", name="uq_pwd_reset_token_hash"),
    )
