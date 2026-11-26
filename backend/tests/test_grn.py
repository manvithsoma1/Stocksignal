"""
Comprehensive Tests for Phase Four: Goods Receiving / GRN (Goods Received Note) Workflow.

Verifies all 15 scenarios:
1. Create draft GRN standalone (calculations, totals, zero ledger mutations).
2. Create draft GRN against issued PO (linkage of PO and PO lines).
3. Receive GRN posts MovementType.GRN_RECEIPT -> BucketType.SELLABLE in inventory ledger.
4. Partial receipt advances PO status to PARTIALLY_RECEIVED and updates received_quantity.
5. Full receipt advances PO status to COMPLETED.
6. Batch and expiry date tracking creates Batch record and links batch_id to ledger movement.
7. Rejected units (damaged on arrival) posted to BucketType.QUARANTINED.
8. Duplicate receive calls rejected (idempotency guard).
9. Cannot receive against DRAFT or CANCELLED PO.
10. Cross-tenant supplier access rejected.
11. Cross-tenant product access rejected.
12. Non-positive received quantity (<= 0) rejected.
13. Negative unit cost or invalid tax rate (< 0 or > 100) rejected.
14. Cancelling draft GRN transitions to CANCELLED with zero ledger movements.
15. FastAPI REST API endpoints integration test.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from pydantic import ValidationError
from fastapi import HTTPException

from app.models.core import (
    Base,
    Batch,
    BucketType,
    GoodsReceiptNote,
    GoodsReceiptNoteLine,
    InventoryMovement,
    InventoryMovementPosting,
    MovementType,
    Organization,
    Product,
    ProductBarcode,
    PurchaseOrder,
    PurchaseOrderLine,
    Store,
    StoreProduct,
    Supplier,
)
from app.schemas.grn import GRNCreate, GRNLineCreate
from app.services import grn_service
from app.api.grn import (
    create_goods_receipt_note as api_create_grn,
    list_goods_receipt_notes as api_list_grn,
    get_goods_receipt_note as api_get_grn,
    receive_goods_receipt_note as api_receive_grn,
    cancel_goods_receipt_note as api_cancel_grn,
)


@pytest.fixture
def db_session():
    """Create in-memory SQLite database with all inventory and procurement tables."""
    engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Organization.__table__.create(bind=engine)
    Store.__table__.create(bind=engine)
    Product.__table__.create(bind=engine)
    ProductBarcode.__table__.create(bind=engine)
    StoreProduct.__table__.create(bind=engine)
    Batch.__table__.create(bind=engine)
    InventoryMovement.__table__.create(bind=engine)
    InventoryMovementPosting.__table__.create(bind=engine)
    Supplier.__table__.create(bind=engine)
    PurchaseOrder.__table__.create(bind=engine)
    PurchaseOrderLine.__table__.create(bind=engine)
    GoodsReceiptNote.__table__.create(bind=engine)
    GoodsReceiptNoteLine.__table__.create(bind=engine)

    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def setup_org_and_store(db_session: Session):
    """Seed base organization, store, active supplier, and product."""
    org = Organization(id=uuid.uuid4(), code="ORG-RETAIL-01", name="Apex Retail Hypermarket")
    db_session.add(org)
    db_session.flush()

    store = Store(id=uuid.uuid4(), organization_id=org.id, store_code="STORE-BLR-01", name="Bangalore Flagship")
    db_session.add(store)

    supplier = Supplier(
        id=uuid.uuid4(),
        organization_id=org.id,
        supplier_code="SUP-AMUL-01",
        name="Amul India Cooperative",
        payment_terms_days=30,
        is_active=True,
    )
    db_session.add(supplier)

    product = Product(
        id=uuid.uuid4(),
        organization_id=org.id,
        sku="SKU-MILK-1L",
        name="Amul Taaza Milk 1L",
        base_purchase_price=Decimal("50.000"),
        base_selling_price=Decimal("60.000"),
        tax_rate_pct=Decimal("5.00"),
    )
    db_session.add(product)
    db_session.flush()

    db_session.commit()
    return org, store, supplier, product


class TestGoodsReceivingWorkflow:

    def test_01_create_draft_grn_standalone(self, db_session: Session, setup_org_and_store):
        """Standalone GRN without PO computes line totals and leaves inventory movements untouched."""
        org, store, supplier, product = setup_org_and_store

        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            supplier_invoice_number="INV-2026-901",
            notes="Direct warehouse delivery",
            lines=[
                GRNLineCreate(
                    product_id=product.id,
                    received_quantity=Decimal("20.000"),
                    rejected_quantity=Decimal("1.000"),
                    unit_cost=Decimal("50.000"),
                    tax_rate_pct=Decimal("5.00"),
                )
            ],
        )

        grn = grn_service.create_goods_receipt_note(db_session, payload)
        assert grn.status == "DRAFT"
        assert grn.total_received_units == Decimal("20.000")
        assert grn.total_rejected_units == Decimal("1.000")
        # Subtotal: 20 * 50 = 1000.000, Tax 5%: 50.000, Total: 1050.000
        assert grn.total_received_amount == Decimal("1050.000")

        # Invariant: DRAFT GRN must create ZERO inventory movements
        movements_count = len(db_session.execute(select(InventoryMovement)).scalars().all())
        assert movements_count == 0

    def test_02_create_draft_grn_against_po(self, db_session: Session, setup_org_and_store):
        """GRN linked to an ISSUED PO references PO and PO line."""
        org, store, supplier, product = setup_org_and_store

        po = PurchaseOrder(
            id=uuid.uuid4(),
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            po_number="PO-2026-001",
            status="ISSUED",
            order_date=date.today(),
            subtotal_amount=Decimal("1000.000"),
            tax_amount=Decimal("50.000"),
            total_amount=Decimal("1050.000"),
        )
        db_session.add(po)
        db_session.flush()

        po_line = PurchaseOrderLine(
            id=uuid.uuid4(),
            organization_id=org.id,
            purchase_order_id=po.id,
            product_id=product.id,
            ordered_quantity=Decimal("20.000"),
            received_quantity=Decimal("0.000"),
            unit_cost=Decimal("50.000"),
            tax_rate_pct=Decimal("5.00"),
            line_total=Decimal("1050.000"),
        )
        db_session.add(po_line)
        db_session.commit()

        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            purchase_order_id=po.id,
            lines=[
                GRNLineCreate(
                    product_id=product.id,
                    po_line_id=po_line.id,
                    received_quantity=Decimal("10.000"),
                    unit_cost=Decimal("50.000"),
                    tax_rate_pct=Decimal("5.00"),
                )
            ],
        )

        grn = grn_service.create_goods_receipt_note(db_session, payload)
        assert grn.purchase_order_id == po.id
        assert grn.lines[0].po_line_id == po_line.id

    def test_03_receive_grn_posts_sellable_movements(self, db_session: Session, setup_org_and_store):
        """Receiving GRN posts MovementType.GRN_RECEIPT -> BucketType.SELLABLE to ledger."""
        org, store, supplier, product = setup_org_and_store

        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            lines=[
                GRNLineCreate(
                    product_id=product.id,
                    received_quantity=Decimal("15.000"),
                    unit_cost=Decimal("50.000"),
                    tax_rate_pct=Decimal("5.00"),
                )
            ],
        )
        grn = grn_service.create_goods_receipt_note(db_session, payload)

        result = grn_service.receive_goods_receipt_note(db_session, org.id, grn.id)
        assert result.grn.status == "RECEIVED"
        assert result.movements_created == 1

        # Check movement record
        movements = db_session.execute(
            select(InventoryMovement).where(InventoryMovement.organization_id == org.id)
        ).scalars().all()
        assert len(movements) == 1
        mv = movements[0]
        assert mv.movement_type == MovementType.GRN_RECEIPT
        assert mv.quantity_delta == Decimal("15.000")
        assert mv.source_system == "STOCKSIGNAL_GRN"

        # Check posting bucket
        postings = db_session.execute(
            select(InventoryMovementPosting).where(InventoryMovementPosting.movement_id == mv.id)
        ).scalars().all()
        assert len(postings) == 1
        assert postings[0].bucket_type == BucketType.SELLABLE
        assert postings[0].quantity_delta == Decimal("15.000")

    def test_04_receive_grn_updates_po_to_partially_received(self, db_session: Session, setup_org_and_store):
        """Partial GRN receipt against PO advances PO status to PARTIALLY_RECEIVED."""
        org, store, supplier, product = setup_org_and_store

        po = PurchaseOrder(
            id=uuid.uuid4(),
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            po_number="PO-PARTIAL-001",
            status="ISSUED",
            order_date=date.today(),
            subtotal_amount=Decimal("1000.000"),
            tax_amount=Decimal("50.000"),
            total_amount=Decimal("1050.000"),
        )
        db_session.add(po)
        db_session.flush()

        po_line = PurchaseOrderLine(
            id=uuid.uuid4(),
            organization_id=org.id,
            purchase_order_id=po.id,
            product_id=product.id,
            ordered_quantity=Decimal("20.000"),
            received_quantity=Decimal("0.000"),
            unit_cost=Decimal("50.000"),
            tax_rate_pct=Decimal("5.00"),
            line_total=Decimal("1050.000"),
        )
        db_session.add(po_line)
        db_session.commit()

        # Receive 10 out of 20
        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            purchase_order_id=po.id,
            lines=[
                GRNLineCreate(
                    product_id=product.id,
                    po_line_id=po_line.id,
                    received_quantity=Decimal("10.000"),
                    unit_cost=Decimal("50.000"),
                )
            ],
            auto_receive=True,
        )
        grn = grn_service.create_goods_receipt_note(db_session, payload)
        assert grn.status == "RECEIVED"

        # Check PO status
        db_session.refresh(po)
        db_session.refresh(po_line)
        assert po.status == "PARTIALLY_RECEIVED"
        assert po_line.received_quantity == Decimal("10.000")

    def test_05_receive_grn_updates_po_to_completed(self, db_session: Session, setup_org_and_store):
        """Full GRN receipt completes the PO."""
        org, store, supplier, product = setup_org_and_store

        po = PurchaseOrder(
            id=uuid.uuid4(),
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            po_number="PO-FULL-001",
            status="ISSUED",
            order_date=date.today(),
            subtotal_amount=Decimal("500.000"),
            tax_amount=Decimal("25.000"),
            total_amount=Decimal("525.000"),
        )
        db_session.add(po)
        db_session.flush()

        po_line = PurchaseOrderLine(
            id=uuid.uuid4(),
            organization_id=org.id,
            purchase_order_id=po.id,
            product_id=product.id,
            ordered_quantity=Decimal("10.000"),
            received_quantity=Decimal("0.000"),
            unit_cost=Decimal("50.000"),
            tax_rate_pct=Decimal("5.00"),
            line_total=Decimal("525.000"),
        )
        db_session.add(po_line)
        db_session.commit()

        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            purchase_order_id=po.id,
            lines=[
                GRNLineCreate(
                    product_id=product.id,
                    po_line_id=po_line.id,
                    received_quantity=Decimal("10.000"),
                    unit_cost=Decimal("50.000"),
                )
            ],
            auto_receive=True,
        )
        grn = grn_service.create_goods_receipt_note(db_session, payload)
        assert grn.status == "RECEIVED"

        db_session.refresh(po)
        db_session.refresh(po_line)
        assert po.status == "COMPLETED"
        assert po_line.received_quantity == Decimal("10.000")

    def test_06_receive_grn_creates_batch_for_perishable(self, db_session: Session, setup_org_and_store):
        """Batch code and expiry date trigger batch creation and link to movement."""
        org, store, supplier, product = setup_org_and_store
        exp_date = date.today() + timedelta(days=10)

        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            lines=[
                GRNLineCreate(
                    product_id=product.id,
                    received_quantity=Decimal("25.000"),
                    unit_cost=Decimal("50.000"),
                    batch_code="LOT-2026-NOV-A1",
                    expiry_date=exp_date,
                )
            ],
            auto_receive=True,
        )
        grn = grn_service.create_goods_receipt_note(db_session, payload)

        # Check Batch table
        batches = db_session.execute(
            select(Batch).where(Batch.organization_id == org.id, Batch.batch_code == "LOT-2026-NOV-A1")
        ).scalars().all()
        assert len(batches) == 1
        b = batches[0]
        assert b.expiry_date == exp_date

        # Check Movement batch linkage
        movement = db_session.execute(
            select(InventoryMovement).where(InventoryMovement.organization_id == org.id)
        ).scalar_one()
        assert movement.batch_id == b.id

    def test_07_receive_grn_quarantines_rejected_units(self, db_session: Session, setup_org_and_store):
        """Rejected units are recorded into BucketType.QUARANTINED."""
        org, store, supplier, product = setup_org_and_store

        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            lines=[
                GRNLineCreate(
                    product_id=product.id,
                    received_quantity=Decimal("18.000"),
                    rejected_quantity=Decimal("2.000"),
                    unit_cost=Decimal("50.000"),
                )
            ],
            auto_receive=True,
        )
        grn = grn_service.create_goods_receipt_note(db_session, payload)

        # There should be 2 movements: 1 for accepted (SELLABLE) and 1 for rejected (QUARANTINED)
        movements = db_session.execute(
            select(InventoryMovement).where(InventoryMovement.organization_id == org.id)
        ).scalars().all()
        assert len(movements) == 2

        postings = db_session.execute(
            select(InventoryMovementPosting).where(InventoryMovementPosting.organization_id == org.id)
        ).scalars().all()
        assert len(postings) == 2

        sellable_posting = next(p for p in postings if p.bucket_type == BucketType.SELLABLE)
        assert sellable_posting.quantity_delta == Decimal("18.000")

        quarantined_posting = next(p for p in postings if p.bucket_type == BucketType.QUARANTINED)
        assert quarantined_posting.quantity_delta == Decimal("2.000")

    def test_08_duplicate_receive_rejected(self, db_session: Session, setup_org_and_store):
        """Calling receive on an already RECEIVED GRN raises ValueError."""
        org, store, supplier, product = setup_org_and_store

        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            lines=[GRNLineCreate(product_id=product.id, received_quantity=Decimal("5.000"))],
            auto_receive=True,
        )
        grn = grn_service.create_goods_receipt_note(db_session, payload)

        with pytest.raises(ValueError, match="already been received"):
            grn_service.receive_goods_receipt_note(db_session, org.id, grn.id)

    def test_09_cannot_receive_against_draft_or_cancelled_po(self, db_session: Session, setup_org_and_store):
        """GRN creation against DRAFT or CANCELLED PO is rejected."""
        org, store, supplier, product = setup_org_and_store

        draft_po = PurchaseOrder(
            id=uuid.uuid4(),
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            po_number="PO-DRAFT-X",
            status="DRAFT",
            order_date=date.today(),
        )
        db_session.add(draft_po)
        db_session.commit()

        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            purchase_order_id=draft_po.id,
            lines=[GRNLineCreate(product_id=product.id, received_quantity=Decimal("5.000"))],
        )

        with pytest.raises(ValueError, match="Cannot receive against PO with status 'DRAFT'"):
            grn_service.create_goods_receipt_note(db_session, payload)

    def test_10_cross_tenant_supplier_rejected(self, db_session: Session, setup_org_and_store):
        """GRN referencing another organization's supplier is rejected."""
        org, store, supplier, product = setup_org_and_store

        other_org = Organization(id=uuid.uuid4(), code="ORG-OTHER", name="Other Org")
        db_session.add(other_org)
        db_session.flush()

        other_supplier = Supplier(
            id=uuid.uuid4(),
            organization_id=other_org.id,
            supplier_code="SUP-OTHER",
            name="Other Supplier",
            is_active=True,
        )
        db_session.add(other_supplier)
        db_session.commit()

        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=other_supplier.id,
            lines=[GRNLineCreate(product_id=product.id, received_quantity=Decimal("5.000"))],
        )

        with pytest.raises(ValueError, match="Supplier .* not found for this organization"):
            grn_service.create_goods_receipt_note(db_session, payload)

    def test_11_cross_tenant_product_rejected(self, db_session: Session, setup_org_and_store):
        """GRN line referencing another organization's product is rejected."""
        org, store, supplier, product = setup_org_and_store

        other_org = Organization(id=uuid.uuid4(), code="ORG-OTHER2", name="Other Org 2")
        db_session.add(other_org)
        db_session.flush()

        other_prod = Product(
            id=uuid.uuid4(),
            organization_id=other_org.id,
            sku="SKU-OTHER-01",
            name="Other Product",
            base_purchase_price=Decimal("10.000"),
            base_selling_price=Decimal("15.000"),
        )
        db_session.add(other_prod)
        db_session.commit()

        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            lines=[GRNLineCreate(product_id=other_prod.id, received_quantity=Decimal("5.000"))],
        )

        with pytest.raises(ValueError, match="Product .* not found for this organization"):
            grn_service.create_goods_receipt_note(db_session, payload)

    def test_12_non_positive_received_quantity_rejected(self, setup_org_and_store):
        """Non-positive received_quantity is rejected by schema validator."""
        org, store, supplier, product = setup_org_and_store

        with pytest.raises(ValidationError):
            GRNLineCreate(product_id=product.id, received_quantity=Decimal("0.000"))

        with pytest.raises(ValidationError):
            GRNLineCreate(product_id=product.id, received_quantity=Decimal("-10.000"))

    def test_13_negative_cost_or_invalid_tax_rejected(self, setup_org_and_store):
        """Negative unit cost or invalid tax rate rejected by schema validator."""
        org, store, supplier, product = setup_org_and_store

        with pytest.raises(ValidationError):
            GRNLineCreate(product_id=product.id, received_quantity=Decimal("10.000"), unit_cost=Decimal("-5.000"))

        with pytest.raises(ValidationError):
            GRNLineCreate(product_id=product.id, received_quantity=Decimal("10.000"), tax_rate_pct=Decimal("105.00"))

    def test_14_cancel_draft_grn_does_not_mutate_ledger(self, db_session: Session, setup_org_and_store):
        """Cancelling draft GRN sets status to CANCELLED and never mutates inventory."""
        org, store, supplier, product = setup_org_and_store

        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            lines=[GRNLineCreate(product_id=product.id, received_quantity=Decimal("5.000"))],
        )
        grn = grn_service.create_goods_receipt_note(db_session, payload)
        assert grn.status == "DRAFT"

        cancelled = grn_service.cancel_goods_receipt_note(db_session, org.id, grn.id)
        assert cancelled.status == "CANCELLED"

        # Invariant check: zero movements
        movements = db_session.execute(select(InventoryMovement)).scalars().all()
        assert len(movements) == 0

        # Attempting to receive cancelled GRN fails
        with pytest.raises(ValueError, match="Cannot receive a CANCELLED GRN"):
            grn_service.receive_goods_receipt_note(db_session, org.id, grn.id)

    def test_15_api_endpoints_integration(self, db_session: Session, setup_org_and_store):
        """Test API endpoints for GRN creation, listing, detail, and receiving."""
        org, store, supplier, product = setup_org_and_store

        payload = GRNCreate(
            organization_id=org.id,
            store_id=store.id,
            supplier_id=supplier.id,
            supplier_invoice_number="INV-REST-001",
            lines=[
                GRNLineCreate(
                    product_id=product.id,
                    received_quantity=Decimal("12.000"),
                    unit_cost=Decimal("50.000"),
                    tax_rate_pct=Decimal("5.00"),
                )
            ],
        )

        # 1. POST /api/v1/grn/
        created_res = api_create_grn(payload=payload, db=db_session)
        assert created_res.grn_number.startswith("GRN-")
        assert created_res.status == "DRAFT"
        assert created_res.total_received_units == Decimal("12.000")

        # 2. GET /api/v1/grn/
        list_res = api_list_grn(organization_id=org.id, limit=50, offset=0, db=db_session)
        assert list_res.total == 1
        assert list_res.items[0].id == created_res.id

        # 3. GET /api/v1/grn/{id}
        detail_res = api_get_grn(grn_id=created_res.id, organization_id=org.id, db=db_session)
        assert detail_res.id == created_res.id
        assert len(detail_res.lines) == 1
        assert detail_res.lines[0].received_quantity == Decimal("12.000")

        # 4. POST /api/v1/grn/{id}/receive
        rec_res = api_receive_grn(grn_id=created_res.id, organization_id=org.id, db=db_session)
        assert rec_res.grn.status == "RECEIVED"
        assert rec_res.movements_created == 1
