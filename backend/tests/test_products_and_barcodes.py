"""
Comprehensive tests for Phase One: Product Catalogue & Barcode Management.

Verifies all 13 requirements:
1. Product creation.
2. Product editing.
3. Barcode lookup.
4. Multiple barcodes for one product.
5. Duplicate barcode rejection.
6. Primary barcode constraints (at most one active primary).
7. Store-specific price override.
8. Base price fallback.
9. Product not mapped to store is rejected for store-specific lookup.
10. Negative prices are rejected.
11. Invalid tax percentages are rejected.
12. Cross-organization product access is rejected.
13. Existing catalog search and retrieval consistency.
"""
from __future__ import annotations

import uuid
from decimal import Decimal
import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models.core import Organization, Product, ProductBarcode, Store, StoreProduct
from app.schemas.product import BarcodeCreate, BarcodeStatusUpdate, ProductCreate, ProductUpdate
from app.services import product_service


@pytest.fixture
def db_session():
    """Isolated in-memory SQLite database session for unit testing."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # Create the tables relevant to product & barcode testing
    Organization.__table__.create(bind=engine)
    Store.__table__.create(bind=engine)
    Product.__table__.create(bind=engine)
    ProductBarcode.__table__.create(bind=engine)
    StoreProduct.__table__.create(bind=engine)

    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSession()

    yield session

    session.rollback()
    session.close()


@pytest.fixture
def org_and_stores(db_session: Session):
    """Seed test organizations and stores."""
    org1 = Organization(id=uuid.uuid4(), code="ORG001", name="Chennai Supermart")
    org2 = Organization(id=uuid.uuid4(), code="ORG002", name="Bangalore Mart")
    db_session.add_all([org1, org2])
    db_session.flush()

    store1_a = Store(id=uuid.uuid4(), organization_id=org1.id, store_code="STR01", name="Store 1A")
    store1_b = Store(id=uuid.uuid4(), organization_id=org1.id, store_code="STR02", name="Store 1B")
    store2_a = Store(id=uuid.uuid4(), organization_id=org2.id, store_code="STR2A", name="Store 2A")
    db_session.add_all([store1_a, store1_b, store2_a])
    db_session.commit()

    return {
        "org1_id": org1.id,
        "org2_id": org2.id,
        "store1_a_id": store1_a.id,
        "store1_b_id": store1_b.id,
        "store2_a_id": store2_a.id,
    }


class TestProductAndBarcodeManagement:

    def test_01_product_creation(self, db_session: Session, org_and_stores: dict):
        """1. Verify product creation with base prices, tax, and optional primary barcode."""
        payload = ProductCreate(
            organization_id=org_and_stores["org1_id"],
            sku="DAI-MILK-001",
            name="Fresh Toned Milk 500ml",
            category="Dairy",
            brand="Amul",
            unit_of_measure="packet",
            base_purchase_price=Decimal("25.000"),
            base_selling_price=Decimal("30.000"),
            tax_rate_pct=Decimal("5.00"),
            is_perishable=True,
            initial_barcode="8901262010015",
            barcode_type="EAN13",
        )
        prod = product_service.create_product(db_session, payload)

        assert prod.id is not None
        assert prod.sku == "DAI-MILK-001"
        assert prod.name == "Fresh Toned Milk 500ml"
        assert prod.brand == "Amul"
        assert prod.base_purchase_price == Decimal("25.000")
        assert prod.base_selling_price == Decimal("30.000")
        assert prod.tax_rate_pct == Decimal("5.00")
        assert len(prod.barcodes) == 1
        assert prod.barcodes[0].barcode == "8901262010015"
        assert prod.barcodes[0].is_primary is True
        assert prod.barcodes[0].is_active is True

    def test_02_product_editing(self, db_session: Session, org_and_stores: dict):
        """2. Verify product editing updates price, tax, and metadata safely."""
        prod = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="HOU-DET-001",
                name="Detergent Powder 1kg",
                category="Household",
                base_purchase_price=Decimal("100.000"),
                base_selling_price=Decimal("140.000"),
                tax_rate_pct=Decimal("18.00"),
            ),
        )

        update_payload = ProductUpdate(
            name="Detergent Powder 1kg Eco-Pack",
            base_selling_price=Decimal("135.000"),
            tax_rate_pct=Decimal("18.00"),
        )
        updated = product_service.update_product(
            db_session, org_and_stores["org1_id"], prod.id, update_payload
        )

        assert updated.name == "Detergent Powder 1kg Eco-Pack"
        assert updated.base_selling_price == Decimal("135.000")
        assert updated.base_purchase_price == Decimal("100.000")

    def test_03_barcode_lookup(self, db_session: Session, org_and_stores: dict):
        """3. Verify barcode lookup resolves active product."""
        product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="BEV-TEA-100",
                name="Assam Tea 250g",
                base_selling_price=Decimal("120.000"),
                initial_barcode="8901030012345",
            ),
        )

        res = product_service.resolve_product_by_barcode(
            db_session, org_and_stores["org1_id"], "8901030012345"
        )
        assert res.sku == "BEV-TEA-100"
        assert res.resolved_selling_price == Decimal("120.000")
        assert res.scanned_barcode == "8901030012345"

    def test_04_multiple_barcodes_for_one_product(self, db_session: Session, org_and_stores: dict):
        """4. Verify multiple alternative barcodes can be attached to one product."""
        prod = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="SNK-BIS-001",
                name="Butter Biscuits 150g",
                base_selling_price=Decimal("40.000"),
                initial_barcode="8901234567001",
            ),
        )

        # Attach secondary promotional barcode
        b2 = product_service.add_barcode(
            db_session,
            org_and_stores["org1_id"],
            prod.id,
            BarcodeCreate(barcode="8901234567002", is_primary=False),
        )
        assert b2.barcode == "8901234567002"
        assert b2.is_primary is False

        # Both barcodes resolve to the exact same product
        res1 = product_service.resolve_product_by_barcode(db_session, org_and_stores["org1_id"], "8901234567001")
        res2 = product_service.resolve_product_by_barcode(db_session, org_and_stores["org1_id"], "8901234567002")
        assert res1.product_id == prod.id
        assert res2.product_id == prod.id

    def test_05_duplicate_barcode_rejection(self, db_session: Session, org_and_stores: dict):
        """5. Verify duplicate barcode registration is rejected in the same organization."""
        product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="PROD-A",
                name="Product A",
                initial_barcode="8901111111111",
            ),
        )

        with pytest.raises(product_service.DuplicateBarcodeError):
            product_service.create_product(
                db_session,
                ProductCreate(
                    organization_id=org_and_stores["org1_id"],
                    sku="PROD-B",
                    name="Product B",
                    initial_barcode="8901111111111",
                ),
            )

    def test_06_primary_barcode_constraints(self, db_session: Session, org_and_stores: dict):
        """6. Verify adding a new primary barcode demotes prior primary barcode for that product."""
        prod = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="DAI-CURD-001",
                name="Curd 400g",
                initial_barcode="8902222222221",
            ),
        )
        assert prod.barcodes[0].is_primary is True

        # Add second barcode as primary=True
        b2 = product_service.add_barcode(
            db_session,
            org_and_stores["org1_id"],
            prod.id,
            BarcodeCreate(barcode="8902222222222", is_primary=True),
        )
        assert b2.is_primary is True

        # Verify first barcode was demoted to is_primary=False
        db_session.refresh(prod)
        old_bc = [b for b in prod.barcodes if b.barcode == "8902222222221"][0]
        assert old_bc.is_primary is False

    def test_07_store_specific_price_override(self, db_session: Session, org_and_stores: dict):
        """7. Verify store-specific selling price override takes precedence over base selling price."""
        prod = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="BEV-JUC-001",
                name="Orange Juice 1L",
                base_selling_price=Decimal("100.000"),
                initial_barcode="8903333333331",
            ),
        )

        # Map to Store 1A with a higher store-specific price
        sp = StoreProduct(
            id=uuid.uuid4(),
            organization_id=org_and_stores["org1_id"],
            store_id=org_and_stores["store1_a_id"],
            product_id=prod.id,
            store_selling_price=Decimal("115.000"),
            is_active=True,
        )
        db_session.add(sp)
        db_session.commit()

        res = product_service.resolve_product_by_barcode(
            db_session,
            org_and_stores["org1_id"],
            "8903333333331",
            store_id=org_and_stores["store1_a_id"],
        )
        assert res.resolved_selling_price == Decimal("115.000")
        assert res.is_store_override is True
        assert res.store_selling_price == Decimal("115.000")
        assert res.base_selling_price == Decimal("100.000")

    def test_08_base_price_fallback(self, db_session: Session, org_and_stores: dict):
        """8. Verify base selling price fallback when store product has no store_selling_price configured."""
        prod = product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="BAK-BREAD-001",
                name="White Bread 400g",
                base_selling_price=Decimal("45.000"),
                initial_barcode="8904444444441",
            ),
        )

        # Map to Store 1A with store_selling_price=None
        sp = StoreProduct(
            id=uuid.uuid4(),
            organization_id=org_and_stores["org1_id"],
            store_id=org_and_stores["store1_a_id"],
            product_id=prod.id,
            store_selling_price=None,
            is_active=True,
        )
        db_session.add(sp)
        db_session.commit()

        res = product_service.resolve_product_by_barcode(
            db_session,
            org_and_stores["org1_id"],
            "8904444444441",
            store_id=org_and_stores["store1_a_id"],
        )
        assert res.resolved_selling_price == Decimal("45.000")
        assert res.is_store_override is False

    def test_09_product_not_mapped_to_store_rejected(self, db_session: Session, org_and_stores: dict):
        """9. Verify product not mapped to store is rejected with ProductNotMappedToStoreError."""
        product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="EXOTIC-FRUIT-01",
                name="Dragonfruit",
                base_selling_price=Decimal("150.000"),
                initial_barcode="8905555555551",
            ),
        )

        # Query with store1_a where it is NOT mapped
        with pytest.raises(product_service.ProductNotMappedToStoreError):
            product_service.resolve_product_by_barcode(
                db_session,
                org_and_stores["org1_id"],
                "8905555555551",
                store_id=org_and_stores["store1_a_id"],
            )

    def test_10_negative_prices_rejected(self, org_and_stores: dict):
        """10. Verify negative purchase or selling prices are strictly rejected by validation."""
        with pytest.raises(ValidationError):
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="INVALID-PRICE",
                name="Invalid",
                base_purchase_price=Decimal("-10.000"),
            )

        with pytest.raises(ValidationError):
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="INVALID-PRICE-2",
                name="Invalid",
                base_selling_price=Decimal("-5.000"),
            )

    def test_11_invalid_tax_percentages_rejected(self, org_and_stores: dict):
        """11. Verify invalid tax percentages (< 0 or > 100) are rejected."""
        with pytest.raises(ValidationError):
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="INVALID-TAX-NEG",
                name="Invalid",
                tax_rate_pct=Decimal("-1.00"),
            )

        with pytest.raises(ValidationError):
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="INVALID-TAX-OVER",
                name="Invalid",
                tax_rate_pct=Decimal("105.00"),
            )

    def test_12_cross_organization_access_rejected(self, db_session: Session, org_and_stores: dict):
        """12. Verify Organization B cannot look up or access Organization A's product barcode."""
        product_service.create_product(
            db_session,
            ProductCreate(
                organization_id=org_and_stores["org1_id"],
                sku="ORG1-EXCLUSIVE",
                name="Org 1 Exclusive Item",
                initial_barcode="8906666666661",
            ),
        )

        # Org 2 attempts to lookup Org 1 barcode -> MUST fail with BarcodeNotFoundError
        with pytest.raises(product_service.BarcodeNotFoundError):
            product_service.resolve_product_by_barcode(
                db_session,
                org_and_stores["org2_id"],
                "8906666666661",
            )

    def test_13_search_products_pagination(self, db_session: Session, org_and_stores: dict):
        """13. Verify searching by name and SKU with pagination and category filtering."""
        org_id = org_and_stores["org1_id"]
        for i in range(5):
            product_service.create_product(
                db_session,
                ProductCreate(
                    organization_id=org_id,
                    sku=f"SEARCH-TEA-{i}",
                    name=f"Premium Green Tea Blend {i}",
                    category="Beverages",
                    brand="Tata",
                ),
            )

        items, total = product_service.search_products(db_session, org_id, search="Tea", limit=3, offset=0)
        assert total == 5
        assert len(items) == 3

        items_p2, _ = product_service.search_products(db_session, org_id, search="Tea", limit=3, offset=3)
        assert len(items_p2) == 2


