"""
Goods Receiving (GRN) Service Layer.

Handles Goods Receipt Note creation, multi-tenant validation, PO reconciliation,
batch registry creation, and direct posting to the double-entry inventory ledger
(MovementType.GRN_RECEIPT -> BucketType.SELLABLE / BucketType.QUARANTINED).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.core import (
    Batch,
    BucketType,
    GoodsReceiptNote,
    GoodsReceiptNoteLine,
    MovementType,
    Organization,
    Product,
    PurchaseOrder,
    PurchaseOrderLine,
    Store,
    StoreProduct,
    Supplier,
)
from app.schemas.grn import GRNCreate, GRNReceiveResult, GRNResponse, GRNLineResponse
from app.schemas.inventory import MovementCreate, PostingSpec
from app.services.ledger import record_movement


def _generate_grn_number() -> str:
    """Generate human-readable unique GRN number: GRN-YYYYMMDD-XXXX."""
    today_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = uuid.uuid4().hex[:4].upper()
    return f"GRN-{today_str}-{suffix}"


def create_goods_receipt_note(db: Session, payload: GRNCreate) -> GoodsReceiptNote:
    """
    Create a new Goods Receipt Note (GRN) in DRAFT status, optionally auto-receiving.
    """
    org_id = payload.organization_id

    # 1. Validate Store
    store = db.execute(
        select(Store).where(Store.organization_id == org_id, Store.id == payload.store_id)
    ).scalar_one_or_none()
    if not store:
        raise ValueError(f"Store {payload.store_id} not found for this organization")

    # 2. Validate Supplier
    supplier = db.execute(
        select(Supplier).where(Supplier.organization_id == org_id, Supplier.id == payload.supplier_id)
    ).scalar_one_or_none()
    if not supplier:
        raise ValueError(f"Supplier {payload.supplier_id} not found for this organization")
    if not supplier.is_active:
        raise ValueError(f"Cannot receive goods from inactive supplier '{supplier.name}'")

    # 3. Validate Purchase Order if linked
    po: Optional[PurchaseOrder] = None
    if payload.purchase_order_id:
        po = db.execute(
            select(PurchaseOrder)
            .options(selectinload(PurchaseOrder.lines))
            .where(PurchaseOrder.organization_id == org_id, PurchaseOrder.id == payload.purchase_order_id)
        ).scalar_one_or_none()
        if not po:
            raise ValueError(f"Purchase Order {payload.purchase_order_id} not found for this organization")
        if po.store_id != payload.store_id:
            raise ValueError("GRN store does not match Purchase Order destination store")
        if po.supplier_id != payload.supplier_id:
            raise ValueError("GRN supplier does not match Purchase Order supplier")
        if po.status not in ("ISSUED", "PARTIALLY_RECEIVED"):
            raise ValueError(f"Cannot receive against PO with status '{po.status}'. Must be ISSUED or PARTIALLY_RECEIVED")

    # 4. Generate or validate GRN Number
    grn_number = payload.grn_number.strip() if payload.grn_number else _generate_grn_number()
    existing_grn = db.execute(
        select(GoodsReceiptNote).where(
            GoodsReceiptNote.organization_id == org_id,
            GoodsReceiptNote.grn_number == grn_number,
        )
    ).scalar_one_or_none()
    if existing_grn:
        raise ValueError(f"GRN number '{grn_number}' already exists in this organization")

    # 5. Process & validate line items
    grn_id = uuid.uuid4()
    total_received_units = Decimal("0.000")
    total_rejected_units = Decimal("0.000")
    total_received_amount = Decimal("0.000")
    lines: List[GoodsReceiptNoteLine] = []

    po_lines_by_id = {line.id: line for line in po.lines} if po else {}

    for line_in in payload.lines:
        if line_in.received_quantity <= Decimal("0"):
            raise ValueError("Received quantity must be positive (> 0)")
        if line_in.rejected_quantity < Decimal("0"):
            raise ValueError("Rejected quantity cannot be negative")
        if line_in.unit_cost < Decimal("0"):
            raise ValueError("Unit cost cannot be negative")
        if not (Decimal("0") <= line_in.tax_rate_pct <= Decimal("100")):
            raise ValueError("Tax rate percentage must be between 0 and 100")

        # Validate Product
        product = db.execute(
            select(Product).where(Product.organization_id == org_id, Product.id == line_in.product_id)
        ).scalar_one_or_none()
        if not product:
            raise ValueError(f"Product {line_in.product_id} not found for this organization")

        # Validate PO Line if supplied
        if line_in.po_line_id:
            if not po:
                raise ValueError(f"Cannot reference po_line_id {line_in.po_line_id} without a purchase_order_id")
            po_line = po_lines_by_id.get(line_in.po_line_id)
            if not po_line:
                raise ValueError(f"PO Line {line_in.po_line_id} does not belong to Purchase Order {po.id}")
            if po_line.product_id != line_in.product_id:
                raise ValueError(f"PO Line product ({po_line.product_id}) does not match GRN line product ({line_in.product_id})")

        # Calculate line financials
        subtotal = (line_in.received_quantity * line_in.unit_cost).quantize(Decimal("0.001"))
        tax = (subtotal * (line_in.tax_rate_pct / Decimal("100"))).quantize(Decimal("0.001"))
        line_total = subtotal + tax

        total_received_units += line_in.received_quantity
        total_rejected_units += line_in.rejected_quantity
        total_received_amount += line_total

        grn_line = GoodsReceiptNoteLine(
            id=uuid.uuid4(),
            organization_id=org_id,
            grn_id=grn_id,
            po_line_id=line_in.po_line_id,
            product_id=line_in.product_id,
            batch_id=None,
            received_quantity=line_in.received_quantity,
            rejected_quantity=line_in.rejected_quantity,
            unit_cost=line_in.unit_cost,
            tax_rate_pct=line_in.tax_rate_pct,
            line_total=line_total,
            batch_code=line_in.batch_code,
            expiry_date=line_in.expiry_date,
            notes=line_in.notes,
        )
        lines.append(grn_line)

    grn = GoodsReceiptNote(
        id=grn_id,
        organization_id=org_id,
        store_id=payload.store_id,
        supplier_id=payload.supplier_id,
        purchase_order_id=payload.purchase_order_id,
        grn_number=grn_number,
        status="DRAFT",
        received_date=payload.received_date or date.today(),
        supplier_invoice_number=payload.supplier_invoice_number,
        total_received_units=total_received_units,
        total_rejected_units=total_rejected_units,
        total_received_amount=total_received_amount,
        notes=payload.notes,
        lines=lines,
    )
    db.add(grn)
    db.commit()
    db.refresh(grn)

    if payload.auto_receive:
        receive_goods_receipt_note(db, org_id, grn.id)
        db.refresh(grn)

    return grn


def receive_goods_receipt_note(
    db: Session, organization_id: uuid.UUID, grn_id: uuid.UUID
) -> GRNReceiveResult:
    """
    Commit and post a Goods Receipt Note into the inventory ledger.
    
    1. Sets GRN status to 'RECEIVED'.
    2. Upserts batch records for batch-tracked or perishable goods.
    3. Posts MovementType.GRN_RECEIPT -> BucketType.SELLABLE for accepted units.
    4. Posts MovementType.GRN_RECEIPT -> BucketType.QUARANTINED for rejected units.
    5. Updates PO line received_quantity and advances PO status (PARTIALLY_RECEIVED or COMPLETED).
    6. Ensures store_products mapping exists for active retail sellability.
    """
    grn = db.execute(
        select(GoodsReceiptNote)
        .options(
            selectinload(GoodsReceiptNote.lines),
            selectinload(GoodsReceiptNote.supplier),
            selectinload(GoodsReceiptNote.store),
        )
        .where(
            GoodsReceiptNote.organization_id == organization_id,
            GoodsReceiptNote.id == grn_id,
        )
    ).scalar_one_or_none()
    if not grn:
        raise ValueError(f"Goods Receipt Note {grn_id} not found in this organization")

    if grn.status == "RECEIVED":
        raise ValueError(f"GRN '{grn.grn_number}' has already been received and posted to the ledger")
    if grn.status == "CANCELLED":
        raise ValueError(f"Cannot receive a CANCELLED GRN '{grn.grn_number}'")

    movements_created = 0
    batches_created = 0
    now_utc = datetime.now(timezone.utc)

    # 1. Process each GRN line
    for line in grn.lines:
        # A. Batch handling
        batch: Optional[Batch] = None
        if line.batch_code or line.expiry_date:
            b_code = line.batch_code or f"LOT-{grn.received_date.strftime('%Y%m%d')}-{line.id.hex[:4]}"
            existing_batch = db.execute(
                select(Batch).where(
                    Batch.organization_id == organization_id,
                    Batch.store_id == grn.store_id,
                    Batch.product_id == line.product_id,
                    Batch.batch_code == b_code,
                )
            ).scalar_one_or_none()

            if existing_batch:
                batch = existing_batch
            else:
                batch = Batch(
                    id=uuid.uuid4(),
                    organization_id=organization_id,
                    store_id=grn.store_id,
                    product_id=line.product_id,
                    batch_code=b_code,
                    expiry_date=line.expiry_date,
                    received_date=grn.received_date,
                )
                db.add(batch)
                db.flush()
                batches_created += 1

            line.batch_id = batch.id
            line.batch_code = b_code

        # B. Ensure StoreProduct mapping exists
        sp = db.execute(
            select(StoreProduct).where(
                StoreProduct.organization_id == organization_id,
                StoreProduct.store_id == grn.store_id,
                StoreProduct.product_id == line.product_id,
            )
        ).scalar_one_or_none()
        if not sp:
            prod = db.execute(
                select(Product).where(Product.organization_id == organization_id, Product.id == line.product_id)
            ).scalar_one()
            new_sp = StoreProduct(
                id=uuid.uuid4(),
                organization_id=organization_id,
                store_id=grn.store_id,
                product_id=line.product_id,
                store_selling_price=prod.base_selling_price,
                reorder_level=Decimal("10.000"),
                target_stock_level=Decimal("50.000"),
                is_active=True,
            )
            db.add(new_sp)
            db.flush()

        # C. Post accepted units to ledger (SELLABLE)
        if line.received_quantity > Decimal("0"):
            accepted_movement = MovementCreate(
                organization_id=organization_id,
                store_id=grn.store_id,
                product_id=line.product_id,
                batch_id=line.batch_id,
                movement_type=MovementType.GRN_RECEIPT,
                quantity_delta=line.received_quantity,
                occurred_at=now_utc,
                source_system="STOCKSIGNAL_GRN",
                external_document_id=grn.grn_number,
                source_line_number=str(line.id),
                idempotency_key=f"GRN-{grn.id}-{line.id}-ACC",
                notes=f"GRN Receipt {grn.grn_number} - Accepted {line.received_quantity} units",
                postings=[
                    PostingSpec(
                        bucket_type=BucketType.SELLABLE,
                        quantity_delta=line.received_quantity,
                    )
                ],
            )
            record_movement(db, accepted_movement, allow_negative_stock=True)
            movements_created += 1

        # D. Post rejected units to ledger (QUARANTINED)
        if line.rejected_quantity > Decimal("0"):
            rejected_movement = MovementCreate(
                organization_id=organization_id,
                store_id=grn.store_id,
                product_id=line.product_id,
                batch_id=line.batch_id,
                movement_type=MovementType.GRN_RECEIPT,
                quantity_delta=line.rejected_quantity,
                occurred_at=now_utc,
                source_system="STOCKSIGNAL_GRN",
                external_document_id=grn.grn_number,
                source_line_number=f"{line.id}-REJ",
                idempotency_key=f"GRN-{grn.id}-{line.id}-REJ",
                notes=f"GRN Receipt {grn.grn_number} - Rejected {line.rejected_quantity} units (Damaged/Defective)",
                postings=[
                    PostingSpec(
                        bucket_type=BucketType.QUARANTINED,
                        quantity_delta=line.rejected_quantity,
                    )
                ],
            )
            record_movement(db, rejected_movement, allow_negative_stock=True)
            movements_created += 1

        # E. Update PO Line received quantity if linked
        if line.po_line_id:
            po_line = db.execute(
                select(PurchaseOrderLine).where(
                    PurchaseOrderLine.organization_id == organization_id,
                    PurchaseOrderLine.id == line.po_line_id,
                )
            ).scalar_one_or_none()
            if po_line:
                po_line.received_quantity += line.received_quantity

    # 2. Update Purchase Order Lifecycle if linked
    po_status_updated: Optional[str] = None
    if grn.purchase_order_id:
        po = db.execute(
            select(PurchaseOrder)
            .options(selectinload(PurchaseOrder.lines))
            .where(
                PurchaseOrder.organization_id == organization_id,
                PurchaseOrder.id == grn.purchase_order_id,
            )
        ).scalar_one_or_none()
        if po:
            all_completed = True
            any_received = False
            for pol in po.lines:
                if pol.received_quantity > Decimal("0"):
                    any_received = True
                if pol.received_quantity < pol.ordered_quantity:
                    all_completed = False

            if all_completed and len(po.lines) > 0:
                po.status = "COMPLETED"
                po_status_updated = "COMPLETED"
            elif any_received:
                po.status = "PARTIALLY_RECEIVED"
                po_status_updated = "PARTIALLY_RECEIVED"

    # 3. Mark GRN as RECEIVED
    grn.status = "RECEIVED"
    db.commit()
    db.refresh(grn)

    # Convert to response
    grn_response = _build_grn_response(db, grn)

    return GRNReceiveResult(
        grn=grn_response,
        movements_created=movements_created,
        batches_created=batches_created,
        po_status_updated=po_status_updated,
        message=f"Successfully received GRN '{grn.grn_number}'. {movements_created} ledger movements posted.",
    )


def cancel_goods_receipt_note(db: Session, organization_id: uuid.UUID, grn_id: uuid.UUID) -> GoodsReceiptNote:
    """Cancel a DRAFT Goods Receipt Note."""
    grn = db.execute(
        select(GoodsReceiptNote).where(
            GoodsReceiptNote.organization_id == organization_id,
            GoodsReceiptNote.id == grn_id,
        )
    ).scalar_one_or_none()
    if not grn:
        raise ValueError(f"GRN {grn_id} not found in this organization")
    if grn.status == "RECEIVED":
        raise ValueError(f"Cannot cancel GRN '{grn.grn_number}' because it has already posted inventory to the ledger")
    if grn.status == "CANCELLED":
        return grn

    grn.status = "CANCELLED"
    db.commit()
    db.refresh(grn)
    return grn


def get_goods_receipt_note(db: Session, organization_id: uuid.UUID, grn_id: uuid.UUID) -> Optional[GRNResponse]:
    """Retrieve full details of a Goods Receipt Note."""
    grn = db.execute(
        select(GoodsReceiptNote)
        .options(
            selectinload(GoodsReceiptNote.lines),
            selectinload(GoodsReceiptNote.supplier),
            selectinload(GoodsReceiptNote.store),
            selectinload(GoodsReceiptNote.purchase_order),
        )
        .where(
            GoodsReceiptNote.organization_id == organization_id,
            GoodsReceiptNote.id == grn_id,
        )
    ).scalar_one_or_none()
    if not grn:
        return None
    return _build_grn_response(db, grn)


def update_goods_receipt_note(
    db: Session,
    organization_id: uuid.UUID,
    grn_id: uuid.UUID,
    supplier_invoice_number: Optional[str] = None,
    received_date=None,
    notes: Optional[str] = None,
) -> GRNResponse:
    """Update GRN supplier invoice metadata and notes."""
    grn = db.execute(
        select(GoodsReceiptNote).where(
            GoodsReceiptNote.organization_id == organization_id,
            GoodsReceiptNote.id == grn_id,
        )
    ).scalar_one_or_none()
    if not grn:
        raise ValueError(f"Goods Receipt Note {grn_id} not found in this organization")
    if supplier_invoice_number is not None:
        grn.supplier_invoice_number = supplier_invoice_number.strip() or None
    if received_date is not None:
        grn.received_date = received_date
    if notes is not None:
        grn.notes = notes.strip() or None
    db.commit()
    return get_goods_receipt_note(db, organization_id, grn_id)


def list_goods_receipt_notes(
    db: Session,
    organization_id: uuid.UUID,
    store_id: Optional[uuid.UUID] = None,
    status: Optional[str] = None,
    po_id: Optional[uuid.UUID] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[GRNResponse]:
    """List Goods Receipt Notes with filters."""
    query = (
        select(GoodsReceiptNote)
        .options(
            selectinload(GoodsReceiptNote.lines),
            selectinload(GoodsReceiptNote.supplier),
            selectinload(GoodsReceiptNote.store),
            selectinload(GoodsReceiptNote.purchase_order),
        )
        .where(GoodsReceiptNote.organization_id == organization_id)
    )
    if store_id:
        query = query.where(GoodsReceiptNote.store_id == store_id)
    if status:
        query = query.where(GoodsReceiptNote.status == status)
    if po_id:
        query = query.where(GoodsReceiptNote.purchase_order_id == po_id)

    query = query.order_by(GoodsReceiptNote.created_at.desc()).limit(limit).offset(offset)
    grns = db.execute(query).scalars().all()
    return [_build_grn_response(db, g) for g in grns]


def _build_grn_response(db: Session, grn: GoodsReceiptNote) -> GRNResponse:
    """Helper to populate product details and labels for GRN responses."""
    # Collect product names and skus
    product_ids = [line.product_id for line in grn.lines]
    products = {}
    if product_ids:
        rows = db.execute(select(Product).where(Product.id.in_(product_ids))).scalars().all()
        products = {p.id: p for p in rows}

    line_responses = []
    for line in grn.lines:
        prod = products.get(line.product_id)
        line_responses.append(
            GRNLineResponse(
                id=line.id,
                organization_id=line.organization_id,
                grn_id=line.grn_id,
                po_line_id=line.po_line_id,
                product_id=line.product_id,
                batch_id=line.batch_id,
                received_quantity=line.received_quantity,
                rejected_quantity=line.rejected_quantity,
                unit_cost=line.unit_cost,
                tax_rate_pct=line.tax_rate_pct,
                line_total=line.line_total,
                batch_code=line.batch_code,
                expiry_date=line.expiry_date,
                notes=line.notes,
                created_at=line.created_at,
                product_sku=prod.sku if prod else None,
                product_name=prod.name if prod else None,
            )
        )

    return GRNResponse(
        id=grn.id,
        organization_id=grn.organization_id,
        store_id=grn.store_id,
        supplier_id=grn.supplier_id,
        purchase_order_id=grn.purchase_order_id,
        grn_number=grn.grn_number,
        status=grn.status,
        received_date=grn.received_date,
        supplier_invoice_number=grn.supplier_invoice_number,
        total_received_units=grn.total_received_units,
        total_rejected_units=grn.total_rejected_units,
        total_received_amount=grn.total_received_amount,
        notes=grn.notes,
        created_at=grn.created_at,
        updated_at=grn.updated_at,
        lines=line_responses,
        supplier_name=grn.supplier.name if grn.supplier else None,
        store_name=grn.store.name if grn.store else None,
        po_number=grn.purchase_order.po_number if grn.purchase_order else None,
    )
