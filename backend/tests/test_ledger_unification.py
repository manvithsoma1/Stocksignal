"""
Tests for Phase Seven: Single Source of Inventory Truth & Ledger Unification.

Verifies:
1. Store stock balance summary across multiple products with valuation.
2. Filtering by search query (SKU, product name).
3. Filtering by low_stock_only.
4. Correct stock statuses (IN_STOCK, LOW_STOCK, OUT_OF_STOCK).
5. Ledger integrity auditor reports HEALTHY and 100% balanced entries.
6. Ledger integrity auditor catches and reports imbalances if posting deltas diverge.
7. Movement history filtering by movement_type.
8. Movement history filtering by document search.
9. Stock reclassification (SELLABLE -> QUARANTINED) preserves net physical stock.
10. Reverse reclassification (QUARANTINED -> SELLABLE).
11. Reclassification with insufficient bucket stock rejected.
12. Store overview API reflects unified ledger figures.
13. Cross-tenant store summary isolation.
14. REST API GET /balances/store integration.
15. REST API GET /integrity integration.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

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
from app.schemas.inventory import (
    MovementCreate,
    PostingSpec,
    ReclassifyCreate,
)
from app.services import ledger
from app.api.inventory import (
    check_ledger_integrity as api_check_integrity,
    get_history as api_get_history,
    get_store_stock_summary as api_get_store_stock_summary,
    record_reclassify as api_record_reclassify,
)
from app.api.decision_support import get_store_overview as api_get_overview


@pytest.fixture
def db_session():
    """Create in-memory SQLite database with all tables."""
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
def setup_truth_env(db_session: Session):
    """Seed test environment with org, store, and products with different inventory states."""
    org = Organization(id=uuid.uuid4(), code="ORG-TRUTH-01", name="Single Truth Retail")
    db_session.add(org)
    db_session.flush()

    store = Store(id=uuid.uuid4(), organization_id=org.id, store_code="STR-TRUTH-01", name="Truth Flagship")
    db_session.add(store)
    db_session.flush()

    # Product 1: In Stock (sellable = 20)
    p1 = Product(
        id=uuid.uuid4(),
        organization_id=org.id,
        sku="SKU-RICE-5KG",
        name="Basmati Rice 5kg",
        category="Grains",
        unit_of_measure="kg",
        base_purchase_price=Decimal("200.000"),
        base_selling_price=Decimal("300.000"),
        tax_rate_pct=Decimal("5.00"),
    )
    # Product 2: Low Stock (reorder_level = 10, sellable = 5)
    p2 = Product(
        id=uuid.uuid4(),
        organization_id=org.id,
        sku="SKU-OIL-1L",
        name="Sunflower Oil 1L",
        category="Oils",
        unit_of_measure="L",
        base_purchase_price=Decimal("110.000"),
        base_selling_price=Decimal("140.000"),
        tax_rate_pct=Decimal("5.00"),
    )
    # Product 3: Out of Stock (sellable = 0)
    p3 = Product(
        id=uuid.uuid4(),
        organization_id=org.id,
        sku="SKU-SUGAR-1KG",
        name="Organic Sugar 1kg",
        category="Grains",
        unit_of_measure="kg",
        base_purchase_price=Decimal("40.000"),
        base_selling_price=Decimal("55.000"),
        tax_rate_pct=Decimal("0.00"),
    )
    db_session.add_all([p1, p2, p3])
    db_session.flush()

    # Store product mappings with reorder levels
    sp1 = StoreProduct(
        organization_id=org.id,
        store_id=store.id,
        product_id=p1.id,
        reorder_level=Decimal("5.000"),
        target_stock_level=Decimal("30.000"),
    )
    sp2 = StoreProduct(
        organization_id=org.id,
        store_id=store.id,
        product_id=p2.id,
        reorder_level=Decimal("10.000"),
        target_stock_level=Decimal("25.000"),
    )
    sp3 = StoreProduct(
        organization_id=org.id,
        store_id=store.id,
        product_id=p3.id,
        reorder_level=Decimal("15.000"),
        target_stock_level=Decimal("40.000"),
    )
    db_session.add_all([sp1, sp2, sp3])
    db_session.flush()

    # Seed primary barcode for P1
    bc1 = ProductBarcode(
        id=uuid.uuid4(),
        organization_id=org.id,
        product_id=p1.id,
        barcode="8901234567890",
        is_primary=True,
    )
    db_session.add(bc1)

    # Post initial ledger movements
    now_utc = datetime.now(timezone.utc)
    # P1: 20 units received via GRN
    ledger.record_movement(
        db_session,
        MovementCreate(
            organization_id=org.id,
            store_id=store.id,
            product_id=p1.id,
            movement_type=MovementType.GRN_RECEIPT,
            quantity_delta=Decimal("20.000"),
            occurred_at=now_utc - timedelta(hours=2),
            source_system="GRN",
            external_document_id="GRN-20261126-0001",
            idempotency_key=f"GRN-{p1.id}",
            notes="Initial receipt P1",
            postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("20.000"))],
        ),
    )
    # P2: 10 units received, 5 sold via POS (net 5)
    ledger.record_movement(
        db_session,
        MovementCreate(
            organization_id=org.id,
            store_id=store.id,
            product_id=p2.id,
            movement_type=MovementType.GRN_RECEIPT,
            quantity_delta=Decimal("10.000"),
            occurred_at=now_utc - timedelta(hours=3),
            source_system="GRN",
            external_document_id="GRN-20261126-0002",
            idempotency_key=f"GRN-{p2.id}",
            notes="Initial receipt P2",
            postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("10.000"))],
        ),
    )
    ledger.record_movement(
        db_session,
        MovementCreate(
            organization_id=org.id,
            store_id=store.id,
            product_id=p2.id,
            movement_type=MovementType.SALE,
            quantity_delta=Decimal("-5.000"),
            occurred_at=now_utc - timedelta(hours=1),
            source_system="POS",
            external_document_id="INV-20261126-0001",
            idempotency_key=f"SALE-{p2.id}",
            notes="POS Sale P2",
            postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("-5.000"))],
        ),
    )
    # P3: has 0 movements -> out of stock
    db_session.commit()

    return {
        "org": org,
        "store": store,
        "p1": p1,
        "p2": p2,
        "p3": p3,
        "sp1": sp1,
        "sp2": sp2,
        "sp3": sp3,
    }


def test_01_store_stock_summary_quantities_and_valuation(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    summary = ledger.get_store_stock_summary(
        db=db_session,
        organization_id=env["org"].id,
        store_id=env["store"].id,
    )
    assert summary.total_skus == 3
    assert summary.in_stock_skus == 1   # p1 (20 units)
    assert summary.low_stock_skus == 1  # p2 (5 units <= 10 reorder)
    assert summary.out_of_stock_skus == 1  # p3 (0 units)

    assert summary.total_sellable_units == Decimal("25.000")  # 20 + 5
    assert summary.total_quarantined_units == Decimal("0.000")
    assert summary.total_physical_units == Decimal("25.000")

    # Valuation: p1 (20 * 200 = 4000) + p2 (5 * 110 = 550) = 4550.000
    assert summary.total_inventory_valuation == Decimal("4550.000")


def test_02_store_stock_summary_search_filtering(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    # Search by SKU
    res = ledger.get_store_stock_summary(
        db=db_session,
        organization_id=env["org"].id,
        store_id=env["store"].id,
        search="OIL",
    )
    assert len(res.items) == 1
    assert res.items[0].sku == "SKU-OIL-1L"

    # Search by Name
    res2 = ledger.get_store_stock_summary(
        db=db_session,
        organization_id=env["org"].id,
        store_id=env["store"].id,
        search="Rice",
    )
    assert len(res2.items) == 1
    assert res2.items[0].sku == "SKU-RICE-5KG"
    assert res2.items[0].barcode == "8901234567890"


def test_03_store_stock_summary_low_stock_filter(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    res = ledger.get_store_stock_summary(
        db=db_session,
        organization_id=env["org"].id,
        store_id=env["store"].id,
        low_stock_only=True,
    )
    # Should include P2 (LOW_STOCK) and P3 (OUT_OF_STOCK)
    skus = [i.sku for i in res.items]
    assert "SKU-OIL-1L" in skus
    assert "SKU-SUGAR-1KG" in skus
    assert "SKU-RICE-5KG" not in skus


def test_04_ledger_integrity_auditor_healthy(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    audit = ledger.verify_ledger_integrity(
        db=db_session,
        organization_id=env["org"].id,
        store_id=env["store"].id,
    )
    assert audit.status == "HEALTHY"
    assert audit.total_movements == 3
    assert audit.total_postings == 3
    assert audit.balanced_movements == 3
    assert audit.imbalanced_movements == 0
    assert len(audit.imbalance_details) == 0


def test_05_ledger_integrity_auditor_flags_discrepancy(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    # In SQLite (without Postgres triggers), manually create an imbalanced movement to test detection
    bad_mv_id = uuid.uuid4()
    bad_mv = InventoryMovement(
        id=bad_mv_id,
        organization_id=env["org"].id,
        store_id=env["store"].id,
        product_id=env["p1"].id,
        movement_type=MovementType.ADJUSTMENT_CORRECTION,
        quantity_delta=Decimal("10.000"),
        occurred_at=datetime.now(timezone.utc),
        source_system="TEST_ANOMALY",
        idempotency_key="ANOMALY-001",
    )
    # Posting is only 8.000 instead of 10.000
    bad_post = InventoryMovementPosting(
        id=uuid.uuid4(),
        organization_id=env["org"].id,
        movement_id=bad_mv_id,
        bucket_type=BucketType.SELLABLE,
        quantity_delta=Decimal("8.000"),
    )
    db_session.add(bad_mv)
    db_session.add(bad_post)
    db_session.commit()

    audit = ledger.verify_ledger_integrity(
        db=db_session,
        organization_id=env["org"].id,
        store_id=env["store"].id,
    )
    assert audit.status == "DISCREPANCY"
    assert audit.imbalanced_movements == 1
    assert "does not equal movement delta" in audit.imbalance_details[0]["error"]


def test_06_movement_history_filtering_by_type(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    # Filter by SALE
    sales = ledger.get_movement_history(
        db=db_session,
        organization_id=env["org"].id,
        store_id=env["store"].id,
        movement_type="SALE",
    )
    assert len(sales) == 1
    assert sales[0].movement_type == MovementType.SALE
    assert sales[0].external_document_id == "INV-20261126-0001"

    # Filter by GRN_RECEIPT
    grns = ledger.get_movement_history(
        db=db_session,
        organization_id=env["org"].id,
        store_id=env["store"].id,
        movement_type="GRN_RECEIPT",
    )
    assert len(grns) == 2


def test_07_movement_history_filtering_by_search(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    matches = ledger.get_movement_history(
        db=db_session,
        organization_id=env["org"].id,
        store_id=env["store"].id,
        search="0002",  # matches GRN-20261126-0002
    )
    assert len(matches) == 1
    assert matches[0].external_document_id == "GRN-20261126-0002"


def test_08_reclassify_sellable_to_quarantined(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    # P1 currently has 20 sellable, 0 quarantined
    bal_before = ledger.get_stock_balance(db_session, env["org"].id, env["store"].id, env["p1"].id)
    assert bal_before.sellable == Decimal("20.000")
    assert bal_before.quarantined == Decimal("0.000")

    # Reclassify 5 units from SELLABLE to QUARANTINED
    payload = ReclassifyCreate(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        product_id=env["p1"].id,
        from_bucket=BucketType.SELLABLE,
        to_bucket=BucketType.QUARANTINED,
        quantity=Decimal("5.000"),
        idempotency_key=f"RECLASS-{uuid.uuid4()}",
        source_system="FLOOR_INSPECTION",
        notes="Damaged packaging moved to quarantine",
    )
    mv = ledger.record_reclassify(db_session, payload)
    db_session.commit()

    assert mv.movement_type == MovementType.RECLASSIFY
    assert mv.quantity_delta == Decimal("0.000")

    # Sellable should be 15, quarantined should be 5, physical remains 20
    bal_after = ledger.get_stock_balance(db_session, env["org"].id, env["store"].id, env["p1"].id)
    assert bal_after.sellable == Decimal("15.000")
    assert bal_after.quarantined == Decimal("5.000")
    assert bal_after.physical == Decimal("20.000")


def test_09_reverse_reclassify_quarantined_to_sellable(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    # First reclassify 5 to quarantined
    p1_id = env["p1"].id
    ledger.record_reclassify(
        db_session,
        ReclassifyCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
            product_id=p1_id,
            from_bucket=BucketType.SELLABLE,
            to_bucket=BucketType.QUARANTINED,
            quantity=Decimal("5.000"),
            idempotency_key=f"REC1-{uuid.uuid4()}",
            source_system="TEST",
        ),
    )
    db_session.commit()

    # Now inspection passes: restore 2 units back from QUARANTINED to SELLABLE
    ledger.record_reclassify(
        db_session,
        ReclassifyCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
            product_id=p1_id,
            from_bucket=BucketType.QUARANTINED,
            to_bucket=BucketType.SELLABLE,
            quantity=Decimal("2.000"),
            idempotency_key=f"REC2-{uuid.uuid4()}",
            source_system="QC_PASSED",
        ),
    )
    db_session.commit()

    bal = ledger.get_stock_balance(db_session, env["org"].id, env["store"].id, p1_id)
    # 20 - 5 + 2 = 17 sellable; 5 - 2 = 3 quarantined
    assert bal.sellable == Decimal("17.000")
    assert bal.quarantined == Decimal("3.000")
    assert bal.physical == Decimal("20.000")


def test_10_reclassify_insufficient_stock_rejected(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    # P1 has 0 quarantined, attempting to move 1 unit from quarantined to sellable must fail
    with pytest.raises(ledger.InsufficientStockError):
        ledger.record_reclassify(
            db_session,
            ReclassifyCreate(
                organization_id=env["org"].id,
                store_id=env["store"].id,
                product_id=env["p1"].id,
                from_bucket=BucketType.QUARANTINED,
                to_bucket=BucketType.SELLABLE,
                quantity=Decimal("1.000"),
                idempotency_key=f"REC-FAIL-{uuid.uuid4()}",
                source_system="TEST",
            ),
        )


def test_11_overview_api_unifies_ledger_figures(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    overview = api_get_overview(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        db=db_session,
    )
    assert overview["total_sellable_units"] == 25.0
    assert overview["total_quarantined_units"] == 0.0
    assert overview["total_physical_units"] == 25.0
    assert overview["total_inventory_valuation"] == 4550.0
    assert overview["out_of_stock_count"] == 1
    assert overview["low_stock_count"] == 1


def test_12_cross_tenant_isolation(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    other_org = Organization(id=uuid.uuid4(), code="ORG-OTHER", name="Other Org")
    db_session.add(other_org)
    db_session.flush()

    res = ledger.get_store_stock_summary(
        db=db_session,
        organization_id=other_org.id,
        store_id=env["store"].id,
    )
    # Should find 0 SKUs for a different organization
    assert res.total_skus == 0
    assert len(res.items) == 0


def test_13_api_balances_store_endpoint(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    res = api_get_store_stock_summary(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        search=None,
        low_stock_only=False,
        limit=50,
        offset=0,
        db=db_session,
    )
    assert res.total_skus == 3
    assert len(res.items) == 3
    assert res.total_sellable_units == Decimal("25.000")


def test_14_api_integrity_endpoint(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    res = api_check_integrity(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        db=db_session,
    )
    assert res.status == "HEALTHY"
    assert res.balanced_movements == 3


def test_15_api_reclassify_endpoint(db_session: Session, setup_truth_env: dict):
    env = setup_truth_env
    req = ReclassifyCreate(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        product_id=env["p1"].id,
        from_bucket=BucketType.SELLABLE,
        to_bucket=BucketType.QUARANTINED,
        quantity=Decimal("3.000"),
        idempotency_key=f"API-REC-{uuid.uuid4()}",
        source_system="API_TEST",
    )
    mv = api_record_reclassify(payload=req, db=db_session)
    assert mv.movement_type == MovementType.RECLASSIFY

    bal = ledger.get_stock_balance(db_session, env["org"].id, env["store"].id, env["p1"].id)
    assert bal.sellable == Decimal("17.000")
    assert bal.quarantined == Decimal("3.000")
