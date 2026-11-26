"""
Comprehensive Tests for Phase Eight: Stock Count & Physical Reconciliation Workflow.

Verifies all 15 scenarios:
1. Create stock count session initializes OPEN status and snapshots live ledger balances.
2. Create session for invalid store raises error.
3. Record counts updates draft quantities and transitions status to COUNTED.
4. Discrepancy classification NONE when physical count matches system balance.
5. Discrepancy classification SHRINKAGE when physical count < system balance.
6. Discrepancy classification SURPLUS when physical count > system balance.
7. Discrepancy classification GHOST_STOCK_PHANTOM when system > 0 but count is 0.
8. Discrepancy classification MISCLASSIFICATION when variances sum to 0 but buckets differ.
9. Review session re-snapshots live ledger balances against interim movements.
10. Manager commit posts atomic double-entry PHYSICAL_COUNT_ADJUSTMENT to ledger.
11. Manager commit with surplus and quarantined adjustments balances accurately.
12. Cannot edit or commit already committed session.
13. Cancel session transitions to CANCELLED and does not alter ledger balances.
14. Cross-tenant isolation enforced for session access and operations.
15. REST API integration: create, list, get, items, review, commit, cancel.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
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
    StockCountItem,
    StockCountSession,
    Store,
    StoreProduct,
    Supplier,
)
from app.schemas.inventory import MovementCreate, PostingSpec
from app.schemas.stock_count import (
    RecordCountItemsRequest,
    StockCountCommitRequest,
    StockCountItemInput,
    StockCountSessionCreate,
)
from app.services import stock_count_service
from app.services.ledger import get_stock_balance, record_movement
from app.api.stock_counts import (
    cancel_session as api_cancel_session,
    commit_session as api_commit_session,
    create_session as api_create_session,
    get_session as api_get_session,
    list_sessions as api_list_sessions,
    record_counts as api_record_counts,
    review_session as api_review_session,
)


@pytest.fixture
def db_session():
    """Create in-memory SQLite database with all tables including stock counts."""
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
    StockCountSession.__table__.create(bind=engine)
    StockCountItem.__table__.create(bind=engine)

    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def setup_retail_environment(db_session: Session):
    """Setup org, store, products, and initial stock balances."""
    org = Organization(name="Retail Master Corp", code="RMC")
    db_session.add(org)
    db_session.flush()

    store = Store(organization_id=org.id, store_code="STR-AUDIT-01", name="Indiranagar Flagship")
    db_session.add(store)
    db_session.flush()

    prod_rice = Product(organization_id=org.id, sku="SKU-RICE-1KG", name="Basmati Rice 1kg", base_selling_price=Decimal("120.000"), status="ACTIVE")
    prod_oil = Product(organization_id=org.id, sku="SKU-OIL-1L", name="Sunflower Oil 1L", base_selling_price=Decimal("180.000"), status="ACTIVE")
    prod_milk = Product(organization_id=org.id, sku="SKU-MILK-500ML", name="Fresh Milk 500ml", base_selling_price=Decimal("35.000"), is_perishable=True, status="ACTIVE")
    db_session.add_all([prod_rice, prod_oil, prod_milk])
    db_session.flush()

    bc_rice = ProductBarcode(organization_id=org.id, product_id=prod_rice.id, barcode="8901030111111", is_primary=True, is_active=True)
    bc_oil = ProductBarcode(organization_id=org.id, product_id=prod_oil.id, barcode="8901030222222", is_primary=True, is_active=True)
    bc_milk = ProductBarcode(organization_id=org.id, product_id=prod_milk.id, barcode="8901030333333", is_primary=True, is_active=True)
    db_session.add_all([bc_rice, bc_oil, bc_milk])

    sp1 = StoreProduct(organization_id=org.id, store_id=store.id, product_id=prod_rice.id, is_active=True)
    sp2 = StoreProduct(organization_id=org.id, store_id=store.id, product_id=prod_oil.id, is_active=True)
    sp3 = StoreProduct(organization_id=org.id, store_id=store.id, product_id=prod_milk.id, is_active=True)
    db_session.add_all([sp1, sp2, sp3])
    db_session.flush()

    # Initial inventory movements via GRN_RECEIPT
    now = datetime.now(timezone.utc)
    # Rice: 50 sellable
    record_movement(
        db=db_session,
        movement_in=MovementCreate(
            organization_id=org.id,
            store_id=store.id,
            product_id=prod_rice.id,
            movement_type=MovementType.GRN_RECEIPT,
            quantity_delta=Decimal("50.000"),
            postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("50.000"))],
            occurred_at=now,
            source_system="TEST",
            idempotency_key="INIT-RICE-50",
        ),
    )

    # Oil: 20 sellable, 2 quarantined (damaged during unload)
    record_movement(
        db=db_session,
        movement_in=MovementCreate(
            organization_id=org.id,
            store_id=store.id,
            product_id=prod_oil.id,
            movement_type=MovementType.GRN_RECEIPT,
            quantity_delta=Decimal("22.000"),
            postings=[
                PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("20.000")),
                PostingSpec(bucket_type=BucketType.QUARANTINED, quantity_delta=Decimal("2.000")),
            ],
            occurred_at=now,
            source_system="TEST",
            idempotency_key="INIT-OIL-22",
        ),
    )

    # Milk: 15 sellable
    record_movement(
        db=db_session,
        movement_in=MovementCreate(
            organization_id=org.id,
            store_id=store.id,
            product_id=prod_milk.id,
            movement_type=MovementType.GRN_RECEIPT,
            quantity_delta=Decimal("15.000"),
            postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("15.000"))],
            occurred_at=now,
            source_system="TEST",
            idempotency_key="INIT-MILK-15",
        ),
    )
    db_session.commit()

    return {
        "org": org,
        "store": store,
        "rice": prod_rice,
        "oil": prod_oil,
        "milk": prod_milk,
    }


def test_01_create_stock_count_session_initializes_open_and_snapshots_ledger(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
            counted_by="Lead Auditor Sarah",
            notes="Cycle count week 48",
        ),
    )
    assert session_res.id is not None
    assert session_res.status == "OPEN"
    assert session_res.session_code.startswith("CNT-")
    assert session_res.counted_by == "Lead Auditor Sarah"
    assert session_res.total_items_count == 3

    # Check snapshots
    rice_item = next(it for it in session_res.items if it.product_id == env["rice"].id)
    assert rice_item.system_sellable == Decimal("50.000")
    assert rice_item.system_quarantined == Decimal("0.000")
    assert rice_item.product_barcode == "8901030111111"

    oil_item = next(it for it in session_res.items if it.product_id == env["oil"].id)
    assert oil_item.system_sellable == Decimal("20.000")
    assert oil_item.system_quarantined == Decimal("2.000")


def test_02_create_session_for_invalid_store_raises_error(db_session, setup_retail_environment):
    env = setup_retail_environment
    fake_store_id = uuid.uuid4()
    with pytest.raises(ValueError, match="not found in this organization"):
        stock_count_service.create_stock_count_session(
            db=db_session,
            session_in=StockCountSessionCreate(
                organization_id=env["org"].id,
                store_id=fake_store_id,
            ),
        )


def test_03_record_counts_updates_draft_and_status_counted(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
        ),
    )

    updated = stock_count_service.record_count_items(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        req=RecordCountItemsRequest(
            items=[
                StockCountItemInput(
                    product_id=env["rice"].id,
                    counted_sellable=Decimal("48.000"),
                    counted_quarantined=Decimal("0.000"),
                    notes="Missing 2 packets",
                )
            ]
        ),
    )

    assert updated.status == "COUNTED"
    rice_item = next(it for it in updated.items if it.product_id == env["rice"].id)
    assert rice_item.counted_sellable == Decimal("48.000")
    assert rice_item.variance_sellable == Decimal("-2.000")
    assert rice_item.discrepancy_class == "SHRINKAGE"
    assert rice_item.notes == "Missing 2 packets"


def test_04_discrepancy_classification_none_when_balanced(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
        ),
    )

    updated = stock_count_service.record_count_items(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        req=RecordCountItemsRequest(
            items=[
                StockCountItemInput(
                    product_id=env["rice"].id,
                    counted_sellable=Decimal("50.000"),
                    counted_quarantined=Decimal("0.000"),
                )
            ]
        ),
    )

    rice_item = next(it for it in updated.items if it.product_id == env["rice"].id)
    assert rice_item.variance_sellable == Decimal("0.000")
    assert rice_item.variance_quarantined == Decimal("0.000")
    assert rice_item.discrepancy_class == "NONE"


def test_05_discrepancy_classification_shrinkage(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
        ),
    )

    updated = stock_count_service.record_count_items(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        req=RecordCountItemsRequest(
            items=[
                StockCountItemInput(
                    product_id=env["oil"].id,
                    counted_sellable=Decimal("17.000"),  # 3 missing
                    counted_quarantined=Decimal("2.000"),
                )
            ]
        ),
    )

    oil_item = next(it for it in updated.items if it.product_id == env["oil"].id)
    assert oil_item.variance_sellable == Decimal("-3.000")
    assert oil_item.discrepancy_class == "SHRINKAGE"


def test_06_discrepancy_classification_surplus(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
        ),
    )

    updated = stock_count_service.record_count_items(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        req=RecordCountItemsRequest(
            items=[
                StockCountItemInput(
                    product_id=env["rice"].id,
                    counted_sellable=Decimal("54.000"),  # 4 extra found
                    counted_quarantined=Decimal("0.000"),
                )
            ]
        ),
    )

    rice_item = next(it for it in updated.items if it.product_id == env["rice"].id)
    assert rice_item.variance_sellable == Decimal("4.000")
    assert rice_item.discrepancy_class == "SURPLUS"


def test_07_discrepancy_classification_ghost_stock_phantom(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
        ),
    )

    # System shows 15 units of milk, but auditor finds 0 on shelf and 0 in damaged!
    updated = stock_count_service.record_count_items(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        req=RecordCountItemsRequest(
            items=[
                StockCountItemInput(
                    product_id=env["milk"].id,
                    counted_sellable=Decimal("0.000"),
                    counted_quarantined=Decimal("0.000"),
                )
            ]
        ),
    )

    milk_item = next(it for it in updated.items if it.product_id == env["milk"].id)
    assert milk_item.system_sellable == Decimal("15.000")
    assert milk_item.counted_sellable == Decimal("0.000")
    assert milk_item.discrepancy_class == "GHOST_STOCK_PHANTOM"


def test_08_discrepancy_classification_misclassification(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
        ),
    )

    # Rice was 50 sellable, 0 quarantined.
    # Auditor finds 45 sellable, but 5 damaged packets in backroom: total is 50, but condition drifted!
    updated = stock_count_service.record_count_items(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        req=RecordCountItemsRequest(
            items=[
                StockCountItemInput(
                    product_id=env["rice"].id,
                    counted_sellable=Decimal("45.000"),
                    counted_quarantined=Decimal("5.000"),
                )
            ]
        ),
    )

    rice_item = next(it for it in updated.items if it.product_id == env["rice"].id)
    assert rice_item.variance_sellable == Decimal("-5.000")
    assert rice_item.variance_quarantined == Decimal("5.000")
    assert rice_item.discrepancy_class == "MISCLASSIFICATION"


def test_09_review_session_re_snapshots_live_ledger(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
        ),
    )

    # Record physical count of 45 for rice
    stock_count_service.record_count_items(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        req=RecordCountItemsRequest(
            items=[StockCountItemInput(product_id=env["rice"].id, counted_sellable=Decimal("45.000"))]
        ),
    )

    # An interim POS sale occurs: 5 units of rice sold
    record_movement(
        db=db_session,
        movement_in=MovementCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
            product_id=env["rice"].id,
            movement_type=MovementType.SALE,
            quantity_delta=Decimal("-5.000"),
            postings=[PostingSpec(bucket_type=BucketType.SELLABLE, quantity_delta=Decimal("-5.000"))],
            occurred_at=datetime.now(timezone.utc),
            source_system="POS",
            idempotency_key="INTERIM-SALE-RICE-5",
        ),
    )
    db_session.commit()

    # Review session: system sellable should now be 45 (not 50)
    reviewed = stock_count_service.review_stock_count_session(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
    )
    assert reviewed.status == "REVIEWED"
    rice_item = next(it for it in reviewed.items if it.product_id == env["rice"].id)
    assert rice_item.system_sellable == Decimal("45.000")
    assert rice_item.counted_sellable == Decimal("45.000")
    assert rice_item.variance_sellable == Decimal("0.000")
    assert rice_item.discrepancy_class == "NONE"


def test_10_manager_commit_posts_atomic_ledger_adjustments(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
        ),
    )

    # Physical count: Rice has 47 units (3 units shrinkage)
    stock_count_service.record_count_items(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        req=RecordCountItemsRequest(
            items=[
                StockCountItemInput(product_id=env["rice"].id, counted_sellable=Decimal("47.000")),
                StockCountItemInput(product_id=env["oil"].id, counted_sellable=Decimal("20.000"), counted_quarantined=Decimal("2.000")),
                StockCountItemInput(product_id=env["milk"].id, counted_sellable=Decimal("15.000")),
            ]
        ),
    )

    # Manager commits the count session
    committed = stock_count_service.commit_stock_count_session(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        commit_req=StockCountCommitRequest(
            approved_by="Store Manager Ramesh",
            notes="Shrinkage approved following floor check",
        ),
    )

    assert committed.status == "COMMITTED"
    assert committed.approved_by == "Store Manager Ramesh"
    assert committed.completed_at is not None

    # Verify live ledger balance is now exactly 47.000!
    new_bal = get_stock_balance(db_session, env["org"].id, env["store"].id, env["rice"].id)
    assert new_bal.sellable == Decimal("47.000")

    # Verify ledger movement recorded with PHYSICAL_COUNT_ADJUSTMENT
    movements = db_session.execute(
        select(InventoryMovement).where(
            InventoryMovement.organization_id == env["org"].id,
            InventoryMovement.store_id == env["store"].id,
            InventoryMovement.product_id == env["rice"].id,
            InventoryMovement.movement_type == MovementType.PHYSICAL_COUNT_ADJUSTMENT,
        )
    ).scalars().all()
    assert len(movements) == 1
    assert movements[0].quantity_delta == Decimal("-3.000")
    assert movements[0].source_system == "STOCK_COUNT_AUDIT"
    assert movements[0].external_document_id == committed.session_code


def test_11_manager_commit_with_surplus_and_quarantined_adjustments(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
        ),
    )

    # Physical count: Oil has 24 sellable (+4 surplus) and 3 quarantined (+1 surplus)
    stock_count_service.record_count_items(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        req=RecordCountItemsRequest(
            items=[
                StockCountItemInput(
                    product_id=env["oil"].id,
                    counted_sellable=Decimal("24.000"),
                    counted_quarantined=Decimal("3.000"),
                )
            ]
        ),
    )

    stock_count_service.commit_stock_count_session(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        commit_req=StockCountCommitRequest(approved_by="Auditor General"),
    )

    # Verify balances updated in ledger
    oil_bal = get_stock_balance(db_session, env["org"].id, env["store"].id, env["oil"].id)
    assert oil_bal.sellable == Decimal("24.000")
    assert oil_bal.quarantined == Decimal("3.000")


def test_12_cannot_edit_or_commit_already_committed_session(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
        ),
    )

    stock_count_service.commit_stock_count_session(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        commit_req=StockCountCommitRequest(approved_by="Manager"),
    )

    # Attempt to record counts on committed session must fail
    with pytest.raises(ValueError, match="Cannot edit counts for session in status COMMITTED"):
        stock_count_service.record_count_items(
            db=db_session,
            org_id=env["org"].id,
            session_id=session_res.id,
            req=RecordCountItemsRequest(
                items=[StockCountItemInput(product_id=env["rice"].id, counted_sellable=Decimal("10.000"))]
            ),
        )

    # Attempt to re-commit must fail
    with pytest.raises(ValueError, match="has already been committed"):
        stock_count_service.commit_stock_count_session(
            db=db_session,
            org_id=env["org"].id,
            session_id=session_res.id,
            commit_req=StockCountCommitRequest(approved_by="Manager"),
        )


def test_13_cancel_session_does_not_alter_ledger(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
        ),
    )

    # Record count with severe discrepancy
    stock_count_service.record_count_items(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
        req=RecordCountItemsRequest(
            items=[StockCountItemInput(product_id=env["rice"].id, counted_sellable=Decimal("5.000"))]
        ),
    )

    # Cancel session
    cancelled = stock_count_service.cancel_stock_count_session(
        db=db_session,
        org_id=env["org"].id,
        session_id=session_res.id,
    )
    assert cancelled.status == "CANCELLED"

    # Verify ledger balance is still untouched (50.000)
    bal = get_stock_balance(db_session, env["org"].id, env["store"].id, env["rice"].id)
    assert bal.sellable == Decimal("50.000")


def test_14_cross_tenant_isolation_enforced(db_session, setup_retail_environment):
    env = setup_retail_environment
    session_res = stock_count_service.create_stock_count_session(
        db=db_session,
        session_in=StockCountSessionCreate(
            organization_id=env["org"].id,
            store_id=env["store"].id,
        ),
    )

    other_org = Organization(name="Competitor Retail", code="COMP")
    db_session.add(other_org)
    db_session.commit()

    # Attempt to access session under other org must fail
    with pytest.raises(ValueError, match="not found in this organization"):
        stock_count_service.get_stock_count_session(
            db=db_session,
            org_id=other_org.id,
            session_id=session_res.id,
        )


def test_15_api_endpoints_integration(db_session, setup_retail_environment):
    env = setup_retail_environment

    # 1. API Create Session
    create_payload = StockCountSessionCreate(
        organization_id=env["org"].id,
        store_id=env["store"].id,
        counted_by="API Auditor",
    )
    api_created = api_create_session(payload=create_payload, db=db_session)
    assert api_created.id is not None
    assert api_created.status == "OPEN"

    # 2. API List Sessions
    listed = api_list_sessions(organization_id=env["org"].id, store_id=env["store"].id, db=db_session)
    assert listed.total >= 1

    # 3. API Get Session
    fetched = api_get_session(session_id=api_created.id, organization_id=env["org"].id, db=db_session)
    assert fetched.id == api_created.id

    # 4. API Record Items
    items_payload = RecordCountItemsRequest(
        items=[
            StockCountItemInput(
                product_id=env["rice"].id,
                counted_sellable=Decimal("49.000"),
                counted_quarantined=Decimal("0.000"),
            )
        ]
    )
    recorded = api_record_counts(
        session_id=api_created.id,
        payload=items_payload,
        organization_id=env["org"].id,
        db=db_session,
    )
    assert recorded.status == "COUNTED"

    # 5. API Review Session
    reviewed = api_review_session(
        session_id=api_created.id,
        organization_id=env["org"].id,
        db=db_session,
    )
    assert reviewed.status == "REVIEWED"

    # 6. API Commit Session
    commit_payload = StockCountCommitRequest(
        approved_by="API Manager",
        notes="Reconciled via API",
    )
    committed = api_commit_session(
        session_id=api_created.id,
        payload=commit_payload,
        organization_id=env["org"].id,
        db=db_session,
    )
    assert committed.status == "COMMITTED"
    assert committed.approved_by == "API Manager"

    # Verify inventory in ledger
    bal = get_stock_balance(db_session, env["org"].id, env["store"].id, env["rice"].id)
    assert bal.sellable == Decimal("49.000")

    # 7. API Cancel Session (test on a fresh session)
    fresh_session = api_create_session(
        payload=StockCountSessionCreate(organization_id=env["org"].id, store_id=env["store"].id),
        db=db_session,
    )
    cancelled = api_cancel_session(
        session_id=fresh_session.id,
        organization_id=env["org"].id,
        db=db_session,
    )
    assert cancelled.status == "CANCELLED"
