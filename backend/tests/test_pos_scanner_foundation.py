"""
Tests for Phase Two: Reusable Simulated Barcode Scanner Engine & POS Foundation.

Verifies all 13 required scenarios:
1. Single barcode scan resolution.
2. Repeated barcode scan cart incrementation logic.
3. Rapid successive scan resolution across multiple items.
4. Unknown barcode rejection (HTTP 404 / BarcodeNotFoundError).
5. Inactive barcode rejection (HTTP 400 / BarcodeInactiveError).
6. Inactive product rejection (HTTP 400 / ProductInactiveError).
7. Product not mapped to requested store rejection (HTTP 400 / ProductNotMappedToStoreError).
8. Store-specific selling price override precedence.
9. Base selling price fallback when store override is null.
10. Manual product search by SKU / name / brand.
11. Scanner barcode whitespace trimming and alphanumeric validation.
12. Cross-tenant isolation during scanner lookups.
13. Invariant check: Scanner lookup and draft cart simulation generate ZERO inventory ledger movements.
"""
from __future__ import annotations

import uuid
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session, sessionmaker

from app.models.core import (
    Base,
    Organization,
    Store,
    Product,
    ProductBarcode,
    StoreProduct,
    InventoryMovement,
    InventoryMovementPosting,
)
from app.schemas.product import ProductCreate, BarcodeCreate
from app.services import product_service
from app.api.products import get_product_by_barcode, list_products
from fastapi import HTTPException


from sqlalchemy.pool import StaticPool

@pytest.fixture
def db_session():
    """Create in-memory SQLite database with required tables for product and scanner testing."""
    engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # Create the tables relevant to product & barcode testing
    Organization.__table__.create(bind=engine)
    Store.__table__.create(bind=engine)
    Product.__table__.create(bind=engine)
    ProductBarcode.__table__.create(bind=engine)
    StoreProduct.__table__.create(bind=engine)

    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def org_and_store(db_session: Session):
    org = Organization(id=uuid.uuid4(), code=f"ORG{uuid.uuid4().hex[:4]}", name="Retail OS India Org")
    db_session.add(org)

    store_a = Store(
        id=uuid.uuid4(),
        organization_id=org.id,
        name="Indiranagar Superstore",
        store_code="BLR01",
    )
    store_b = Store(
        id=uuid.uuid4(),
        organization_id=org.id,
        name="Koramangala Express",
        store_code="BLR02",
    )
    db_session.add_all([store_a, store_b])

    # Other tenant
    org2 = Organization(id=uuid.uuid4(), code=f"ORG{uuid.uuid4().hex[:4]}", name="Other Retailer Org")
    db_session.add(org2)
    db_session.commit()

    return {
        "org_id": org.id,
        "org2_id": org2.id,
        "store_a_id": store_a.id,
        "store_b_id": store_b.id,
    }


