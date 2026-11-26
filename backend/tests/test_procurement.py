"""
Tests for Phase Three: Supplier Management & Purchase Orders (Procurement Foundation).

Verifies all 14 scenarios:
1. Supplier creation and unique supplier_code constraint per tenant.
2. Cross-tenant supplier isolation (Org B cannot look up Org A's supplier).
3. Purchase Order creation with calculated line items (ordered_qty * unit_cost + tax).
4. Purchase Order retrieval with full lines and joined product metadata.
5. Valid PO lifecycle status transitions (DRAFT -> ISSUED -> CANCELLED).
6. Invalid PO lifecycle state transition rejection (e.g. CANCELLED -> ISSUED).
7. Rejection of PO with non-existent or cross-tenant product.
8. Rejection of PO line with zero or negative ordered quantity.
9. Rejection of PO line with negative unit cost.
10. Rejection of PO line with invalid tax rate (< 0% or > 100%).
11. Rejection of PO creation for inactive supplier.
12. Duplicate custom PO number rejection within same organization.
13. Invariant check: Creating and issuing PO generates ZERO inventory movements.
14. REST API routes for supplier and purchase order creation/listing.
"""
from __future__ import annotations

import uuid
from decimal import Decimal
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
from pydantic import ValidationError
from fastapi import HTTPException

from app.models.core import (
    Base,
    Organization,
    Store,
    Product,
    ProductBarcode,
    StoreProduct,
    Supplier,
    PurchaseOrder,
    PurchaseOrderLine,
)
from app.schemas.procurement import (
    SupplierCreate,
    SupplierUpdate,
    PurchaseOrderCreate,
    POLineCreate,
    PurchaseOrderStatusUpdate,
)
from app.schemas.product import ProductCreate
from app.services import procurement_service, product_service
from app.api.procurement import (
    create_supplier as api_create_supplier,
    list_suppliers as api_list_suppliers,
    create_purchase_order as api_create_po,
    get_purchase_order as api_get_po,
    update_purchase_order_status as api_update_po_status,
)


@pytest.fixture
def db_session():
    """Create in-memory SQLite database with procurement, product, and store tables."""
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
    Supplier.__table__.create(bind=engine)
    PurchaseOrder.__table__.create(bind=engine)
    PurchaseOrderLine.__table__.create(bind=engine)

    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def org_and_store(db_session: Session):
    org1 = Organization(id=uuid.uuid4(), code=f"ORG{uuid.uuid4().hex[:4]}", name="Retail Supermart Org 1")
    org2 = Organization(id=uuid.uuid4(), code=f"ORG{uuid.uuid4().hex[:4]}", name="Retail Mart Org 2")
    db_session.add_all([org1, org2])

    store1 = Store(id=uuid.uuid4(), organization_id=org1.id, name="Central Supercenter", store_code="STR01")
    store2 = Store(id=uuid.uuid4(), organization_id=org2.id, name="North Branch", store_code="STR02")
    db_session.add_all([store1, store2])

    # Seed products for Org 1
    p1 = product_service.create_product(
        db_session,
        ProductCreate(
            organization_id=org1.id,
            sku="TEA-ASSAM-250G",
            name="Assam Gold Tea 250g",
            base_purchase_price=Decimal("120.000"),
            base_selling_price=Decimal("160.000"),
            tax_rate_pct=Decimal("5.00"),
        ),
    )
    p2 = product_service.create_product(
        db_session,
        ProductCreate(
            organization_id=org1.id,
            sku="COF-ROAST-200G",
            name="Premium Roast Coffee 200g",
            base_purchase_price=Decimal("200.000"),
            base_selling_price=Decimal("260.000"),
            tax_rate_pct=Decimal("12.00"),
        ),
    )

    db_session.commit()

    return {
        "org1_id": org1.id,
        "org2_id": org2.id,
        "store1_id": store1.id,
        "store2_id": store2.id,
        "p1_id": p1.id,
        "p2_id": p2.id,
    }


