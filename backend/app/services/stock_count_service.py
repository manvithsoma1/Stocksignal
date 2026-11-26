"""
Stock Count and Physical Reconciliation Service (Phase Eight).

Manages physical stock counting sessions, discrepancy classification,
and manager-approved atomic double-entry ledger adjustments:
- SHRINKAGE: physical count < system balance (missing/stolen/broken stock)
- SURPLUS: physical count > system balance (unrecorded receipt/misplacement)
- GHOST_STOCK_PHANTOM: system shows positive stock but physical count is zero
- MISCLASSIFICATION: sellable and quarantined offset each other (condition mismatch)
- NONE: physical count matches system balance
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.core import (
    BucketType,
    MovementType,
    Product,
    ProductBarcode,
    StockCountItem,
    StockCountSession,
    Store,
    StoreProduct,
)
from app.schemas.inventory import MovementCreate, PostingSpec
from app.schemas.stock_count import (
    RecordCountItemsRequest,
    StockCountCommitRequest,
    StockCountItemInput,
    StockCountItemResponse,
    StockCountSessionCreate,
    StockCountSessionResponse,
)
from app.services.ledger import get_stock_balance, record_movement


def _generate_session_code() -> str:
    """Generate human-readable stock count session code: CNT-YYYYMMDD-XXXX."""
    today_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = uuid.uuid4().hex[:4].upper()
    return f"CNT-{today_str}-{suffix}"


def _classify_discrepancy(
    system_sellable: Decimal,
    system_quarantined: Decimal,
    counted_sellable: Decimal,
    counted_quarantined: Decimal,
    var_sellable: Decimal,
    var_quarantined: Decimal,
) -> str:
    """
    Classify inventory discrepancy into retail intelligence categories:
    - NONE: Both variances are 0.
    - GHOST_STOCK_PHANTOM: System recorded positive sellable stock, but count found zero total units.
    - MISCLASSIFICATION: Variance sums to 0 but buckets differ (e.g. damaged stock not logged).
    - SHRINKAGE: Net deficit in inventory.
    - SURPLUS: Net surplus in inventory.
    """
    if var_sellable == Decimal("0.000") and var_quarantined == Decimal("0.000"):
        return "NONE"

    if (
        system_sellable > Decimal("0.000")
        and counted_sellable == Decimal("0.000")
        and system_quarantined == Decimal("0.000")
        and counted_quarantined == Decimal("0.000")
    ):
        return "GHOST_STOCK_PHANTOM"

    if (
        var_sellable < Decimal("0.000")
        and var_quarantined > Decimal("0.000")
        and (var_sellable + var_quarantined == Decimal("0.000"))
    ):
        return "MISCLASSIFICATION"

    if (
        var_quarantined < Decimal("0.000")
        and var_sellable > Decimal("0.000")
        and (var_sellable + var_quarantined == Decimal("0.000"))
    ):
        return "MISCLASSIFICATION"

    total_variance = var_sellable + var_quarantined
    if total_variance < Decimal("0.000") or var_sellable < Decimal("0.000") or var_quarantined < Decimal("0.000"):
        return "SHRINKAGE"

    return "SURPLUS"


def _format_item_response(item: StockCountItem) -> StockCountItemResponse:
    primary_barcode: Optional[str] = None
    if item.product and hasattr(item.product, "barcodes") and item.product.barcodes:
        primary_bc = next((b for b in item.product.barcodes if b.is_primary and b.is_active), None)
        if not primary_bc and len(item.product.barcodes) > 0:
            primary_bc = item.product.barcodes[0]
        if primary_bc:
            primary_barcode = primary_bc.barcode

    return StockCountItemResponse(
        id=item.id,
        organization_id=item.organization_id,
        session_id=item.session_id,
        product_id=item.product_id,
        product_sku=item.product.sku if item.product else None,
        product_name=item.product.name if item.product else None,
        product_barcode=primary_barcode,
        batch_id=item.batch_id,
        system_sellable=item.system_sellable,
        system_quarantined=item.system_quarantined,
        counted_sellable=item.counted_sellable,
        counted_quarantined=item.counted_quarantined,
        variance_sellable=item.variance_sellable,
        variance_quarantined=item.variance_quarantined,
        discrepancy_class=item.discrepancy_class,
        notes=item.notes,
        created_at=item.created_at,
    )


def _format_session_response(session: StockCountSession) -> StockCountSessionResponse:
    items_formatted = [_format_item_response(it) for it in session.items]
    discrepancy_count = sum(1 for it in session.items if it.discrepancy_class != "NONE")

    return StockCountSessionResponse(
        id=session.id,
        organization_id=session.organization_id,
        store_id=session.store_id,
        session_code=session.session_code,
        status=session.status,
        counted_by=session.counted_by,
        approved_by=session.approved_by,
        notes=session.notes,
        created_at=session.created_at,
        completed_at=session.completed_at,
        total_items_count=len(session.items),
        discrepancy_count=discrepancy_count,
        items=items_formatted,
    )


def create_stock_count_session(
    db: Session,
    session_in: StockCountSessionCreate,
) -> StockCountSessionResponse:
    """
    Create a new stock count session for a store.
    Pre-populates count items from all active products for the store,
    taking an initial snapshot of current live ledger balances.
    """
    org_id = session_in.organization_id
    store_id = session_in.store_id

    # 1. Verify store exists
    store = db.execute(
        select(Store).where(Store.organization_id == org_id, Store.id == store_id)
    ).scalar_one_or_none()
    if not store:
        raise ValueError(f"Store {store_id} not found in this organization")

    # 2. Generate session
    session_code = _generate_session_code()
    session = StockCountSession(
        organization_id=org_id,
        store_id=store_id,
        session_code=session_code,
        status="OPEN",
        counted_by=session_in.counted_by or "Inventory Auditor",
        notes=session_in.notes,
    )
    db.add(session)
    db.flush()

    # 3. Find all products associated with this store (or active products in org)
    store_prods = db.execute(
        select(StoreProduct)
        .where(
            StoreProduct.organization_id == org_id,
            StoreProduct.store_id == store_id,
            StoreProduct.is_active == True,
        )
    ).scalars().all()

    product_ids: List[uuid.UUID] = [sp.product_id for sp in store_prods]
    if not product_ids:
        # Fallback to all active products in org
        all_prods = db.execute(
            select(Product.id).where(
                Product.organization_id == org_id,
                Product.status == "ACTIVE",
            )
        ).scalars().all()
        product_ids = list(all_prods)

    # 4. Snapshot current balances and populate initial stock count items
    for pid in product_ids:
        bal = get_stock_balance(db, org_id, store_id, pid)
        item = StockCountItem(
            organization_id=org_id,
            session_id=session.id,
            product_id=pid,
            system_sellable=bal.sellable,
            system_quarantined=bal.quarantined,
            counted_sellable=Decimal("0.000"),
            counted_quarantined=Decimal("0.000"),
            variance_sellable=-bal.sellable,  # Initially, if counted is 0, variance is -system
            variance_quarantined=-bal.quarantined,
            discrepancy_class="NONE" if bal.sellable == 0 and bal.quarantined == 0 else "SHRINKAGE",
            notes=None,
        )
        db.add(item)

    db.commit()
    db.refresh(session)
    return get_stock_count_session(db, org_id, session.id)


def record_count_items(
    db: Session,
    org_id: uuid.UUID,
    session_id: uuid.UUID,
    req: RecordCountItemsRequest,
) -> StockCountSessionResponse:
    """
    Record or update physical count quantities for items in an OPEN or COUNTED session.
    """
    session = db.execute(
        select(StockCountSession)
        .options(
            selectinload(StockCountSession.items).selectinload(StockCountItem.product).selectinload(Product.barcodes)
        )
        .where(
            StockCountSession.organization_id == org_id,
            StockCountSession.id == session_id,
        )
    ).scalar_one_or_none()

    if not session:
        raise ValueError(f"Stock count session {session_id} not found")
    if session.status in ("COMMITTED", "CANCELLED"):
        raise ValueError(f"Cannot edit counts for session in status {session.status}")

    # Build lookup of existing items by product_id
    item_map = {it.product_id: it for it in session.items}

    for input_it in req.items:
        if input_it.product_id in item_map:
            item = item_map[input_it.product_id]
            item.counted_sellable = input_it.counted_sellable
            item.counted_quarantined = input_it.counted_quarantined
            item.batch_id = input_it.batch_id or item.batch_id
            if input_it.notes is not None:
                item.notes = input_it.notes
            item.variance_sellable = item.counted_sellable - item.system_sellable
            item.variance_quarantined = item.counted_quarantined - item.system_quarantined
            item.discrepancy_class = _classify_discrepancy(
                item.system_sellable,
                item.system_quarantined,
                item.counted_sellable,
                item.counted_quarantined,
                item.variance_sellable,
                item.variance_quarantined,
            )
        else:
            # New product added during audit count (e.g. found on shelf via barcode scan)
            bal = get_stock_balance(db, org_id, session.store_id, input_it.product_id)
            var_sell = input_it.counted_sellable - bal.sellable
            var_quar = input_it.counted_quarantined - bal.quarantined
            d_class = _classify_discrepancy(
                bal.sellable,
                bal.quarantined,
                input_it.counted_sellable,
                input_it.counted_quarantined,
                var_sell,
                var_quar,
            )
            new_item = StockCountItem(
                organization_id=org_id,
                session_id=session.id,
                product_id=input_it.product_id,
                batch_id=input_it.batch_id,
                system_sellable=bal.sellable,
                system_quarantined=bal.quarantined,
                counted_sellable=input_it.counted_sellable,
                counted_quarantined=input_it.counted_quarantined,
                variance_sellable=var_sell,
                variance_quarantined=var_quar,
                discrepancy_class=d_class,
                notes=input_it.notes,
            )
            db.add(new_item)
            item_map[input_it.product_id] = new_item

    session.status = "COUNTED"
    db.commit()
    db.refresh(session)
    return get_stock_count_session(db, org_id, session_id)


def review_stock_count_session(
    db: Session,
    org_id: uuid.UUID,
    session_id: uuid.UUID,
) -> StockCountSessionResponse:
    """
    Review session: refreshes system balances against live ledger,
    recalculates variances and reclassifies all discrepancies.
    Transitions status to REVIEWED.
    """
    session = db.execute(
        select(StockCountSession)
        .options(
            selectinload(StockCountSession.items).selectinload(StockCountItem.product).selectinload(Product.barcodes)
        )
        .where(
            StockCountSession.organization_id == org_id,
            StockCountSession.id == session_id,
        )
    ).scalar_one_or_none()

    if not session:
        raise ValueError(f"Stock count session {session_id} not found")
    if session.status in ("COMMITTED", "CANCELLED"):
        raise ValueError(f"Cannot review session in status {session.status}")

    for item in session.items:
        # Refresh current live system balance
        bal = get_stock_balance(db, org_id, session.store_id, item.product_id)
        item.system_sellable = bal.sellable
        item.system_quarantined = bal.quarantined
        item.variance_sellable = item.counted_sellable - item.system_sellable
        item.variance_quarantined = item.counted_quarantined - item.system_quarantined
        item.discrepancy_class = _classify_discrepancy(
            item.system_sellable,
            item.system_quarantined,
            item.counted_sellable,
            item.counted_quarantined,
            item.variance_sellable,
            item.variance_quarantined,
        )

    session.status = "REVIEWED"
    db.commit()
    db.refresh(session)
    return get_stock_count_session(db, org_id, session_id)


def commit_stock_count_session(
    db: Session,
    org_id: uuid.UUID,
    session_id: uuid.UUID,
    commit_req: StockCountCommitRequest,
) -> StockCountSessionResponse:
    """
    Manager Commit: Applies atomic double-entry ledger adjustments
    for all non-zero variances under MovementType.PHYSICAL_COUNT_ADJUSTMENT.
    """
    session = db.execute(
        select(StockCountSession)
        .options(
            selectinload(StockCountSession.items).selectinload(StockCountItem.product).selectinload(Product.barcodes)
        )
        .where(
            StockCountSession.organization_id == org_id,
            StockCountSession.id == session_id,
        )
    ).scalar_one_or_none()

    if not session:
        raise ValueError(f"Stock count session {session_id} not found")
    if session.status == "COMMITTED":
        raise ValueError(f"Stock count session {session_id} has already been committed")
    if session.status == "CANCELLED":
        raise ValueError(f"Cannot commit a cancelled session")

    # Refresh snapshot before committing
    for item in session.items:
        bal = get_stock_balance(db, org_id, session.store_id, item.product_id)
        item.system_sellable = bal.sellable
        item.system_quarantined = bal.quarantined
        item.variance_sellable = item.counted_sellable - item.system_sellable
        item.variance_quarantined = item.counted_quarantined - item.system_quarantined
        item.discrepancy_class = _classify_discrepancy(
            item.system_sellable,
            item.system_quarantined,
            item.counted_sellable,
            item.counted_quarantined,
            item.variance_sellable,
            item.variance_quarantined,
        )

        # 1. Post SELLABLE variance if non-zero
        if item.variance_sellable != Decimal("0.000"):
            record_movement(
                db=db,
                movement_in=MovementCreate(
                    organization_id=org_id,
                    store_id=session.store_id,
                    product_id=item.product_id,
                    batch_id=item.batch_id,
                    movement_type=MovementType.PHYSICAL_COUNT_ADJUSTMENT,
                    quantity_delta=item.variance_sellable,
                    postings=[
                        PostingSpec(
                            bucket_type=BucketType.SELLABLE,
                            quantity_delta=item.variance_sellable,
                            batch_id=item.batch_id,
                        )
                    ],
                    occurred_at=datetime.now(timezone.utc),
                    source_system="STOCK_COUNT_AUDIT",
                    external_document_id=session.session_code,
                    idempotency_key=f"SC-{session.id}-{item.id}-SELLABLE",
                ),
                allow_negative_stock=True,
            )

        # 2. Post QUARANTINED variance if non-zero
        if item.variance_quarantined != Decimal("0.000"):
            record_movement(
                db=db,
                movement_in=MovementCreate(
                    organization_id=org_id,
                    store_id=session.store_id,
                    product_id=item.product_id,
                    batch_id=item.batch_id,
                    movement_type=MovementType.PHYSICAL_COUNT_ADJUSTMENT,
                    quantity_delta=item.variance_quarantined,
                    postings=[
                        PostingSpec(
                            bucket_type=BucketType.QUARANTINED,
                            quantity_delta=item.variance_quarantined,
                            batch_id=item.batch_id,
                        )
                    ],
                    occurred_at=datetime.now(timezone.utc),
                    source_system="STOCK_COUNT_AUDIT",
                    external_document_id=session.session_code,
                    idempotency_key=f"SC-{session.id}-{item.id}-QUARANTINED",
                ),
                allow_negative_stock=True,
            )

    session.status = "COMMITTED"
    session.approved_by = commit_req.approved_by
    session.completed_at = datetime.now(timezone.utc)
    if commit_req.notes:
        note_str = f" [Approval: {commit_req.notes}]"
        session.notes = (session.notes or "") + note_str

    db.commit()
    db.refresh(session)
    return get_stock_count_session(db, org_id, session_id)


def cancel_stock_count_session(
    db: Session,
    org_id: uuid.UUID,
    session_id: uuid.UUID,
) -> StockCountSessionResponse:
    """Cancel an active stock count session without adjusting inventory."""
    session = db.execute(
        select(StockCountSession).where(
            StockCountSession.organization_id == org_id,
            StockCountSession.id == session_id,
        )
    ).scalar_one_or_none()

    if not session:
        raise ValueError(f"Stock count session {session_id} not found")
    if session.status == "COMMITTED":
        raise ValueError("Cannot cancel an already COMMITTED stock count session")

    session.status = "CANCELLED"
    db.commit()
    db.refresh(session)
    return get_stock_count_session(db, org_id, session_id)


def get_stock_count_session(
    db: Session,
    org_id: uuid.UUID,
    session_id: uuid.UUID,
) -> StockCountSessionResponse:
    """Retrieve details of a stock count session with all items and product info."""
    stmt = (
        select(StockCountSession)
        .options(
            selectinload(StockCountSession.items).selectinload(StockCountItem.product).selectinload(Product.barcodes)
        )
        .where(
            StockCountSession.organization_id == org_id,
            StockCountSession.id == session_id,
        )
    )
    session = db.execute(stmt).scalar_one_or_none()
    if not session:
        raise ValueError(f"Stock count session {session_id} not found in this organization")

    return _format_session_response(session)


def list_stock_count_sessions(
    db: Session,
    org_id: uuid.UUID,
    store_id: Optional[uuid.UUID] = None,
    status: Optional[str] = None,
    limit: int = 50,
) -> List[StockCountSessionResponse]:
    """List stock count sessions with filtering."""
    stmt = (
        select(StockCountSession)
        .options(
            selectinload(StockCountSession.items).selectinload(StockCountItem.product).selectinload(Product.barcodes)
        )
        .where(StockCountSession.organization_id == org_id)
        .order_by(StockCountSession.created_at.desc())
        .limit(limit)
    )
    if store_id:
        stmt = stmt.where(StockCountSession.store_id == store_id)
    if status:
        stmt = stmt.where(StockCountSession.status == status.upper())

    sessions = db.execute(stmt).scalars().all()
    return [_format_session_response(s) for s in sessions]