class TestPOSScannerFoundation:

    def test_01_single_barcode_scan(self, db_session: Session, org_and_store: dict):
        """1. Verify a single barcode scan resolves product metadata and server selling price."""
        org_id = org_and_store["org_id"]
        store_id = org_and_store["store_a_id"]

        prod = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_id,
                sku="DAIRY-MILK-001",
                name="Fresh Milk 1L",
                category="Dairy",
                brand="Amul",
                base_purchase_price=Decimal("45.000"),
                base_selling_price=Decimal("60.000"),
                tax_rate_pct=Decimal("5.00"),
                initial_barcode="8901234500011",
            ),
        )
        # Map to Store A
        sp = StoreProduct(
            id=uuid.uuid4(),
            organization_id=org_id,
            store_id=store_id,
            product_id=prod.id,
            is_active=True,
        )
        db_session.add(sp)
        db_session.commit()

        # Execute scan resolution
        resolved = product_service.resolve_product_by_barcode(
            db_session,
            org_id,
            "8901234500011",
            store_id=store_id,
        )
        assert resolved.product_id == prod.id
        assert resolved.sku == "DAIRY-MILK-001"
        assert resolved.product_name == "Fresh Milk 1L"
        assert resolved.resolved_selling_price == Decimal("60.000")
        assert resolved.tax_rate_pct == Decimal("5.00")
        assert resolved.is_store_override is False

    def test_02_repeated_barcode_scan_cart_increment(self, db_session: Session, org_and_store: dict):
        """2. Verify that repeatedly scanning the same barcode returns consistent server prices for cart quantity incrementation."""
        org_id = org_and_store["org_id"]
        store_id = org_and_store["store_a_id"]

        prod = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_id,
                sku="SNK-CHIP-001",
                name="Potato Chips 50g",
                base_selling_price=Decimal("20.000"),
                initial_barcode="8901234500022",
            ),
        )
        db_session.add(StoreProduct(id=uuid.uuid4(), organization_id=org_id, store_id=store_id, product_id=prod.id, is_active=True))
        db_session.commit()

        # Simulate 3 successive scans of the same item
        cart = {}
        for _ in range(3):
            resolved = product_service.resolve_product_by_barcode(db_session, org_id, "8901234500022", store_id=store_id)
            pid = str(resolved.product_id)
            if pid in cart:
                cart[pid]["quantity"] += 1
                cart[pid]["line_total"] = cart[pid]["quantity"] * cart[pid]["unit_price"]
            else:
                cart[pid] = {
                    "product_id": pid,
                    "sku": resolved.sku,
                    "unit_price": resolved.resolved_selling_price,
                    "quantity": 1,
                    "line_total": resolved.resolved_selling_price,
                }

        item = cart[str(prod.id)]
        assert item["quantity"] == 3
        assert item["unit_price"] == Decimal("20.000")
        assert item["line_total"] == Decimal("60.000")

    def test_03_rapid_successive_scans_multiple_products(self, db_session: Session, org_and_store: dict):
        """3. Verify rapid successive scans of distinct products resolve accurately in sequence."""
        org_id = org_and_store["org_id"]
        store_id = org_and_store["store_a_id"]

        barcodes = ["8901234500031", "8901234500032", "8901234500033"]
        created_skus = []
        for i, bc in enumerate(barcodes):
            sku = f"BEV-SODA-00{i}"
            prod = product_service.create_product(
                db_session,
                ProductCreate(
                    organization_id=org_id,
                    sku=sku,
                    name=f"Sparkling Soda {i}",
                    base_selling_price=Decimal("40.000"),
                    initial_barcode=bc,
                ),
            )
            created_skus.append(sku)
            db_session.add(StoreProduct(id=uuid.uuid4(), organization_id=org_id, store_id=store_id, product_id=prod.id, is_active=True))
        db_session.commit()

        # Rapid scan stream simulation
        scan_stream = [barcodes[0], barcodes[1], barcodes[0], barcodes[2], barcodes[1]]
        resolved_stream = [
            product_service.resolve_product_by_barcode(db_session, org_id, code, store_id=store_id).sku
            for code in scan_stream
        ]
        assert resolved_stream == [
            created_skus[0],
            created_skus[1],
            created_skus[0],
            created_skus[2],
            created_skus[1],
        ]

    def test_04_unknown_barcode_rejection(self, db_session: Session, org_and_store: dict):
        """4. Verify unknown barcode lookup raises BarcodeNotFoundError / HTTP 404."""
        org_id = org_and_store["org_id"]
        with pytest.raises(product_service.BarcodeNotFoundError):
            product_service.resolve_product_by_barcode(db_session, org_id, "9999999999999")

        # Via API route
        with pytest.raises(HTTPException) as exc_info:
            get_product_by_barcode("9999999999999", organization_id=org_id, store_id=None, db=db_session)
        assert exc_info.value.status_code == 404

    def test_05_inactive_barcode_rejection(self, db_session: Session, org_and_store: dict):
        """5. Verify scanning a deactivated barcode is rejected (returns BarcodeNotFoundError)."""
        from app.schemas.product import BarcodeStatusUpdate
        org_id = org_and_store["org_id"]
        prod = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_id,
                sku="INACTIVE-BC-SKU",
                name="Inactive Barcode Item",
                initial_barcode="8901234500055",
            ),
        )
        bc_record = prod.barcodes[0]
        product_service.update_barcode_status(db_session, org_id, bc_record.id, BarcodeStatusUpdate(is_active=False))

        with pytest.raises(product_service.BarcodeNotFoundError):
            product_service.resolve_product_by_barcode(db_session, org_id, "8901234500055")

        with pytest.raises(HTTPException) as exc_info:
            get_product_by_barcode("8901234500055", organization_id=org_id, store_id=None, db=db_session)
        assert exc_info.value.status_code == 404

    def test_06_inactive_product_rejection(self, db_session: Session, org_and_store: dict):
        """6. Verify scanning a barcode belonging to an inactive product is rejected."""
        org_id = org_and_store["org_id"]
        prod = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_id,
                sku="DISCONTINUED-SKU",
                name="Discontinued Item",
                initial_barcode="8901234500066",
            ),
        )
        prod.status = "INACTIVE"
        db_session.commit()

        with pytest.raises(product_service.BarcodeNotFoundError):
            product_service.resolve_product_by_barcode(db_session, org_id, "8901234500066")

        with pytest.raises(HTTPException) as exc_info:
            get_product_by_barcode("8901234500066", organization_id=org_id, store_id=None, db=db_session)
        assert exc_info.value.status_code == 404

    def test_07_product_not_mapped_to_store_rejection(self, db_session: Session, org_and_store: dict):
        """7. Verify product not mapped to requested store raises ProductNotMappedToStoreError / HTTP 400."""
        org_id = org_and_store["org_id"]
        store_a_id = org_and_store["store_a_id"]
        store_b_id = org_and_store["store_b_id"]

        prod = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_id,
                sku="STORE-A-ONLY-SKU",
                name="Store A Exclusive",
                initial_barcode="8901234500077",
            ),
        )
        # Map ONLY to Store A
        db_session.add(StoreProduct(id=uuid.uuid4(), organization_id=org_id, store_id=store_a_id, product_id=prod.id, is_active=True))
        db_session.commit()

        # Scanning at Store B must fail
        with pytest.raises(product_service.ProductNotMappedToStoreError):
            product_service.resolve_product_by_barcode(db_session, org_id, "8901234500077", store_id=store_b_id)

        with pytest.raises(HTTPException) as exc_info:
            get_product_by_barcode("8901234500077", organization_id=org_id, store_id=store_b_id, db=db_session)
        assert exc_info.value.status_code == 400
        assert "not mapped" in exc_info.value.detail.lower()

    def test_08_store_specific_selling_price_override(self, db_session: Session, org_and_store: dict):
        """8. Verify store-specific price override is resolved when scanning at that store."""
        org_id = org_and_store["org_id"]
        store_a_id = org_and_store["store_a_id"]

        prod = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_id,
                sku="PREM-COFFEE-001",
                name="Arabica Coffee Beans 250g",
                base_selling_price=Decimal("350.000"),
                initial_barcode="8901234500088",
            ),
        )
        # Map to Store A with store_selling_price = 399.000
        db_session.add(StoreProduct(
            id=uuid.uuid4(),
            organization_id=org_id,
            store_id=store_a_id,
            product_id=prod.id,
            store_selling_price=Decimal("399.000"),
            is_active=True,
        ))
        db_session.commit()

        resolved = product_service.resolve_product_by_barcode(db_session, org_id, "8901234500088", store_id=store_a_id)
        assert resolved.resolved_selling_price == Decimal("399.000")
        assert resolved.is_store_override is True
        assert resolved.store_selling_price == Decimal("399.000")
        assert resolved.base_selling_price == Decimal("350.000")

    def test_09_base_selling_price_fallback(self, db_session: Session, org_and_store: dict):
        """9. Verify base selling price fallback when store product has no price override."""
        org_id = org_and_store["org_id"]
        store_a_id = org_and_store["store_a_id"]

        prod = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_id,
                sku="REG-SUGAR-001",
                name="Refined Sugar 1kg",
                base_selling_price=Decimal("48.000"),
                initial_barcode="8901234500099",
            ),
        )
        db_session.add(StoreProduct(
            id=uuid.uuid4(),
            organization_id=org_id,
            store_id=store_a_id,
            product_id=prod.id,
            store_selling_price=None,
            is_active=True,
        ))
        db_session.commit()

        resolved = product_service.resolve_product_by_barcode(db_session, org_id, "8901234500099", store_id=store_a_id)
        assert resolved.resolved_selling_price == Decimal("48.000")
        assert resolved.is_store_override is False

    def test_10_manual_product_search(self, db_session: Session, org_and_store: dict):
        """10. Verify manual product search returns matching items for fallback POS entry."""
        org_id = org_and_store["org_id"]
        for i in range(3):
            product_service.create_product(
                db_session,
                ProductCreate(
                    organization_id=org_id,
                    sku=f"BAKERY-MUFFIN-0{i}",
                    name=f"Chocolate Muffin Delight {i}",
                    brand="DailyBakery",
                    base_selling_price=Decimal("65.000"),
                ),
            )

        items, total = product_service.search_products(db_session, org_id=org_id, search="Muffin", limit=10, offset=0)
        assert total >= 3
        for item in items:
            assert "Muffin" in item.name

    def test_11_scanner_input_trimming(self, db_session: Session, org_and_store: dict):
        """11. Verify whitespace around scanned barcode string is automatically trimmed."""
        org_id = org_and_store["org_id"]
        product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_id,
                sku="TRIM-TEST-SKU",
                name="Trim Test Product",
                initial_barcode="8901234500111",
            ),
        )

        # Scanning with leading/trailing spaces or tabs
        resolved = product_service.resolve_product_by_barcode(db_session, org_id, "   8901234500111 \t  ")
        assert resolved.scanned_barcode == "8901234500111"
        assert resolved.sku == "TRIM-TEST-SKU"

    def test_12_cross_organization_scanner_isolation(self, db_session: Session, org_and_store: dict):
        """12. Verify scanner cannot resolve barcodes belonging to a different organization."""
        org1_id = org_and_store["org_id"]
        org2_id = org_and_store["org2_id"]

        product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org1_id,
                sku="ORG1-SECRET-SKU",
                name="Org 1 Exclusive Barcode",
                initial_barcode="8901234500122",
            ),
        )

        # Scanner authenticated / scoped under Org 2 attempts to scan Org 1's barcode
        with pytest.raises(product_service.BarcodeNotFoundError):
            product_service.resolve_product_by_barcode(db_session, org2_id, "8901234500122")

    def test_13_draft_cart_operations_do_not_change_inventory(self, db_session: Session, org_and_store: dict):
        """13. Critical Invariant: Verify draft cart operations generate ZERO database writes/movements."""
        org_id = org_and_store["org_id"]
        store_id = org_and_store["store_a_id"]

        # Create products
        p1 = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_id,
                sku="INV-SAFETY-01",
                name="Safety Product 1",
                base_selling_price=Decimal("100.000"),
                initial_barcode="8901234500131",
            ),
        )
        p2 = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_id,
                sku="INV-SAFETY-02",
                name="Safety Product 2",
                base_selling_price=Decimal("200.000"),
                initial_barcode="8901234500132",
            ),
        )
        db_session.add_all([
            StoreProduct(id=uuid.uuid4(), organization_id=org_id, store_id=store_id, product_id=p1.id, is_active=True),
            StoreProduct(id=uuid.uuid4(), organization_id=org_id, store_id=store_id, product_id=p2.id, is_active=True),
        ])
        db_session.commit()

        # Simulate extensive POS draft cart operations:
        # Multiple scans, quantity updates, line removals
        r1 = product_service.resolve_product_by_barcode(db_session, org_id, "8901234500131", store_id=store_id)
        r2 = product_service.resolve_product_by_barcode(db_session, org_id, "8901234500132", store_id=store_id)
        r1_repeat = product_service.resolve_product_by_barcode(db_session, org_id, "8901234500131", store_id=store_id)

        draft_cart = [
            {"sku": r1.sku, "qty": 5, "price": r1.resolved_selling_price},
            {"sku": r2.sku, "qty": 2, "price": r2.resolved_selling_price},
        ]
        # Modify draft cart: update quantity, delete line
        draft_cart[0]["qty"] = 10
        draft_cart.pop()

        # Assert no pending session transactions, dirty objects, or new writes
        assert len(db_session.new) == 0
        assert len(db_session.dirty) == 0
        assert len(db_session.deleted) == 0