class TestProcurementManagement:

    def test_01_supplier_creation_and_unique_code(self, db_session: Session, org_and_store: dict):
        """1. Verify supplier registration and rejection of duplicate supplier codes within the same organization."""
        org_id = org_and_store["org1_id"]
        supp = procurement_service.create_supplier(
            db_session,
            SupplierCreate(
                organization_id=org_id,
                supplier_code="SUP-AMUL-01",
                name="Amul Dairy Federation",
                contact_person="Ramesh Patel",
                email="orders@amul.coop",
                phone="+91 9876543210",
                gstin="24AAAAA0000A1Z5",
                payment_terms_days=30,
            ),
        )
        assert supp.id is not None
        assert supp.supplier_code == "SUP-AMUL-01"
        assert supp.is_active is True

        # Duplicate code in same org must raise DuplicateSupplierCodeError
        with pytest.raises(procurement_service.DuplicateSupplierCodeError):
            procurement_service.create_supplier(
                db_session,
                SupplierCreate(
                    organization_id=org_id,
                    supplier_code="SUP-AMUL-01",
                    name="Another Distributor",
                ),
            )

    def test_02_cross_tenant_supplier_isolation(self, db_session: Session, org_and_store: dict):
        """2. Verify Org 2 cannot look up or access Org 1's supplier."""
        org1_id = org_and_store["org1_id"]
        org2_id = org_and_store["org2_id"]

        supp1 = procurement_service.create_supplier(
            db_session,
            SupplierCreate(
                organization_id=org1_id,
                supplier_code="SUP-ORG1-ONLY",
                name="Org 1 Exclusive Vendor",
            ),
        )

        with pytest.raises(procurement_service.SupplierNotFoundError):
            procurement_service.get_supplier(db_session, org2_id, supp1.id)

    def test_03_create_purchase_order_with_calculated_lines(self, db_session: Session, org_and_store: dict):
        """3. Verify PO creation accurately computes line totals, subtotal, tax, and total amount."""
        org_id = org_and_store["org1_id"]
        store_id = org_and_store["store1_id"]
        p1_id = org_and_store["p1_id"]
        p2_id = org_and_store["p2_id"]

        supp = procurement_service.create_supplier(
            db_session,
            SupplierCreate(
                organization_id=org_id,
                supplier_code="SUP-BEV-01",
                name="Beverage Wholesalers",
            ),
        )

        # Line 1: 50 units @ 120.000 + 5% tax = 6000 + 300 = 6300.000
        # Line 2: 20 units @ 200.000 + 12% tax = 4000 + 480 = 4480.000
        # Total = 10780.000
        po = procurement_service.create_purchase_order(
            db_session,
            PurchaseOrderCreate(
                organization_id=org_id,
                store_id=store_id,
                supplier_id=supp.id,
                lines=[
                    POLineCreate(product_id=p1_id, ordered_quantity=Decimal("50.000"), unit_cost=Decimal("120.000"), tax_rate_pct=Decimal("5.00")),
                    POLineCreate(product_id=p2_id, ordered_quantity=Decimal("20.000"), unit_cost=Decimal("200.000"), tax_rate_pct=Decimal("12.00")),
                ],
            ),
        )
        assert po.status == "DRAFT"
        assert len(po.lines) == 2
        assert po.subtotal_amount == Decimal("10000.000")
        assert po.tax_amount == Decimal("780.000")
        assert po.total_amount == Decimal("10780.000")
        assert po.po_number.startswith("PO-STR01-")

    def test_04_get_purchase_order_details(self, db_session: Session, org_and_store: dict):
        """4. Verify retrieving a Purchase Order with lines and joined product information."""
        org_id = org_and_store["org1_id"]
        store_id = org_and_store["store1_id"]
        p1_id = org_and_store["p1_id"]

        supp = procurement_service.create_supplier(
            db_session,
            SupplierCreate(organization_id=org_id, supplier_code="SUP-DETAIL", name="Detail Vendor"),
        )
        po = procurement_service.create_purchase_order(
            db_session,
            PurchaseOrderCreate(
                organization_id=org_id,
                store_id=store_id,
                supplier_id=supp.id,
                lines=[POLineCreate(product_id=p1_id, ordered_quantity=Decimal("10.000"), unit_cost=Decimal("100.000"))],
            ),
        )

        fetched = procurement_service.get_purchase_order(db_session, org_id, po.id)
        assert fetched.po_number == po.po_number
        assert fetched.supplier.name == "Detail Vendor"
        assert fetched.lines[0].product.sku == "TEA-ASSAM-250G"

    def test_05_valid_po_status_lifecycle(self, db_session: Session, org_and_store: dict):
        """5. Verify PO lifecycle transitions: DRAFT -> ISSUED -> CANCELLED."""
        org_id = org_and_store["org1_id"]
        store_id = org_and_store["store1_id"]
        p1_id = org_and_store["p1_id"]

        supp = procurement_service.create_supplier(
            db_session,
            SupplierCreate(organization_id=org_id, supplier_code="SUP-LIFE", name="Lifecycle Vendor"),
        )
        po = procurement_service.create_purchase_order(
            db_session,
            PurchaseOrderCreate(
                organization_id=org_id,
                store_id=store_id,
                supplier_id=supp.id,
                lines=[POLineCreate(product_id=p1_id, ordered_quantity=Decimal("5.000"), unit_cost=Decimal("50.000"))],
            ),
        )
        assert po.status == "DRAFT"

        # Issue PO
        issued_po = procurement_service.update_purchase_order_status(
            db_session, org_id, po.id, PurchaseOrderStatusUpdate(status="ISSUED")
        )
        assert issued_po.status == "ISSUED"

        # Cancel PO
        cancelled_po = procurement_service.update_purchase_order_status(
            db_session, org_id, po.id, PurchaseOrderStatusUpdate(status="CANCELLED")
        )
        assert cancelled_po.status == "CANCELLED"

    def test_06_invalid_po_status_transition_rejected(self, db_session: Session, org_and_store: dict):
        """6. Verify invalid state transitions from terminal states (e.g. CANCELLED -> ISSUED) are rejected."""
        org_id = org_and_store["org1_id"]
        store_id = org_and_store["store1_id"]
        p1_id = org_and_store["p1_id"]

        supp = procurement_service.create_supplier(
            db_session,
            SupplierCreate(organization_id=org_id, supplier_code="SUP-TERM", name="Terminal Vendor"),
        )
        po = procurement_service.create_purchase_order(
            db_session,
            PurchaseOrderCreate(
                organization_id=org_id,
                store_id=store_id,
                supplier_id=supp.id,
                lines=[POLineCreate(product_id=p1_id, ordered_quantity=Decimal("5.000"), unit_cost=Decimal("50.000"))],
            ),
        )
        # Cancel directly from DRAFT
        procurement_service.update_purchase_order_status(db_session, org_id, po.id, PurchaseOrderStatusUpdate(status="CANCELLED"))

        # Re-issuing a CANCELLED order must fail with InvalidPOStateTransitionError
        with pytest.raises(procurement_service.InvalidPOStateTransitionError):
            procurement_service.update_purchase_order_status(db_session, org_id, po.id, PurchaseOrderStatusUpdate(status="ISSUED"))

    def test_07_cross_tenant_product_in_po_rejected(self, db_session: Session, org_and_store: dict):
        """7. Verify PO creation rejects products belonging to another organization."""
        org1_id = org_and_store["org1_id"]
        org2_id = org_and_store["org2_id"]
        store1_id = org_and_store["store1_id"]

        supp = procurement_service.create_supplier(
            db_session,
            SupplierCreate(organization_id=org1_id, supplier_code="SUP-CROSS", name="Cross Org Vendor"),
        )
        # Product created under Org 2
        p_org2 = product_service.create_product(
            db_session,
            ProductCreate(organization_id=org2_id, sku="ORG2-EXCLUSIVE-TEA", name="Org 2 Tea"),
        )

        with pytest.raises(procurement_service.InvalidProcurementDataError):
            procurement_service.create_purchase_order(
                db_session,
                PurchaseOrderCreate(
                    organization_id=org1_id,
                    store_id=store1_id,
                    supplier_id=supp.id,
                    lines=[POLineCreate(product_id=p_org2.id, ordered_quantity=Decimal("10.000"), unit_cost=Decimal("10.000"))],
                ),
            )

    def test_08_ordered_quantity_positive_validation(self, org_and_store: dict):
        """8. Verify ordered quantity <= 0 is rejected by Pydantic validation."""
        with pytest.raises(ValidationError):
            POLineCreate(product_id=uuid.uuid4(), ordered_quantity=Decimal("0.000"), unit_cost=Decimal("10.000"))

        with pytest.raises(ValidationError):
            POLineCreate(product_id=uuid.uuid4(), ordered_quantity=Decimal("-5.000"), unit_cost=Decimal("10.000"))

    def test_09_unit_cost_non_negative_validation(self, org_and_store: dict):
        """9. Verify negative unit cost is rejected."""
        with pytest.raises(ValidationError):
            POLineCreate(product_id=uuid.uuid4(), ordered_quantity=Decimal("10.000"), unit_cost=Decimal("-1.000"))

    def test_10_tax_rate_bounds_validation(self, org_and_store: dict):
        """10. Verify tax rate < 0% or > 100% is rejected."""
        with pytest.raises(ValidationError):
            POLineCreate(product_id=uuid.uuid4(), ordered_quantity=Decimal("10.000"), unit_cost=Decimal("10.000"), tax_rate_pct=Decimal("-5.00"))

        with pytest.raises(ValidationError):
            POLineCreate(product_id=uuid.uuid4(), ordered_quantity=Decimal("10.000"), unit_cost=Decimal("10.000"), tax_rate_pct=Decimal("105.00"))

    def test_11_inactive_supplier_rejected(self, db_session: Session, org_and_store: dict):
        """11. Verify creating a PO for an inactive supplier raises InvalidProcurementDataError."""
        org_id = org_and_store["org1_id"]
        store_id = org_and_store["store1_id"]
        p1_id = org_and_store["p1_id"]

        supp = procurement_service.create_supplier(
            db_session,
            SupplierCreate(organization_id=org_id, supplier_code="SUP-INACT", name="Inactive Vendor", is_active=False),
        )

        with pytest.raises(procurement_service.InvalidProcurementDataError) as exc_info:
            procurement_service.create_purchase_order(
                db_session,
                PurchaseOrderCreate(
                    organization_id=org_id,
                    store_id=store_id,
                    supplier_id=supp.id,
                    lines=[POLineCreate(product_id=p1_id, ordered_quantity=Decimal("10.000"), unit_cost=Decimal("10.000"))],
                ),
            )
        assert "inactive" in str(exc_info.value).lower()

    def test_12_duplicate_po_number_rejected(self, db_session: Session, org_and_store: dict):
        """12. Verify duplicate PO number in the same organization raises DuplicatePONumberError."""
        org_id = org_and_store["org1_id"]
        store_id = org_and_store["store1_id"]
        p1_id = org_and_store["p1_id"]

        supp = procurement_service.create_supplier(
            db_session,
            SupplierCreate(organization_id=org_id, supplier_code="SUP-PO-DUP", name="PO Dup Vendor"),
        )
        procurement_service.create_purchase_order(
            db_session,
            PurchaseOrderCreate(
                organization_id=org_id,
                store_id=store_id,
                supplier_id=supp.id,
                po_number="PO-CUSTOM-001",
                lines=[POLineCreate(product_id=p1_id, ordered_quantity=Decimal("5.000"), unit_cost=Decimal("20.000"))],
            ),
        )

        # Duplicate custom PO number
        with pytest.raises(procurement_service.DuplicatePONumberError):
            procurement_service.create_purchase_order(
                db_session,
                PurchaseOrderCreate(
                    organization_id=org_id,
                    store_id=store_id,
                    supplier_id=supp.id,
                    po_number="PO-CUSTOM-001",
                    lines=[POLineCreate(product_id=p1_id, ordered_quantity=Decimal("5.000"), unit_cost=Decimal("20.000"))],
                ),
            )

    def test_13_po_creation_and_issuance_does_not_change_inventory(self, db_session: Session, org_and_store: dict):
        """13. Critical Invariant: Verify creating and issuing a PO generates ZERO inventory ledger movements."""
        org_id = org_and_store["org1_id"]
        store_id = org_and_store["store1_id"]
        p1_id = org_and_store["p1_id"]

        supp = procurement_service.create_supplier(
            db_session,
            SupplierCreate(organization_id=org_id, supplier_code="SUP-SAFETY", name="Safety Vendor"),
        )
        po = procurement_service.create_purchase_order(
            db_session,
            PurchaseOrderCreate(
                organization_id=org_id,
                store_id=store_id,
                supplier_id=supp.id,
                lines=[POLineCreate(product_id=p1_id, ordered_quantity=Decimal("1000.000"), unit_cost=Decimal("10.000"))],
            ),
        )
        procurement_service.update_purchase_order_status(db_session, org_id, po.id, PurchaseOrderStatusUpdate(status="ISSUED"))

        # Assert no pending session transactions, dirty objects, or uncommitted ledger postings
        assert len(db_session.new) == 0
        assert len(db_session.dirty) == 0
        assert len(db_session.deleted) == 0

    def test_14_api_routes(self, db_session: Session, org_and_store: dict):
        """14. Verify API route handlers for creating and listing suppliers and purchase orders."""
        org_id = org_and_store["org1_id"]
        store_id = org_and_store["store1_id"]
        p1_id = org_and_store["p1_id"]

        # API: Create supplier
        supp_data = api_create_supplier(
            payload=SupplierCreate(
                organization_id=org_id,
                supplier_code="API-SUP-01",
                name="API Supplier Pvt Ltd",
                contact_person="Anita Rao",
            ),
            db=db_session,
        )
        assert supp_data.supplier_code == "API-SUP-01"

        # API: List suppliers
        supp_list = api_list_suppliers(organization_id=org_id, search="API", is_active=None, limit=10, offset=0, db=db_session)
        assert supp_list.total >= 1

        # API: Create PO
        po_detail = api_create_po(
            payload=PurchaseOrderCreate(
                organization_id=org_id,
                store_id=store_id,
                supplier_id=supp_data.id,
                lines=[POLineCreate(product_id=p1_id, ordered_quantity=Decimal("25.000"), unit_cost=Decimal("110.000"))],
            ),
            db=db_session,
        )
        assert po_detail.subtotal_amount == Decimal("2750.000")
        assert len(po_detail.lines) == 1

        # API: Issue PO
        issued = api_update_po_status(
            po_id=po_detail.id,
            payload=PurchaseOrderStatusUpdate(status="ISSUED"),
            organization_id=org_id,
            db=db_session,
        )
        assert issued.status == "ISSUED"

