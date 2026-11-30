"""
POS Billing & Sales Checkout Service (Phase Five).

Handles server-side price resolution, sellable stock verification, FEFO batch selection,
invoicing, and atomic ledger deductions (MovementType.SALE -> BucketType.SELLABLE).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.core import (
    Batch,
    BucketType,
    Invoice,
    InvoiceLine,
    MovementType,
    Product,
    Store,
    StoreProduct,
)
from app.schemas.inventory import MovementCreate, PostingSpec
from app.schemas.pos import (
    CartItemInput,
    CartValidationItem,
    CartValidationResponse,
    InvoiceLineResponse,
    InvoiceResponse,
    POSCheckoutRequest,
)
from app.services.ledger import (
    InsufficientStockError,
    get_batch_balances,
    get_stock_balance,
    record_movement,
)


def _resolve_product_price(db: Session, org_id: uuid.UUID, store_id: uuid.UUID, product: Product) -> tuple[Decimal, Decimal]:
    """Resolve (unit_price, tax_rate_pct): store-specific selling price if configured, else base_selling_price."""
    sp = db.execute(
        select(StoreProduct).where(
            StoreProduct.organization_id == org_id,
            StoreProduct.store_id == store_id,
            StoreProduct.product_id == product.id,
        )
    ).scalar_one_or_none()

    if sp and sp.store_selling_price is not None and sp.store_selling_price >= Decimal("0.000"):
        return sp.store_selling_price, product.tax_rate_pct
    return product.base_selling_price, product.tax_rate_pct


def _generate_invoice_number() -> str:
    """Generate human-readable unique invoice number: INV-YYYYMMDD-XXXX."""
    today_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = uuid.uuid4().hex[:4].upper()
    return f"INV-{today_str}-{suffix}"


def validate_cart(db: Session, org_id: uuid.UUID, store_id: uuid.UUID, items: List[CartItemInput]) -> CartValidationResponse:
    """
    Pre-checkout cart verification.
    
    Verifies product availability, resolves server-side prices, checks current
    sellable stock, and computes accurate taxes and totals without mutating inventory.
    """
    store = db.execute(
        select(Store).where(Store.organization_id == org_id, Store.id == store_id)
    ).scalar_one_or_none()
    if not store:
        raise ValueError(f"Store {store_id} not found in this organization")

    validation_items: List[CartValidationItem] = []
    subtotal_sum = Decimal("0.000")
    tax_sum = Decimal("0.000")
    is_checkout_allowed = True
    warnings: List[str] = []

    for item in items:
        if item.quantity <= Decimal("0"):
            raise ValueError(f"Cart quantity for product {item.product_id} must be positive (> 0)")

        product = db.execute(
            select(Product).where(Product.organization_id == org_id, Product.id == item.product_id)
        ).scalar_one_or_none()
        if not product:
            raise ValueError(f"Product {item.product_id} not found in this organization")
        if product.status != "ACTIVE":
            raise ValueError(f"Product '{product.name}' (SKU: {product.sku}) is {product.status} and cannot be sold")



        # Resolve server-side price (enforces store override or base fallback)
        unit_price, tax_rate = _resolve_product_price(db, org_id, store_id, product)

        # Check current sellable stock balance
        stock_bal = get_stock_balance(db, org_id, store_id, product.id)
        available_sellable = stock_bal.sellable
        sufficient = available_sellable >= item.quantity

        if not sufficient:
            is_checkout_allowed = False
            warnings.append(
                f"Insufficient stock for '{product.name}' (SKU: {product.sku}). "
                f"Requested: {item.quantity}, Available: {available_sellable}"
            )

        line_sub = (item.quantity * unit_price).quantize(Decimal("0.001"))
        tax_amt = (line_sub * (tax_rate / Decimal("100"))).quantize(Decimal("0.001"))
        line_tot = line_sub + tax_amt

        subtotal_sum += line_sub
        tax_sum += tax_amt

        validation_items.append(
            CartValidationItem(
                product_id=product.id,
                sku=product.sku,
                product_name=product.name,
                quantity=item.quantity,
                unit_price=unit_price,
                tax_rate_pct=tax_rate,
                line_subtotal=line_sub,
                tax_amount=tax_amt,
                line_total=line_tot,
                available_sellable_stock=available_sellable,
                is_stock_sufficient=sufficient,
                batch_allocated=None,
            )
        )

    return CartValidationResponse(
        items=validation_items,
        subtotal_amount=subtotal_sum,
        tax_amount=tax_sum,
        total_amount=subtotal_sum + tax_sum,
        is_checkout_allowed=is_checkout_allowed,
        warnings=warnings,
    )


def checkout_cart(db: Session, payload: POSCheckoutRequest) -> InvoiceResponse:
    """
    Execute atomic POS checkout.
    
    1. Validates organization, store, and products.
    2. Enforces server-resolved selling prices (client cannot manipulate prices).
    3. Validates sellable stock availability (rejects checkout if stock insufficient).
    4. Auto-allocates FEFO batch for perishable items.
    5. Deducts inventory by posting MovementType.SALE -> BucketType.SELLABLE.
    6. Creates Invoice and InvoiceLine records atomically.
    """
    org_id = payload.organization_id
    store_id = payload.store_id

    # 1. Validate Store
    store = db.execute(
        select(Store).where(Store.organization_id == org_id, Store.id == store_id)
    ).scalar_one_or_none()
    if not store:
        raise ValueError(f"Store {store_id} not found in this organization")

    # 2. Pre-verify and calculate all line items
    invoice_id = uuid.uuid4()
    now_utc = datetime.now(timezone.utc)
    subtotal_amount = Decimal("0.000")
    tax_amount = Decimal("0.000")
    invoice_lines: List[InvoiceLine] = []
    movements_to_post: List[MovementCreate] = []

    for item in payload.items:
        if item.quantity <= Decimal("0"):
            raise ValueError(f"Sale quantity for product {item.product_id} must be positive (> 0)")

        product = db.execute(
            select(Product).where(Product.organization_id == org_id, Product.id == item.product_id)
        ).scalar_one_or_none()
        if not product:
            raise ValueError(f"Product {item.product_id} not found in this organization")
        if product.status != "ACTIVE":
            raise ValueError(f"Product '{product.name}' (SKU: {product.sku}) is {product.status} and cannot be sold")



        # Resolve server-side selling price
        unit_price, tax_rate = _resolve_product_price(db, org_id, store_id, product)

        # Check stock balance
        stock_bal = get_stock_balance(db, org_id, store_id, product.id)
        if stock_bal.sellable < item.quantity:
            raise InsufficientStockError(
                f"Insufficient SELLABLE stock for '{product.name}' (SKU: {product.sku}). "
                f"Requested: {item.quantity}, Available: {stock_bal.sellable}"
            )

        # Batch / FEFO allocation
        allocated_batch_id = item.batch_id
        if not allocated_batch_id:
            # Query earliest expiring batch for this product
            batches = db.execute(
                select(Batch)
                .where(
                    Batch.organization_id == org_id,
                    Batch.store_id == store_id,
                    Batch.product_id == product.id,
                )
                .order_by(Batch.expiry_date.asc().nulls_last())
            ).scalars().all()

            if batches:
                # Select the earliest batch with sellable stock
                batch_resp = get_batch_balances(db, org_id, store_id, product.id)
                batch_balances = {b_item.batch_id: b_item.sellable for b_item in batch_resp.batches}
                for b in batches:
                    if batch_balances.get(b.id, Decimal("0.000")) >= item.quantity:
                        allocated_batch_id = b.id
                        break
                if not allocated_batch_id and batches:
                    allocated_batch_id = batches[0].id

        # Calculate line financials
        line_sub = (item.quantity * unit_price).quantize(Decimal("0.001"))
        line_tax = (line_sub * (tax_rate / Decimal("100"))).quantize(Decimal("0.001"))
        line_tot = line_sub + line_tax

        subtotal_amount += line_sub
        tax_amount += line_tax

        line_id = uuid.uuid4()
        inv_line = InvoiceLine(
            id=line_id,
            organization_id=org_id,
            invoice_id=invoice_id,
            product_id=product.id,
            batch_id=allocated_batch_id,
            quantity=item.quantity,
            unit_price=unit_price,
            tax_rate_pct=tax_rate,
            discount_amount=Decimal("0.000"),
            line_subtotal=line_sub,
            tax_amount=line_tax,
            line_total=line_tot,
            barcode_scanned=item.barcode_scanned,
        )
        invoice_lines.append(inv_line)

        # Prepare MovementCreate for SALE deduction (negative delta)
        movements_to_post.append(
            MovementCreate(
                organization_id=org_id,
                store_id=store_id,
                product_id=product.id,
                batch_id=allocated_batch_id,
                movement_type=MovementType.SALE,
                quantity_delta=-item.quantity,
                occurred_at=now_utc,
                source_system="STOCKSIGNAL_POS",
                external_document_id=None,  # Set below once invoice_number is generated
                source_line_number=str(line_id),
                idempotency_key=f"SALE-{invoice_id}-{line_id}",
                notes=f"POS Sale - Sold {item.quantity} units of {product.name}",
                postings=[
                    PostingSpec(
                        bucket_type=BucketType.SELLABLE,
                        quantity_delta=-item.quantity,
                    )
                ],
            )
        )

    # 3. Overall Totals & Payment Calculations
    total_amount = subtotal_amount + tax_amount - payload.discount_amount
    if total_amount < Decimal("0.000"):
        total_amount = Decimal("0.000")

    payment_method = payload.payment_method.upper()
    amount_paid = payload.amount_paid
    change_returned = Decimal("0.000")

    if payment_method == "CASH":
        if amount_paid < total_amount:
            raise ValueError(f"Insufficient cash tender. Total due: ₹{total_amount:.2f}, Tendered: ₹{amount_paid:.2f}")
        change_returned = (amount_paid - total_amount).quantize(Decimal("0.001"))
    else:
        # UPI / Card exact tender default
        if amount_paid == Decimal("0.000"):
            amount_paid = total_amount
        change_returned = Decimal("0.000")

    invoice_number = _generate_invoice_number()

    # 4. Insert Invoice Header
    invoice = Invoice(
        id=invoice_id,
        organization_id=org_id,
        store_id=store_id,
        invoice_number=invoice_number,
        status="COMPLETED",
        sale_datetime=now_utc,
        payment_method=payment_method,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        cashier_name=payload.cashier_name,
        subtotal_amount=subtotal_amount,
        discount_amount=payload.discount_amount,
        tax_amount=tax_amount,
        total_amount=total_amount,
        amount_paid=amount_paid,
        change_returned=change_returned,
        notes=payload.notes,
        lines=invoice_lines,
    )
    db.add(invoice)
    db.flush()

    # 5. Post all SALE movements to inventory ledger
    for mv in movements_to_post:
        mv.external_document_id = invoice_number
        record_movement(db, mv, allow_negative_stock=False)

    db.commit()
    db.refresh(invoice)

    return _build_invoice_response(db, invoice)


def get_invoice(db: Session, org_id: uuid.UUID, invoice_id: uuid.UUID) -> Optional[InvoiceResponse]:
    """Retrieve full details of a Sales Invoice."""
    invoice = db.execute(
        select(Invoice)
        .options(
            selectinload(Invoice.lines),
            selectinload(Invoice.store),
        )
        .where(Invoice.organization_id == org_id, Invoice.id == invoice_id)
    ).scalar_one_or_none()
    if not invoice:
        return None
    return _build_invoice_response(db, invoice)


def list_invoices(
    db: Session,
    org_id: uuid.UUID,
    store_id: Optional[uuid.UUID] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[InvoiceResponse]:
    """List completed Sales Invoices."""
    query = (
        select(Invoice)
        .options(
            selectinload(Invoice.lines),
            selectinload(Invoice.store),
        )
        .where(Invoice.organization_id == org_id)
    )
    if store_id:
        query = query.where(Invoice.store_id == store_id)

    query = query.order_by(Invoice.sale_datetime.desc()).limit(limit).offset(offset)
    invoices = db.execute(query).scalars().all()
    return [_build_invoice_response(db, inv) for inv in invoices]


def _build_invoice_response(db: Session, invoice: Invoice) -> InvoiceResponse:
    """Helper to populate product details and labels for Invoice responses."""
    product_ids = [line.product_id for line in invoice.lines]
    products = {}
    if product_ids:
        rows = db.execute(select(Product).where(Product.id.in_(product_ids))).scalars().all()
        products = {p.id: p for p in rows}

    line_responses = []
    for line in invoice.lines:
        prod = products.get(line.product_id)
        line_responses.append(
            InvoiceLineResponse(
                id=line.id,
                product_id=line.product_id,
                product_sku=prod.sku if prod else None,
                product_name=prod.name if prod else None,
                quantity=line.quantity,
                unit_price=line.unit_price,
                tax_rate_pct=line.tax_rate_pct,
                discount_amount=line.discount_amount,
                line_subtotal=line.line_subtotal,
                tax_amount=line.tax_amount,
                line_total=line.line_total,
                batch_id=line.batch_id,
                barcode_scanned=line.barcode_scanned,
            )
        )

    return InvoiceResponse(
        id=invoice.id,
        organization_id=invoice.organization_id,
        store_id=invoice.store_id,
        store_name=invoice.store.name if invoice.store else None,
        invoice_number=invoice.invoice_number,
        status=invoice.status,
        sale_datetime=invoice.sale_datetime,
        payment_method=invoice.payment_method,
        customer_name=invoice.customer_name,
        customer_phone=invoice.customer_phone,
        cashier_name=invoice.cashier_name,
        subtotal_amount=invoice.subtotal_amount,
        discount_amount=invoice.discount_amount,
        tax_amount=invoice.tax_amount,
        total_amount=invoice.total_amount,
        amount_paid=invoice.amount_paid,
        change_returned=invoice.change_returned,
        notes=invoice.notes,
        created_at=invoice.created_at,
        lines=line_responses,
    )
