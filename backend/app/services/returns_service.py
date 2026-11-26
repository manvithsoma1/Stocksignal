"""
Returns & Refunds Service (Phase Six).

Handles invoice returns verification, returnable quantity constraints,
credit/refund calculation, and atomic double-entry ledger postings:
- SELLABLE condition -> MovementType.RETURN_SELLABLE -> BucketType.SELLABLE (+delta)
- DAMAGED_UNSELLABLE condition -> MovementType.RETURN_UNSELLABLE -> BucketType.QUARANTINED (+delta)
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
    Invoice,
    InvoiceLine,
    MovementType,
    Product,
    ReturnOrder,
    ReturnOrderLine,
    Store,
)
from app.schemas.inventory import MovementCreate, PostingSpec
from app.schemas.returns import (
    InvoiceReturnLookupItem,
    InvoiceReturnLookupResponse,
    ProcessReturnRequest,
    ReturnOrderLineResponse,
    ReturnOrderResponse,
)
from app.services.ledger import record_movement


def _generate_return_number() -> str:
    """Generate human-readable unique return order number: RET-YYYYMMDD-XXXX."""
    today_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = uuid.uuid4().hex[:4].upper()
    return f"RET-{today_str}-{suffix}"


def lookup_invoice_for_return(
    db: Session,
    org_id: uuid.UUID,
    invoice_identifier: str,
) -> InvoiceReturnLookupResponse:
    """
    Lookup invoice by invoice_number or UUID id within the tenant,
    calculating remaining returnable quantities per line item.
    """
    stmt = (
        select(Invoice)
        .options(selectinload(Invoice.lines).selectinload(InvoiceLine.product))
        .where(Invoice.organization_id == org_id)
    )

    # Check if identifier is valid UUID, else match invoice_number
    try:
        inv_uuid = uuid.UUID(invoice_identifier.strip())
        stmt = stmt.where((Invoice.id == inv_uuid) | (Invoice.invoice_number == invoice_identifier.strip()))
    except ValueError:
        stmt = stmt.where(Invoice.invoice_number == invoice_identifier.strip())

    invoice = db.execute(stmt).scalar_one_or_none()
    if not invoice:
        raise ValueError(f"Invoice '{invoice_identifier}' not found for this organization")

    # Fetch all previous returns for these invoice lines
    line_ids = [line.id for line in invoice.lines]
    returned_sums: dict[uuid.UUID, Decimal] = {}
    if line_ids:
        ret_stmt = (
            select(
                ReturnOrderLine.original_invoice_line_id,
                func.coalesce(func.sum(ReturnOrderLine.quantity), Decimal("0.000")),
            )
            .where(
                ReturnOrderLine.organization_id == org_id,
                ReturnOrderLine.original_invoice_line_id.in_(line_ids),
            )
            .group_by(ReturnOrderLine.original_invoice_line_id)
        )
        for line_id, qty in db.execute(ret_stmt).all():
            returned_sums[line_id] = Decimal(str(qty))

    lookup_items: List[InvoiceReturnLookupItem] = []
    for line in invoice.lines:
        prev_returned = returned_sums.get(line.id, Decimal("0.000"))
        returnable = max(Decimal("0.000"), line.quantity - prev_returned)
        product_sku = line.product.sku if line.product else "UNKNOWN"
        product_name = line.product.name if line.product else "Product"

        lookup_items.append(
            InvoiceReturnLookupItem(
                invoice_line_id=line.id,
                product_id=line.product_id,
                product_sku=product_sku,
                product_name=product_name,
                batch_id=line.batch_id,
                original_quantity=line.quantity,
                already_returned_quantity=prev_returned,
                returnable_quantity=returnable,
                unit_price=line.unit_price,
                tax_rate_pct=line.tax_rate_pct,
                line_total=line.line_total,
            )
        )

    return InvoiceReturnLookupResponse(
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        store_id=invoice.store_id,
        sale_datetime=invoice.sale_datetime,
        payment_method=invoice.payment_method,
        customer_name=invoice.customer_name,
        customer_phone=invoice.customer_phone,
        total_amount=invoice.total_amount,
        items=lookup_items,
    )


def process_return(
    db: Session,
    payload: ProcessReturnRequest,
) -> ReturnOrderResponse:
    """
    Process sales return and refund:
    1. Validates invoice and items within organization
    2. Enforces return quantity does not exceed returnable quantity
    3. Calculates refund amounts accurately
    4. Posts double-entry ledger movements:
       - SELLABLE -> MovementType.RETURN_SELLABLE -> BucketType.SELLABLE
       - DAMAGED_UNSELLABLE -> MovementType.RETURN_UNSELLABLE -> BucketType.QUARANTINED
    5. Saves return order and lines atomically
    """
    org_id = payload.organization_id
    store_id = payload.store_id

    # 1. Validate Store
    store = db.execute(
        select(Store).where(Store.organization_id == org_id, Store.id == store_id)
    ).scalar_one_or_none()
    if not store:
        raise ValueError(f"Store {store_id} not found in this organization")

    # 2. Validate Invoice
    invoice = db.execute(
        select(Invoice)
        .options(selectinload(Invoice.lines))
        .where(
            Invoice.organization_id == org_id,
            Invoice.id == payload.original_invoice_id,
        )
    ).scalar_one_or_none()
    if not invoice:
        raise ValueError(f"Original invoice {payload.original_invoice_id} not found in this organization")

    # Map invoice lines for fast lookup
    inv_line_map: dict[uuid.UUID, InvoiceLine] = {line.id: line for line in invoice.lines}

    # Pre-calculate already returned quantities for the requested lines
    req_line_ids = [item.original_invoice_line_id for item in payload.items]
    ret_stmt = (
        select(
            ReturnOrderLine.original_invoice_line_id,
            func.coalesce(func.sum(ReturnOrderLine.quantity), Decimal("0.000")),
        )
        .where(
            ReturnOrderLine.organization_id == org_id,
            ReturnOrderLine.original_invoice_line_id.in_(req_line_ids),
        )
        .group_by(ReturnOrderLine.original_invoice_line_id)
    )
    already_returned_map: dict[uuid.UUID, Decimal] = {
        line_id: Decimal(str(qty)) for line_id, qty in db.execute(ret_stmt).all()
    }

    # Temporary tracker for batch quantities within this return request
    in_flight_return_map: dict[uuid.UUID, Decimal] = {}

    return_order_id = uuid.uuid4()
    return_number = _generate_return_number()
    now_utc = datetime.now(timezone.utc)

    return_lines: List[ReturnOrderLine] = []
    movements_to_post: List[MovementCreate] = []
    total_refund_amount = Decimal("0.000")

    # 3. Process each return item
    for item in payload.items:
        if item.quantity <= Decimal("0"):
            raise ValueError(f"Return quantity for invoice line {item.original_invoice_line_id} must be positive (> 0)")

        inv_line = inv_line_map.get(item.original_invoice_line_id)
        if not inv_line:
            raise ValueError(
                f"Invoice line {item.original_invoice_line_id} does not belong to invoice {invoice.invoice_number}"
            )

        already_returned = already_returned_map.get(item.original_invoice_line_id, Decimal("0.000"))
        current_requested = in_flight_return_map.get(item.original_invoice_line_id, Decimal("0.000"))
        remaining_returnable = inv_line.quantity - (already_returned + current_requested)

        if item.quantity > remaining_returnable:
            raise ValueError(
                f"Requested return quantity {item.quantity} exceeds remaining returnable quantity "
                f"{remaining_returnable} for invoice line {item.original_invoice_line_id}"
            )

        in_flight_return_map[item.original_invoice_line_id] = current_requested + item.quantity

        # Product verification
        product = db.execute(
            select(Product).where(Product.organization_id == org_id, Product.id == inv_line.product_id)
        ).scalar_one_or_none()
        if not product:
            raise ValueError(f"Product {inv_line.product_id} not found in this organization")

        # Financial Calculations (proportional to returned quantity)
        unit_price = inv_line.unit_price
        tax_rate = inv_line.tax_rate_pct
        line_sub = (unit_price * item.quantity).quantize(Decimal("0.001"))
        line_tax = (line_sub * (tax_rate / Decimal("100"))).quantize(Decimal("0.001"))
        line_tot = line_sub + line_tax

        total_refund_amount += line_tot

        condition_upper = item.condition.strip().upper()
        if condition_upper not in {"SELLABLE", "DAMAGED_UNSELLABLE"}:
            raise ValueError(f"Invalid condition '{item.condition}'. Must be SELLABLE or DAMAGED_UNSELLABLE")

        return_line_id = uuid.uuid4()
        ret_line = ReturnOrderLine(
            id=return_line_id,
            organization_id=org_id,
            return_order_id=return_order_id,
            original_invoice_line_id=inv_line.id,
            product_id=product.id,
            batch_id=inv_line.batch_id,
            quantity=item.quantity,
            refund_unit_price=unit_price,
            tax_rate_pct=tax_rate,
            tax_refund_amount=line_tax,
            line_refund_total=line_tot,
            condition=condition_upper,
            reason=item.reason or payload.reason,
            created_at=now_utc,
        )
        return_lines.append(ret_line)

        # Prepare double-entry ledger movement (positive stock replenishment)
        if condition_upper == "SELLABLE":
            mv_type = MovementType.RETURN_SELLABLE
            target_bucket = BucketType.SELLABLE
            note_str = f"Customer Return (Sellable) - Restocked {item.quantity} units of {product.name}"
        else:
            mv_type = MovementType.RETURN_UNSELLABLE
            target_bucket = BucketType.QUARANTINED
            note_str = f"Customer Return (Damaged) - Quarantined {item.quantity} units of {product.name}"

        movements_to_post.append(
            MovementCreate(
                organization_id=org_id,
                store_id=store_id,
                product_id=product.id,
                batch_id=inv_line.batch_id,
                movement_type=mv_type,
                quantity_delta=item.quantity,  # positive
                occurred_at=now_utc,
                source_system="STOCKSIGNAL_RETURNS",
                external_document_id=return_number,
                source_line_number=str(return_line_id),
                idempotency_key=f"RET-{return_order_id}-{return_line_id}",
                notes=note_str,
                postings=[
                    PostingSpec(
                        bucket_type=target_bucket,
                        quantity_delta=item.quantity,  # positive
                    )
                ],
            )
        )

    # 4. Create ReturnOrder header
    return_order = ReturnOrder(
        id=return_order_id,
        organization_id=org_id,
        store_id=store_id,
        original_invoice_id=invoice.id,
        return_number=return_number,
        status="COMPLETED",
        return_datetime=now_utc,
        refund_method=payload.refund_method.upper(),
        total_refund_amount=total_refund_amount,
        reason=payload.reason,
        notes=payload.notes,
        processed_by=payload.processed_by,
        lines=return_lines,
    )
    db.add(return_order)
    db.flush()

    # 5. Post all movements to ledger
    for mv in movements_to_post:
        mv.external_document_id = return_number
        record_movement(db, mv)

    db.commit()

    # 6. Build response
    line_responses: List[ReturnOrderLineResponse] = []
    for line in return_lines:
        prod = db.execute(
            select(Product).where(Product.organization_id == org_id, Product.id == line.product_id)
        ).scalar_one_or_none()
        line_responses.append(
            ReturnOrderLineResponse(
                id=line.id,
                organization_id=line.organization_id,
                return_order_id=line.return_order_id,
                original_invoice_line_id=line.original_invoice_line_id,
                product_id=line.product_id,
                product_sku=prod.sku if prod else None,
                product_name=prod.name if prod else None,
                batch_id=line.batch_id,
                quantity=line.quantity,
                refund_unit_price=line.refund_unit_price,
                tax_rate_pct=line.tax_rate_pct,
                tax_refund_amount=line.tax_refund_amount,
                line_refund_total=line.line_refund_total,
                condition=line.condition,
                reason=line.reason,
                created_at=line.created_at,
            )
        )

    return ReturnOrderResponse(
        id=return_order.id,
        organization_id=return_order.organization_id,
        store_id=return_order.store_id,
        original_invoice_id=return_order.original_invoice_id,
        original_invoice_number=invoice.invoice_number,
        return_number=return_order.return_number,
        status=return_order.status,
        return_datetime=return_order.return_datetime,
        refund_method=return_order.refund_method,
        total_refund_amount=return_order.total_refund_amount,
        reason=return_order.reason,
        notes=return_order.notes,
        processed_by=return_order.processed_by,
        lines=line_responses,
        created_at=return_order.created_at,
    )


def list_returns(
    db: Session,
    org_id: uuid.UUID,
    store_id: Optional[uuid.UUID] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[ReturnOrderResponse]:
    """List recent return orders with line details."""
    stmt = (
        select(ReturnOrder)
        .options(
            selectinload(ReturnOrder.lines).selectinload(ReturnOrderLine.product),
            selectinload(ReturnOrder.original_invoice),
        )
        .where(ReturnOrder.organization_id == org_id)
        .order_by(ReturnOrder.return_datetime.desc())
        .limit(limit)
        .offset(offset)
    )
    if store_id:
        stmt = stmt.where(ReturnOrder.store_id == store_id)

    orders = db.execute(stmt).scalars().all()
    results: List[ReturnOrderResponse] = []
    for ro in orders:
        lines: List[ReturnOrderLineResponse] = []
        for l in ro.lines:
            lines.append(
                ReturnOrderLineResponse(
                    id=l.id,
                    organization_id=l.organization_id,
                    return_order_id=l.return_order_id,
                    original_invoice_line_id=l.original_invoice_line_id,
                    product_id=l.product_id,
                    product_sku=l.product.sku if l.product else None,
                    product_name=l.product.name if l.product else None,
                    batch_id=l.batch_id,
                    quantity=l.quantity,
                    refund_unit_price=l.refund_unit_price,
                    tax_rate_pct=l.tax_rate_pct,
                    tax_refund_amount=l.tax_refund_amount,
                    line_refund_total=l.line_refund_total,
                    condition=l.condition,
                    reason=l.reason,
                    created_at=l.created_at,
                )
            )
        results.append(
            ReturnOrderResponse(
                id=ro.id,
                organization_id=ro.organization_id,
                store_id=ro.store_id,
                original_invoice_id=ro.original_invoice_id,
                original_invoice_number=ro.original_invoice.invoice_number if ro.original_invoice else None,
                return_number=ro.return_number,
                status=ro.status,
                return_datetime=ro.return_datetime,
                refund_method=ro.refund_method,
                total_refund_amount=ro.total_refund_amount,
                reason=ro.reason,
                notes=ro.notes,
                processed_by=ro.processed_by,
                lines=lines,
                created_at=ro.created_at,
            )
        )
    return results


def get_return_by_id(
    db: Session,
    org_id: uuid.UUID,
    return_id: uuid.UUID,
) -> ReturnOrderResponse:
    """Get single return order by id with lines."""
    stmt = (
        select(ReturnOrder)
        .options(
            selectinload(ReturnOrder.lines).selectinload(ReturnOrderLine.product),
            selectinload(ReturnOrder.original_invoice),
        )
        .where(
            ReturnOrder.organization_id == org_id,
            ReturnOrder.id == return_id,
        )
    )
    ro = db.execute(stmt).scalar_one_or_none()
    if not ro:
        raise ValueError(f"Return order {return_id} not found in this organization")

    lines: List[ReturnOrderLineResponse] = []
    for l in ro.lines:
        lines.append(
            ReturnOrderLineResponse(
                id=l.id,
                organization_id=l.organization_id,
                return_order_id=l.return_order_id,
                original_invoice_line_id=l.original_invoice_line_id,
                product_id=l.product_id,
                product_sku=l.product.sku if l.product else None,
                product_name=l.product.name if l.product else None,
                batch_id=l.batch_id,
                quantity=l.quantity,
                refund_unit_price=l.refund_unit_price,
                tax_rate_pct=l.tax_rate_pct,
                tax_refund_amount=l.tax_refund_amount,
                line_refund_total=l.line_refund_total,
                condition=l.condition,
                reason=l.reason,
                created_at=l.created_at,
            )
        )

    return ReturnOrderResponse(
        id=ro.id,
        organization_id=ro.organization_id,
        store_id=ro.store_id,
        original_invoice_id=ro.original_invoice_id,
        original_invoice_number=ro.original_invoice.invoice_number if ro.original_invoice else None,
        return_number=ro.return_number,
        status=ro.status,
        return_datetime=ro.return_datetime,
        refund_method=ro.refund_method,
        total_refund_amount=ro.total_refund_amount,
        reason=ro.reason,
        notes=ro.notes,
        processed_by=ro.processed_by,
        lines=lines,
        created_at=ro.created_at,
    )
