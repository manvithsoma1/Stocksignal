"""
Comprehensive Tests for Phase Five: POS Billing & Sales Checkout.

Verifies all 15 scenarios:
1. Successful checkout with single product deducts SELLABLE stock in ledger.
2. Checkout with multiple products deducts stock across all SKUs.
3. Insufficient sellable stock blocks checkout with InsufficientStockError.
4. Server-resolved pricing enforced (tamper-proof).
5. Store-specific selling price override honored.
6. Base selling price fallback honored when no store override exists.
7. Perishable product auto-deducts from earliest expiring batch (FEFO).
8. Payment method CASH calculates correct change returned.
9. Insufficient cash tender rejected.
10. UPI and CARD payment exact tender defaults.
11. Zero or negative checkout quantity rejected.
12. Cross-tenant product in cart rejected.
13. Pre-checkout cart validation endpoint returns accurate stock and totals without ledger mutations.
14. Pre-checkout cart validation warns and blocks checkout when stock is insufficient.
15. FastAPI REST API endpoints integration test (/validate-cart, /checkout, /invoices).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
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
    Invoice,
    InvoiceLine,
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
from app.schemas.inventory import MovementCreate, PostingSpec
from app.schemas.pos import (
    CartItemInput,
    CartValidationResponse,
    InvoiceResponse,
    POSCheckoutRequest,
)
from app.services import pos_service
from app.services.ledger import InsufficientStockError, get_stock_balance, record_movement
from app.api.pos import (
    CartValidationRequest,
    checkout_cart as api_checkout,
    get_invoice as api_get_invoice,
    list_invoices as api_list_invoices,
    validate_cart as api_validate_cart,
)


@pytest.fixture
def db_session():
    """Create in-memory SQLite database with all inventory, procurement, and POS tables."""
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
    Invoice.__table__.create(bind=engine)
    InvoiceLine.__table__.create(bind=engine)

    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def setup_pos_env(db_session: Session):
    """Seed base organization, store, products, and initial sellable stock."""
    org = Organization(id=uuid.uuid4(), code="ORG-POS-01", name="StockSignal POS Hypermarket")
    db_session.add(org)
    db_session.flush()

    store = Store(id=uuid.uuid4(), organization_id=org.id, store_code="STORE-DELHI-01", name="Delhi Supermart")
    db_session.add(store)

    # Product 1: Standard grocery (Biscuits)
    p1 = Product(
        id=uuid.uuid4(),
        organization_id=org.id,
        sku="SKU-BISCUIT-01",
        name="Parle-G Gold Biscuits 500g",
        base_purchase_price=Decimal("40.000"),
        base_selling_price=Decimal("50.000"),
        tax_rate_pct=Decimal("5.00"),
    )
    db_session.add(p1)

    # Product 2: Store override product (Beverage)
    p2 = Product(
        id=uuid.uuid4(),
        organization_id=org.id,
        sku="SKU-JUICE-1L",
        name="Real Mango Juice 1L",
        base_purchase_price=Decimal("80.000"),
        base_selling_price=Decimal("110.000"),
        tax_rate_pct=Decimal("12.00"),
    )
    db_session.add(p2)
    db_session.flush()

    # Store mapping: P1 uses base price; P2 has store selling price override of 125.000
    sp1 = StoreProduct(
        id=uuid.uuid4(),
        organization_id=org.id,
        store_id=store.id,
        product_id=p1.id,
        store_selling_price=None,  # Fallback to base (50.000)
        is_active=True,
    )
    sp2 = StoreProduct(
        id=uuid.uuid4(),
        organization_id=org.id,
        store_id=store.id,
        product_id=p2.id,
        store_selling_price=Decimal("125.000"),  # Store override
        is_active=True,
    )
    db_session.add(sp1)
    db_session.add(sp2)

    # Seed initial SELLABLE stock via GRN_RECEIPT
    now = datetime.now(timezone.utc)
    # 20 units of P1
    record_movement(
        db_session,
        MovementCreate(
            organization_id=org.id,
            store_id=store.id,
            product_id=p1.id,
            movement_type=MovementType.GRN_RECEIPT,
            quantity_delta=Decimal("20.000"),
            occurred_at=now,
            source_system="SEED_INBOUND",
            external_document_id="INIT-GRN-01",
            idempotency_key="SEED-P1-STOCK",
            postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("20.000"))],
        ),
        allow_negative_stock=True,
    )
    # 10 units of P2
    record_movement(
        db_session,
        MovementCreate(
            organization_id=org.id,
            store_id=store.id,
            product_id=p2.id,
            movement_type=MovementType.GRN_RECEIPT,
            quantity_delta=Decimal("10.000"),
            occurred_at=now,
            source_system="SEED_INBOUND",
            external_document_id="INIT-GRN-02",
            idempotency_key="SEED-P2-STOCK",
            postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("10.000"))],
        ),
        allow_negative_stock=True,
    )

    db_session.commit()
    return org, store, p1, p2


class TestPOSBillingAndCheckout:

    def test_01_successful_checkout_single_item(self, db_session: Session, setup_pos_env):
        """Single item checkout creates Invoice and posts MovementType.SALE deduction."""
        org, store, p1, p2 = setup_pos_env

        # Initial stock = 20
        init_stock = get_stock_balance(db_session, org.id, store.id, p1.id).sellable
        assert init_stock == Decimal("20.000")

        # Checkout 3 units of P1 (Price: 50.000, Tax 5% = 2.500 per unit, total = 3 * 52.5 = 157.500)
        req = POSCheckoutRequest(
            organization_id=org.id,
            store_id=store.id,
            items=[CartItemInput(product_id=p1.id, quantity=Decimal("3.000"))],
            payment_method="CASH",
            amount_paid=Decimal("200.000"),
        )

        res = pos_service.checkout_cart(db_session, req)
        assert res.invoice_number.startswith("INV-")
        assert res.status == "COMPLETED"
        assert res.subtotal_amount == Decimal("150.000")
        assert res.tax_amount == Decimal("7.500")
        assert res.total_amount == Decimal("157.500")
        assert res.amount_paid == Decimal("200.000")
        assert res.change_returned == Decimal("42.500")
        assert len(res.lines) == 1

        # Check ledger deduction
        new_stock = get_stock_balance(db_session, org.id, store.id, p1.id).sellable
        assert new_stock == Decimal("17.000")

        # Verify movement record
        movements = db_session.execute(
            select(InventoryMovement).where(
                InventoryMovement.organization_id == org.id,
                InventoryMovement.movement_type == MovementType.SALE,
            )
        ).scalars().all()
        assert len(movements) == 1
        mv = movements[0]
        assert mv.quantity_delta == Decimal("-3.000")
        assert mv.external_document_id == res.invoice_number
        assert mv.postings[0].bucket_type == BucketType.SELLABLE
        assert mv.postings[0].quantity_delta == Decimal("-3.000")

    def test_02_successful_checkout_multiple_items(self, db_session: Session, setup_pos_env):
        """Multiple items checkout deducts stock across all SKUs in a single atomic transaction."""
        org, store, p1, p2 = setup_pos_env

        req = POSCheckoutRequest(
            organization_id=org.id,
            store_id=store.id,
            items=[
                CartItemInput(product_id=p1.id, quantity=Decimal("2.000")),
                CartItemInput(product_id=p2.id, quantity=Decimal("4.000")),
            ],
            payment_method="UPI",
        )

        res = pos_service.checkout_cart(db_session, req)
        assert res.status == "COMPLETED"
        assert len(res.lines) == 2

        # P1 stock: 20 - 2 = 18
        assert get_stock_balance(db_session, org.id, store.id, p1.id).sellable == Decimal("18.000")
        # P2 stock: 10 - 4 = 6
        assert get_stock_balance(db_session, org.id, store.id, p2.id).sellable == Decimal("6.000")

    def test_03_insufficient_sellable_stock_rejected(self, db_session: Session, setup_pos_env):
        """Attempting to checkout more stock than is available in SELLABLE bucket raises InsufficientStockError."""
        org, store, p1, p2 = setup_pos_env

        # P2 available = 10, request 15
        req = POSCheckoutRequest(
            organization_id=org.id,
            store_id=store.id,
            items=[CartItemInput(product_id=p2.id, quantity=Decimal("15.000"))],
            payment_method="CASH",
            amount_paid=Decimal("2000.000"),
        )

        with pytest.raises(InsufficientStockError, match="Insufficient SELLABLE stock"):
            pos_service.checkout_cart(db_session, req)

        # Invariant: Stock must remain untouched
        assert get_stock_balance(db_session, org.id, store.id, p2.id).sellable == Decimal("10.000")
        # Invariant: No invoices created
        invoices = db_session.execute(select(Invoice)).scalars().all()
        assert len(invoices) == 0

    def test_04_server_side_price_resolution_enforced(self, db_session: Session, setup_pos_env):
        """Unit price is resolved strictly server-side."""
        org, store, p1, p2 = setup_pos_env

        req = POSCheckoutRequest(
            organization_id=org.id,
            store_id=store.id,
            items=[CartItemInput(product_id=p1.id, quantity=Decimal("1.000"))],
            payment_method="CARD",
        )

        res = pos_service.checkout_cart(db_session, req)
        # P1 base selling price is 50.000
        assert res.lines[0].unit_price == Decimal("50.000")

    def test_05_store_specific_selling_price_override(self, db_session: Session, setup_pos_env):
        """Product with store-specific selling price override uses store price instead of base price."""
        org, store, p1, p2 = setup_pos_env

        # P2 base selling price is 110.000, but Delhi store override is 125.000
        req = POSCheckoutRequest(
            organization_id=org.id,
            store_id=store.id,
            items=[CartItemInput(product_id=p2.id, quantity=Decimal("2.000"))],
            payment_method="UPI",
        )

        res = pos_service.checkout_cart(db_session, req)
        assert res.lines[0].unit_price == Decimal("125.000")
        # Subtotal: 2 * 125 = 250.000
        assert res.lines[0].line_subtotal == Decimal("250.000")

    def test_06_base_selling_price_fallback(self, db_session: Session, setup_pos_env):
        """Product without store override falls back to base selling price."""
        org, store, p1, p2 = setup_pos_env

        req = POSCheckoutRequest(
            organization_id=org.id,
            store_id=store.id,
            items=[CartItemInput(product_id=p1.id, quantity=Decimal("1.000"))],
            payment_method="UPI",
        )

        res = pos_service.checkout_cart(db_session, req)
        assert res.lines[0].unit_price == Decimal("50.000")

    def test_07_fefo_batch_auto_allocation(self, db_session: Session, setup_pos_env):
        """Perishable batches auto-allocate from the earliest expiring batch (FEFO)."""
        org, store, p1, p2 = setup_pos_env

        # Create 2 batches for P1: Batch A (expires in 3 days, 5 units), Batch B (expires in 15 days, 15 units)
        b_early = Batch(
            id=uuid.uuid4(),
            organization_id=org.id,
            store_id=store.id,
            product_id=p1.id,
            batch_code="LOT-EARLY-EXPIRY",
            expiry_date=date.today() + timedelta(days=3),
        )
        b_later = Batch(
            id=uuid.uuid4(),
            organization_id=org.id,
            store_id=store.id,
            product_id=p1.id,
            batch_code="LOT-LATER-EXPIRY",
            expiry_date=date.today() + timedelta(days=15),
        )
        db_session.add(b_early)
        db_session.add(b_later)
        db_session.flush()

        # Seed 5 units to early batch
        now = datetime.now(timezone.utc)
        record_movement(
            db_session,
            MovementCreate(
                organization_id=org.id,
                store_id=store.id,
                product_id=p1.id,
                batch_id=b_early.id,
                movement_type=MovementType.GRN_RECEIPT,
                quantity_delta=Decimal("5.000"),
                occurred_at=now,
                source_system="BATCH_SEED",
                idempotency_key="SEED-BATCH-EARLY",
                postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("5.000"))],
            ),
            allow_negative_stock=True,
        )

        # Checkout 2 units of P1 without specifying batch_id
        req = POSCheckoutRequest(
            organization_id=org.id,
            store_id=store.id,
            items=[CartItemInput(product_id=p1.id, quantity=Decimal("2.000"))],
            payment_method="CASH",
            amount_paid=Decimal("200.000"),
        )

        res = pos_service.checkout_cart(db_session, req)
        # Should auto-allocate earliest batch
        assert res.lines[0].batch_id == b_early.id

    def test_08_payment_method_cash_with_change_calculation(self, db_session: Session, setup_pos_env):
        """Cash checkout calculates change correctly."""
        org, store, p1, p2 = setup_pos_env

        # P1: 1 unit = 50 + 2.50 (5% tax) = 52.50
        req = POSCheckoutRequest(
            organization_id=org.id,
            store_id=store.id,
            items=[CartItemInput(product_id=p1.id, quantity=Decimal("1.000"))],
            payment_method="CASH",
            amount_paid=Decimal("100.000"),
        )

        res = pos_service.checkout_cart(db_session, req)
        assert res.total_amount == Decimal("52.500")
        assert res.amount_paid == Decimal("100.000")
        assert res.change_returned == Decimal("47.500")

    def test_09_insufficient_cash_tender_rejected(self, db_session: Session, setup_pos_env):
        """Tender amount less than total due is rejected."""
        org, store, p1, p2 = setup_pos_env

        req = POSCheckoutRequest(
            organization_id=org.id,
            store_id=store.id,
            items=[CartItemInput(product_id=p1.id, quantity=Decimal("1.000"))],
            payment_method="CASH",
            amount_paid=Decimal("50.000"),  # Total is 52.50
        )

        with pytest.raises(ValueError, match="Insufficient cash tender"):
            pos_service.checkout_cart(db_session, req)

    def test_10_upi_and_card_payment_exact_tender(self, db_session: Session, setup_pos_env):
        """UPI and CARD payments default amount_paid to total_amount and 0 change returned."""
        org, store, p1, p2 = setup_pos_env

        req = POSCheckoutRequest(
            organization_id=org.id,
            store_id=store.id,
            items=[CartItemInput(product_id=p1.id, quantity=Decimal("1.000"))],
            payment_method="UPI",
            amount_paid=Decimal("0.000"),
        )

        res = pos_service.checkout_cart(db_session, req)
        assert res.amount_paid == res.total_amount
        assert res.change_returned == Decimal("0.000")

    def test_11_zero_or_negative_quantity_rejected(self, setup_pos_env):
        """Cart item with non-positive quantity rejected by Pydantic schema."""
        org, store, p1, p2 = setup_pos_env

        with pytest.raises(ValidationError):
            CartItemInput(product_id=p1.id, quantity=Decimal("0.000"))

        with pytest.raises(ValidationError):
            CartItemInput(product_id=p1.id, quantity=Decimal("-2.000"))

    def test_12_cross_tenant_product_rejected(self, db_session: Session, setup_pos_env):
        """Cart containing product from another organization is rejected."""
        org, store, p1, p2 = setup_pos_env

        other_org = Organization(id=uuid.uuid4(), code="OTHER-ORG", name="Other Org")
        db_session.add(other_org)
        db_session.flush()

        other_product = Product(
            id=uuid.uuid4(),
            organization_id=other_org.id,
            sku="SKU-OTHER-001",
            name="Other Product",
            base_purchase_price=Decimal("10.000"),
            base_selling_price=Decimal("15.000"),
        )
        db_session.add(other_product)
        db_session.commit()

        req = POSCheckoutRequest(
            organization_id=org.id,
            store_id=store.id,
            items=[CartItemInput(product_id=other_product.id, quantity=Decimal("1.000"))],
            payment_method="CASH",
            amount_paid=Decimal("50.000"),
        )

        with pytest.raises(ValueError, match="Product .* not found .* this organization"):
            pos_service.checkout_cart(db_session, req)

    def test_13_pre_checkout_cart_validation_success(self, db_session: Session, setup_pos_env):
        """Validate-cart returns accurate live stock and financial calculations without mutating ledger."""
        org, store, p1, p2 = setup_pos_env

        items = [CartItemInput(product_id=p1.id, quantity=Decimal("5.000"))]
        val = pos_service.validate_cart(db_session, org.id, store.id, items)

        assert val.is_checkout_allowed is True
        assert len(val.items) == 1
        assert val.items[0].available_sellable_stock == Decimal("20.000")
        assert val.items[0].is_stock_sufficient is True
        assert val.subtotal_amount == Decimal("250.000")

        # Invariant: zero movements
        movements = db_session.execute(
            select(InventoryMovement).where(InventoryMovement.movement_type == MovementType.SALE)
        ).scalars().all()
        assert len(movements) == 0

    def test_14_pre_checkout_cart_validation_insufficient_stock_warning(self, db_session: Session, setup_pos_env):
        """Validate-cart flags insufficient stock item and sets is_checkout_allowed to False."""
        org, store, p1, p2 = setup_pos_env

        # Request 25 units when only 20 are available
        items = [CartItemInput(product_id=p1.id, quantity=Decimal("25.000"))]
        val = pos_service.validate_cart(db_session, org.id, store.id, items)

        assert val.is_checkout_allowed is False
        assert val.items[0].is_stock_sufficient is False
        assert len(val.warnings) == 1
        assert "Insufficient stock" in val.warnings[0]

    def test_15_api_endpoints_integration(self, db_session: Session, setup_pos_env):
        """Test API endpoints /validate-cart, /checkout, and /invoices."""
        org, store, p1, p2 = setup_pos_env

        # 1. POST /api/v1/pos/validate-cart
        val_res = api_validate_cart(
            payload=CartValidationRequest(
                organization_id=org.id,
                store_id=store.id,
                items=[CartItemInput(product_id=p1.id, quantity=Decimal("2.000"))],
            ),
            db=db_session,
        )
        assert val_res.is_checkout_allowed is True

        # 2. POST /api/v1/pos/checkout
        checkout_res = api_checkout(
            payload=POSCheckoutRequest(
                organization_id=org.id,
                store_id=store.id,
                items=[CartItemInput(product_id=p1.id, quantity=Decimal("2.000"))],
                payment_method="CASH",
                amount_paid=Decimal("200.000"),
                customer_name="Alice Kumar",
                customer_phone="9876543210",
            ),
            db=db_session,
        )
        assert checkout_res.invoice_number.startswith("INV-")
        assert checkout_res.customer_name == "Alice Kumar"
        assert checkout_res.total_amount == Decimal("105.000")

        # 3. GET /api/v1/pos/invoices
        list_res = api_list_invoices(organization_id=org.id, store_id=store.id, limit=50, offset=0, db=db_session)
        assert list_res.total == 1
        assert list_res.items[0].id == checkout_res.id

        # 4. GET /api/v1/pos/invoices/{id}
        get_res = api_get_invoice(invoice_id=checkout_res.id, organization_id=org.id, db=db_session)
        assert get_res.id == checkout_res.id
        assert len(get_res.lines) == 1
        assert get_res.lines[0].quantity == Decimal("2.000")