class TestProductAPIEndpoints:
    """Verify REST API route handlers and HTTP status codes / errors directly."""

    def test_api_create_and_barcode_lookup(self, db_session: Session, org_and_stores: dict):
        from fastapi import HTTPException
        from app.api.products import create_product as api_create_product
        from app.api.products import get_product_by_barcode as api_get_product_by_barcode

        org_id = org_and_stores["org1_id"]
        # 1. Create product via API handler
        payload = ProductCreate(
            organization_id=org_id,
            sku="API-PROD-01",
            name="API Shampoo 200ml",
            category="Personal Care",
            brand="Dove",
            base_purchase_price=Decimal("80.000"),
            base_selling_price=Decimal("110.000"),
            tax_rate_pct=Decimal("18.00"),
            initial_barcode="8907777777771",
        )
        data = api_create_product(payload=payload, db=db_session)
        assert data.sku == "API-PROD-01"
        assert len(data.barcodes) == 1

        # 2. Lookup barcode via API handler
        bc_data = api_get_product_by_barcode(
            barcode="8907777777771",
            organization_id=org_id,
            store_id=None,
            db=db_session,
        )
        assert bc_data.product_name == "API Shampoo 200ml"
        assert bc_data.resolved_selling_price == Decimal("110.000")

    def test_api_duplicate_barcode_conflict(self, db_session: Session, org_and_stores: dict):
        from fastapi import HTTPException
        from app.api.products import create_product as api_create_product

        org_id = org_and_stores["org1_id"]
        payload1 = ProductCreate(
            organization_id=org_id,
            sku="API-PROD-DUP1",
            name="API Prod Dup 1",
            initial_barcode="8908888888881",
        )
        api_create_product(payload=payload1, db=db_session)

        # Duplicate barcode -> must raise HTTPException(409)
        payload2 = ProductCreate(
            organization_id=org_id,
            sku="API-PROD-DUP2",
            name="API Prod Dup 2",
            initial_barcode="8908888888881",
        )
        with pytest.raises(HTTPException) as exc_info:
            api_create_product(payload=payload2, db=db_session)
        assert exc_info.value.status_code == 409
        assert "already registered" in exc_info.value.detail
