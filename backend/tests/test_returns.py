"""
Comprehensive Tests for Phase Six: Returns & Refunds Workflow.

Verifies all 15 scenarios:
1. Lookup invoice details with accurate returnable quantity calculation.
2. Lookup non-existent invoice raises error.
3. Return SELLABLE condition credits MovementType.RETURN_SELLABLE -> BucketType.SELLABLE.
4. Return DAMAGED_UNSELLABLE condition credits MovementType.RETURN_UNSELLABLE -> BucketType.QUARANTINED.
5. Mixed condition return (part SELLABLE, part DAMAGED_UNSELLABLE) in single transaction.
6. Partial return calculates remaining returnable quantity; subsequent partial return succeeds.
7. Return quantity exceeding original invoiced quantity rejected.
8. Cumulative return quantity across multiple return orders exceeding invoice quantity rejected.
9. Perishable batch-tracked return preserves batch_id and restores batch stock.
10. Cross-tenant invoice return rejected.
11. Invoice line not belonging to original invoice rejected.
12. Zero or negative return quantity rejected.
13. Financial totals (line refund, tax refund, total refund amount) calculated accurately.
14. Double-entry ledger invariants: all return movements have balanced postings.
15. REST API integration: /lookup-invoice, / (POST), / (GET), /{return_id} (GET).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool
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
    ReturnOrder,
    ReturnOrderLine,
    Store,
    StoreProduct,
    Supplier,
)
from app.schemas.inventory import MovementCreate, PostingSpec
from app.schemas.returns import ProcessReturnRequest, ReturnLineInput
from app.services import returns_service
from app.services.ledger import get_batch_balances, get_stock_balance, record_movement
from app.api.returns import (
    get_return as api_get_return,
    list_returns as api_list_returns,
    lookup_invoice as api_lookup_invoice,
    process_return as api_process_return,
)


@pytest.fixture
def db_session():
    """Create in-memory SQLite database with all tables including returns."""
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
    ReturnOrder.__table__.create(bind=engine)
    ReturnOrderLine.__table__.create(bind=engine)

    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def setup_returns_env(db_session: Session):
    """Seed test environment with org, store, products, batches, and a completed invoice."""
    org = Organization(id=uuid.uuid4(), code="ORG-RET-01", name="Returns Test Hypermarket")
    db_session.add(org)
    db_session.flush()

    store = Store(id=uuid.uuid4(), organization_id=org.id, store_code="STR-RET-01", name="Flagship Returns Store")
    db_session.add(store)
    db_session.flush()

    # Product A (Standard ambient)
    prod_a = Product(
        id=uuid.uuid4(),
        organization_id=org.id,
        sku="SKU-CHIPS-100G",
        name="Potato Crisps 100g",
        unit_of_measure="unit",
        base_purchase_price=Decimal("20.000"),
        base_selling_price=Decimal("40.000"),
        tax_rate_pct=Decimal("18.00"),
        is_perishable=False,
    )
    # Product B (Perishable with batch)
    prod_b = Product(
        id=uuid.uuid4(),
        organization_id=org.id,
        sku="SKU-MILK-1L",
        name="Farm Fresh Milk 1L",
        unit_of_measure="unit",
        base_purchase_price=Decimal("45.000"),
        base_selling_price=Decimal("60.000"),
        tax_rate_pct=Decimal("5.00"),
        is_perishable=True,
    )
    db_session.add_all([prod_a, prod_b])
    db_session.flush()

    batch_b = Batch(
        id=uuid.uuid4(),
        organization_id=org.id,
        store_id=store.id,
        product_id=prod_b.id,
        batch_code="BATCH-MILK-001",
        expiry_date=date.today() + timedelta(days=5),
    )
    db_session.add(batch_b)
    db_session.flush()

    # Seed initial sellable inventory (e.g. 10 units each)
    now_utc = datetime.now(timezone.utc)
    record_movement(
        db_session,
        MovementCreate(
            organization_id=org.id,
            store_id=store.id,
            product_id=prod_a.id,
            movement_type=MovementType.GRN_RECEIPT,
            quantity_delta=Decimal("10.000"),
            occurred_at=now_utc,
            source_system="SETUP",
            idempotency_key=f"INIT-{prod_a.id}",
            postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("10.000"))],
        ),
    )
    record_movement(
        db_session,
        MovementCreate(
            organization_id=org.id,
            store_id=store.id,
            product_id=prod_b.id,
            batch_id=batch_b.id,
            movement_type=MovementType.GRN_RECEIPT,
            quantity_delta=Decimal("10.000"),
            occurred_at=now_utc,
            source_system="SETUP",
            idempotency_key=f"INIT-{prod_b.id}",
            postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("10.000"))],
        ),
    )
    db_session.commit()

    # Create an initial completed invoice: 4 units of prod_a, 2 units of prod_b
    inv_id = uuid.uuid4()
    inv_line_a = InvoiceLine(
        id=uuid.uuid4(),
        organization_id=org.id,
        invoice_id=inv_id,
        product_id=prod_a.id,
        batch_id=None,
        quantity=Decimal("4.000"),
        unit_price=Decimal("40.000"),
        tax_rate_pct=Decimal("18.00"),
        discount_amount=Decimal("0.000"),
        line_subtotal=Decimal("160.000"),
        tax_amount=Decimal("28.800"),
        line_total=Decimal("188.800"),
    )
    inv_line_b = InvoiceLine(
        id=uuid.uuid4(),
        organization_id=org.id,
        invoice_id=inv_id,
        product_id=prod_b.id,
        batch_id=batch_b.id,
        quantity=Decimal("2.000"),
        unit_price=Decimal("60.000"),
        tax_rate_pct=Decimal("5.00"),
        discount_amount=Decimal("0.000"),
        line_subtotal=Decimal("120.000"),
        tax_amount=Decimal("6.000"),
        line_total=Decimal("126.000"),
    )
    invoice = Invoice(
        id=inv_id,
        organization_id=org.id,
        store_id=store.id,
        invoice_number="INV-20261126-TEST",
        status="COMPLETED",
        sale_datetime=now_utc,
        payment_method="CASH",
        customer_name="Ramesh Kumar",
        customer_phone="9876543210",
        cashier_name="Cashier 01",
        subtotal_amount=Decimal("280.000"),
        discount_amount=Decimal("0.000"),
        tax_amount=Decimal("34.800"),
        total_amount=Decimal("314.800"),
        amount_paid=Decimal("320.000"),
        change_returned=Decimal("5.200"),
        lines=[inv_line_a, inv_line_b],
    )
    db_session.add(invoice)

    # Record the sale movement deductions so current balances are 6 (10-4) and 8 (10-2)
    record_movement(
        db_session,
        MovementCreate(
            organization_id=org.id,
            store_id=store.id,
            product_id=prod_a.id,
            movement_type=MovementType.SALE,
            quantity_delta=Decimal("-4.000"),
            occurred_at=now_utc,
            source_system="POS",
            idempotency_key=f"SALE-{inv_id}-{inv_line_a.id}",
            postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("-4.000"))],
        ),
    )
    record_movement(
        db_session,
        MovementCreate(
            organization_id=org.id,
            store_id=store.id,
            product_id=prod_b.id,
            batch_id=batch_b.id,
            movement_type=MovementType.SALE,
            quantity_delta=Decimal("-2.000"),
            occurred_at=now_utc,
            source_system="POS",
            idempotency_key=f"SALE-{inv_id}-{inv_line_b.id}",
            postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("-2.000"))],
        ),
    )
    db_session.commit()

    return {
        "org": org,
        "store": store,
        "prod_a": prod_a,
        "prod_b": prod_b,
        "batch_b": batch_b,
        "invoice": invoice,
        "inv_line_a": inv_line_a,
        "inv_line_b": inv_line_b,
    }


def test_01_lookup_invoice_returnable_quantities(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    res = returns_service.lookup_invoice_for_return(
        db=db_session,
        org_id=env["org"].id,
        invoice_identifier="INV-20261126-TEST",
    )
    assert res.invoice_id == env["invoice"].id
    assert res.invoice_number == "INV-20261126-TEST"
    assert len(res.items) == 2

    item_a = next(i for i in res.items if i.product_id == env["prod_a"].id)
    assert item_a.original_quantity == Decimal("4.000")
    assert item_a.already_returned_quantity == Decimal("0.000")
    assert item_a.returnable_quantity == Decimal("4.000")

    item_b = next(i for i in res.items if i.product_id == env["prod_b"].id)
    assert item_b.original_quantity == Decimal("2.000")
    assert item_b.already_returned_quantity == Decimal("0.000")
    assert item_b.returnable_quantity == Decimal("2.000")


def test_02_lookup_nonexistent_invoice_raises(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    with pytest.raises(ValueError, match="not found for this organization"):
        returns_service.lookup_invoice_for_return(
            db=db_session,
            org_id=env["org"].id,
            invoice_identifier="INV-NONEXISTENT",
        )


def test_03_return_sellable_condition_restocks_sellable(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    # Current sellable of prod_a is 6.000 (10 initial - 4 sold)
    bal_before = get_stock_balance(db_session, env["org"].id, env["store"].id, env["prod_a"].id)
    assert bal_before.sellable == Decimal("6.000")

    # Customer returns 2 units in SELLABLE condition
    payload = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("2.000"),
                condition="SELLABLE",
                reason="Customer bought too many",
            )
        ],
        refund_method="CASH",
    )
    ret_res = returns_service.process_return(db_session, payload)

    assert ret_res.status == "COMPLETED"
    assert ret_res.total_refund_amount == Decimal("94.400")  # (40 * 2) + 18% tax = 80 + 14.40 = 94.40

    # Verify SELLABLE stock replenished: 6.000 + 2.000 = 8.000
    bal_after = get_stock_balance(db_session, env["org"].id, env["store"].id, env["prod_a"].id)
    assert bal_after.sellable == Decimal("8.000")
    assert bal_after.quarantined == Decimal("0.000")


def test_04_return_damaged_condition_restocks_quarantined(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    # Current prod_a: sellable = 6.000, quarantined = 0.000
    payload = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("1.000"),
                condition="DAMAGED_UNSELLABLE",
                reason="Packet crushed / torn",
            )
        ],
        refund_method="STORE_CREDIT",
    )
    ret_res = returns_service.process_return(db_session, payload)
    assert ret_res.status == "COMPLETED"

    # SELLABLE stock must remain 6.000, QUARANTINED must increase to 1.000
    bal_after = get_stock_balance(db_session, env["org"].id, env["store"].id, env["prod_a"].id)
    assert bal_after.sellable == Decimal("6.000")
    assert bal_after.quarantined == Decimal("1.000")


def test_05_mixed_condition_return_in_single_transaction(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    # Return 1 sellable and 1 damaged of prod_a
    payload = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("1.000"),
                condition="SELLABLE",
                reason="Unopened item",
            ),
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("1.000"),
                condition="DAMAGED_UNSELLABLE",
                reason="Defective seal",
            ),
        ],
        refund_method="ORIGINAL_PAYMENT",
    )
    ret_res = returns_service.process_return(db_session, payload)
    assert ret_res.status == "COMPLETED"
    assert len(ret_res.lines) == 2

    # Sellable was 6 -> +1 = 7. Quarantined was 0 -> +1 = 1.
    bal = get_stock_balance(db_session, env["org"].id, env["store"].id, env["prod_a"].id)
    assert bal.sellable == Decimal("7.000")
    assert bal.quarantined == Decimal("1.000")


def test_06_partial_returns_and_remaining_calculation(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    # First return: 1 unit of prod_a
    p1 = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("1.000"),
                condition="SELLABLE",
            )
        ],
    )
    returns_service.process_return(db_session, p1)

    # Check lookup: already returned = 1, returnable = 3
    lookup = returns_service.lookup_invoice_for_return(
        db_session, env["org"].id, env["invoice"].invoice_number
    )
    item_a = next(i for i in lookup.items if i.invoice_line_id == env["inv_line_a"].id)
    assert item_a.already_returned_quantity == Decimal("1.000")
    assert item_a.returnable_quantity == Decimal("3.000")

    # Second return: remaining 3 units of prod_a
    p2 = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("3.000"),
                condition="SELLABLE",
            )
        ],
    )
    returns_service.process_return(db_session, p2)

    # Now returnable should be 0
    lookup2 = returns_service.lookup_invoice_for_return(
        db_session, env["org"].id, env["invoice"].invoice_number
    )
    item_a2 = next(i for i in lookup2.items if i.invoice_line_id == env["inv_line_a"].id)
    assert item_a2.already_returned_quantity == Decimal("4.000")
    assert item_a2.returnable_quantity == Decimal("0.000")


def test_07_return_quantity_exceeding_original_quantity_rejected(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    # prod_a had 4 invoiced; attempting to return 5
    payload = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("5.000"),
                condition="SELLABLE",
            )
        ],
    )
    with pytest.raises(ValueError, match="exceeds remaining returnable quantity"):
        returns_service.process_return(db_session, payload)


def test_08_cumulative_over_return_rejected(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    # First return 3 units of prod_a (valid: 3 <= 4)
    p1 = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("3.000"),
                condition="SELLABLE",
            )
        ],
    )
    returns_service.process_return(db_session, p1)

    # Second return attempts to return 2 units (3 + 2 = 5 > 4) -> must fail!
    p2 = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("2.000"),
                condition="SELLABLE",
            )
        ],
    )
    with pytest.raises(ValueError, match="exceeds remaining returnable quantity"):
        returns_service.process_return(db_session, p2)


def test_09_perishable_batch_return_preserves_batch_stock(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    # Prod_b was sold 2 units from batch_b. Initial batch was 10, current is 8.
    batch_bals_before = get_batch_balances(
        db_session, env["org"].id, env["store"].id, env["prod_b"].id
    )
    item_b_batch = next(b for b in batch_bals_before.batches if b.batch_id == env["batch_b"].id)
    assert item_b_batch.sellable == Decimal("8.000")

    # Customer returns 1 unit of prod_b
    payload = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_b"].id,
                quantity=Decimal("1.000"),
                condition="SELLABLE",
            )
        ],
    )
    ret_res = returns_service.process_return(db_session, payload)
    assert ret_res.lines[0].batch_id == env["batch_b"].id

    # Verify batch sellable balance restored: 8.000 + 1.000 = 9.000
    batch_bals_after = get_batch_balances(
        db_session, env["org"].id, env["store"].id, env["prod_b"].id
    )
    item_b_after = next(b for b in batch_bals_after.batches if b.batch_id == env["batch_b"].id)
    assert item_b_after.sellable == Decimal("9.000")


def test_10_cross_tenant_invoice_return_rejected(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    other_org = Organization(id=uuid.uuid4(), code="ORG-OTHER", name="Other Retailer")
    db_session.add(other_org)
    db_session.flush()

    # Attempting to return invoice from a different organization
    payload = ProcessReturnRequest(
        organization_id=other_org.id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("1.000"),
                condition="SELLABLE",
            )
        ],
    )
    with pytest.raises(ValueError, match="not found in this organization"):
        returns_service.process_return(db_session, payload)


def test_11_invoice_line_not_in_invoice_rejected(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    # Fake invoice line UUID
    fake_line_id = uuid.uuid4()
    payload = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=fake_line_id,
                quantity=Decimal("1.000"),
                condition="SELLABLE",
            )
        ],
    )
    with pytest.raises(ValueError, match="does not belong to invoice"):
        returns_service.process_return(db_session, payload)


def test_12_zero_or_negative_quantity_rejected(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        ReturnLineInput(
            original_invoice_line_id=env["inv_line_a"].id,
            quantity=Decimal("0.000"),
            condition="SELLABLE",
        )
    with pytest.raises(ValidationError):
        ReturnLineInput(
            original_invoice_line_id=env["inv_line_a"].id,
            quantity=Decimal("-1.000"),
            condition="SELLABLE",
        )


def test_13_financial_refund_calculations(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    # Return 2 of prod_a (unit_price = 40, tax = 18%) -> sub = 80, tax = 14.40, total = 94.40
    # Return 1 of prod_b (unit_price = 60, tax = 5%) -> sub = 60, tax = 3.00, total = 63.00
    # Total refund = 94.40 + 63.00 = 157.40
    payload = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("2.000"),
                condition="SELLABLE",
            ),
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_b"].id,
                quantity=Decimal("1.000"),
                condition="SELLABLE",
            ),
        ],
    )
    res = returns_service.process_return(db_session, payload)
    assert res.total_refund_amount == Decimal("157.400")

    line_a = next(l for l in res.lines if l.original_invoice_line_id == env["inv_line_a"].id)
    assert line_a.refund_unit_price == Decimal("40.000")
    assert line_a.tax_refund_amount == Decimal("14.400")
    assert line_a.line_refund_total == Decimal("94.400")

    line_b = next(l for l in res.lines if l.original_invoice_line_id == env["inv_line_b"].id)
    assert line_b.refund_unit_price == Decimal("60.000")
    assert line_b.tax_refund_amount == Decimal("3.000")
    assert line_b.line_refund_total == Decimal("63.000")


def test_14_double_entry_ledger_invariants_balanced(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env
    payload = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("1.000"),
                condition="SELLABLE",
            ),
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_b"].id,
                quantity=Decimal("1.000"),
                condition="DAMAGED_UNSELLABLE",
            ),
        ],
    )
    res = returns_service.process_return(db_session, payload)

    # Check all movements recorded for this return order
    movements = db_session.execute(
        select(InventoryMovement).where(
            InventoryMovement.organization_id == env["org"].id,
            InventoryMovement.external_document_id == res.return_number,
        )
    ).scalars().all()
    assert len(movements) == 2

    for mv in movements:
        postings = db_session.execute(
            select(InventoryMovementPosting).where(InventoryMovementPosting.movement_id == mv.id)
        ).scalars().all()
        assert len(postings) == 1
        # Invariant: movement quantity_delta must equal posting quantity_delta
        assert mv.quantity_delta == postings[0].quantity_delta
        if mv.movement_type == MovementType.RETURN_SELLABLE:
            assert postings[0].bucket_type == BucketType.SELLABLE
        elif mv.movement_type == MovementType.RETURN_UNSELLABLE:
            assert postings[0].bucket_type == BucketType.QUARANTINED


def test_15_rest_api_returns_endpoints(db_session: Session, setup_returns_env: dict):
    env = setup_returns_env

    # 1. API: Lookup invoice
    lookup_res = api_lookup_invoice(
        invoice_identifier="INV-20261126-TEST",
        organization_id=env["org"].id,
        db=db_session,
    )
    assert lookup_res.invoice_number == "INV-20261126-TEST"
    assert len(lookup_res.items) == 2

    # 2. API: Process return
    req = ProcessReturnRequest(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        original_invoice_id=env["invoice"].id,
        items=[
            ReturnLineInput(
                original_invoice_line_id=env["inv_line_a"].id,
                quantity=Decimal("1.000"),
                condition="SELLABLE",
                reason="Changed mind",
            )
        ],
        refund_method="CASH",
        processed_by="Cashier Sarah",
    )
    created_return = api_process_return(payload=req, db=db_session)
    assert created_return.status == "COMPLETED"
    assert created_return.refund_method == "CASH"
    assert created_return.processed_by == "Cashier Sarah"

    # 3. API: List returns
    list_res = api_list_returns(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        db=db_session,
    )
    assert list_res.total >= 1
    assert any(r.id == created_return.id for r in list_res.items)

    # 4. API: Get return by ID
    single_res = api_get_return(
        return_id=created_return.id,
        organization_id=env["org"].id,
        db=db_session,
    )
    assert single_res.id == created_return.id
    assert single_res.return_number == created_return.return_number
    assert len(single_res.lines) == 1
