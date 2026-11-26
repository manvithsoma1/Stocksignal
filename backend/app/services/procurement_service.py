"""
Procurement Service Layer: Suppliers & Purchase Orders (Phase Three).

Strict Tenant Isolation & Integrity:
- All queries scope by organization_id.
- Validates cross-tenant boundaries between supplier, store, and products.
- Invariant: Purchase order creation/issuance does NOT mutate the inventory ledger.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional, Tuple
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session, joinedload

from app.models.core import Supplier, PurchaseOrder, PurchaseOrderLine, Store, Product
from app.schemas.procurement import (
    SupplierCreate,
    SupplierUpdate,
    PurchaseOrderCreate,
    PurchaseOrderUpdate,
    PurchaseOrderStatusUpdate,
)


class ProcurementError(Exception):
    """Base error for procurement module."""


class SupplierNotFoundError(ProcurementError):
    pass


class DuplicateSupplierCodeError(ProcurementError):
    pass


class PurchaseOrderNotFoundError(ProcurementError):
    pass


class DuplicatePONumberError(ProcurementError):
    pass


class InvalidPOStateTransitionError(ProcurementError):
    pass


class InvalidProcurementDataError(ProcurementError):
    pass


# =========================================================================== #
# Supplier Operations                                                         #
# =========================================================================== #

def create_supplier(db: Session, payload: SupplierCreate) -> Supplier:
    """Create a new supplier within an organization with code uniqueness check."""
    cleaned_code = payload.supplier_code.strip().upper()
    existing = db.execute(
        select(Supplier).where(
            Supplier.organization_id == payload.organization_id,
            Supplier.supplier_code == cleaned_code,
        )
    ).scalar_one_or_none()
    if existing:
        raise DuplicateSupplierCodeError(
            f"Supplier code '{cleaned_code}' already exists in this organization."
        )

    supplier = Supplier(
        id=uuid.uuid4(),
        organization_id=payload.organization_id,
        supplier_code=cleaned_code,
        name=payload.name.strip(),
        contact_person=payload.contact_person.strip() if payload.contact_person else None,
        email=payload.email.strip().lower() if payload.email else None,
        phone=payload.phone.strip() if payload.phone else None,
        address=payload.address.strip() if payload.address else None,
        gstin=payload.gstin.strip().upper() if payload.gstin else None,
        payment_terms_days=payload.payment_terms_days,
        is_active=payload.is_active,
    )
    db.add(supplier)
    db.commit()
    db.refresh(supplier)
    return supplier


def update_supplier(db: Session, org_id: uuid.UUID, supplier_id: uuid.UUID, payload: SupplierUpdate) -> Supplier:
    """Update supplier profile fields."""
    supplier = get_supplier(db, org_id, supplier_id)

    if payload.name is not None:
        supplier.name = payload.name.strip()
    if payload.contact_person is not None:
        supplier.contact_person = payload.contact_person.strip() if payload.contact_person else None
    if payload.email is not None:
        supplier.email = payload.email.strip().lower() if payload.email else None
    if payload.phone is not None:
        supplier.phone = payload.phone.strip() if payload.phone else None
    if payload.address is not None:
        supplier.address = payload.address.strip() if payload.address else None
    if payload.gstin is not None:
        supplier.gstin = payload.gstin.strip().upper() if payload.gstin else None
    if payload.payment_terms_days is not None:
        supplier.payment_terms_days = payload.payment_terms_days
    if payload.is_active is not None:
        supplier.is_active = payload.is_active

    db.commit()
    db.refresh(supplier)
    return supplier


def get_supplier(db: Session, org_id: uuid.UUID, supplier_id: uuid.UUID) -> Supplier:
    """Retrieve supplier scoped by organization."""
    supplier = db.execute(
        select(Supplier).where(
            Supplier.organization_id == org_id,
            Supplier.id == supplier_id,
        )
    ).scalar_one_or_none()
    if not supplier:
        raise SupplierNotFoundError(f"Supplier '{supplier_id}' not found for organization '{org_id}'.")
    return supplier


def list_suppliers(
    db: Session,
    org_id: uuid.UUID,
    search: Optional[str] = None,
    is_active: Optional[bool] = None,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[List[Supplier], int]:
    """List suppliers with search and pagination."""
    query = select(Supplier).where(Supplier.organization_id == org_id)

    if is_active is not None:
        query = query.where(Supplier.is_active == is_active)

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                Supplier.name.ilike(term),
                Supplier.supplier_code.ilike(term),
                Supplier.gstin.ilike(term),
            )
        )

    total = db.execute(select(func.count()).select_from(query.subquery())).scalar() or 0
    items = db.execute(
        query.order_by(Supplier.name.asc()).limit(limit).offset(offset)
    ).scalars().all()
    return list(items), total


# =========================================================================== #
# Purchase Order Operations                                                   #
# =========================================================================== #

def create_purchase_order(db: Session, payload: PurchaseOrderCreate) -> PurchaseOrder:
    """Create a new Purchase Order with validated lines and calculated totals."""
    org_id = payload.organization_id

    # 1. Validate Store
    store = db.execute(
        select(Store).where(
            Store.organization_id == org_id,
            Store.id == payload.store_id,
        )
    ).scalar_one_or_none()
    if not store:
        raise InvalidProcurementDataError(f"Store '{payload.store_id}' does not exist in this organization.")

    # 2. Validate Supplier
    supplier = db.execute(
        select(Supplier).where(
            Supplier.organization_id == org_id,
            Supplier.id == payload.supplier_id,
        )
    ).scalar_one_or_none()
    if not supplier:
        raise SupplierNotFoundError(f"Supplier '{payload.supplier_id}' not found.")
    if not supplier.is_active:
        raise InvalidProcurementDataError(f"Supplier '{supplier.name}' is inactive.")

    # 3. Generate or validate PO number
    if payload.po_number and payload.po_number.strip():
        po_num = payload.po_number.strip().upper()
        existing = db.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.organization_id == org_id,
                PurchaseOrder.po_number == po_num,
            )
        ).scalar_one_or_none()
        if existing:
            raise DuplicatePONumberError(f"Purchase order number '{po_num}' already exists in this organization.")
    else:
        # Autogenerate: PO-<STORE>-<YYYYMMDD>-<4 hex>
        today_str = date.today().strftime("%Y%m%d")
        po_num = f"PO-{store.store_code}-{today_str}-{uuid.uuid4().hex[:4].upper()}"

    # 4. Process and compute lines
    po_id = uuid.uuid4()
    subtotal = Decimal("0.000")
    total_tax = Decimal("0.000")
    po_lines = []

    for line in payload.lines:
        prod = db.execute(
            select(Product).where(
                Product.organization_id == org_id,
                Product.id == line.product_id,
            )
        ).scalar_one_or_none()
        if not prod:
            raise InvalidProcurementDataError(f"Product '{line.product_id}' not found in organization.")
        if prod.status != "ACTIVE":
            raise InvalidProcurementDataError(f"Product '{prod.name}' is inactive.")

        qty = line.ordered_quantity.quantize(Decimal("0.001"))
        cost = line.unit_cost.quantize(Decimal("0.001"))
        tax_pct = line.tax_rate_pct.quantize(Decimal("0.01"))

        line_subtotal = (qty * cost).quantize(Decimal("0.001"))
        line_tax = (line_subtotal * (tax_pct / Decimal("100.00"))).quantize(Decimal("0.001"))
        line_tot = (line_subtotal + line_tax).quantize(Decimal("0.001"))

        subtotal += line_subtotal
        total_tax += line_tax

        po_lines.append(
            PurchaseOrderLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                purchase_order_id=po_id,
                product_id=prod.id,
                ordered_quantity=qty,
                received_quantity=Decimal("0.000"),
                unit_cost=cost,
                tax_rate_pct=tax_pct,
                line_total=line_tot,
                notes=line.notes.strip() if line.notes else None,
            )
        )

    grand_total = (subtotal + total_tax).quantize(Decimal("0.001"))

    po = PurchaseOrder(
        id=po_id,
        organization_id=org_id,
        store_id=payload.store_id,
        supplier_id=payload.supplier_id,
        po_number=po_num,
        status="DRAFT",
        order_date=payload.order_date or date.today(),
        expected_delivery_date=payload.expected_delivery_date,
        subtotal_amount=subtotal,
        tax_amount=total_tax,
        total_amount=grand_total,
        notes=payload.notes.strip() if payload.notes else None,
        lines=po_lines,
    )

    db.add(po)
    db.commit()
    db.refresh(po)
    return po


def get_purchase_order(db: Session, org_id: uuid.UUID, po_id: uuid.UUID) -> PurchaseOrder:
    """Retrieve full Purchase Order details with lines and product info."""
    po = db.execute(
        select(PurchaseOrder)
        .options(
            joinedload(PurchaseOrder.lines).joinedload(PurchaseOrderLine.product),
            joinedload(PurchaseOrder.supplier),
            joinedload(PurchaseOrder.store),
        )
        .where(
            PurchaseOrder.organization_id == org_id,
            PurchaseOrder.id == po_id,
        )
    ).unique().scalar_one_or_none()

    if not po:
        raise PurchaseOrderNotFoundError(f"Purchase Order '{po_id}' not found for organization '{org_id}'.")
    return po


def list_purchase_orders(
    db: Session,
    org_id: uuid.UUID,
    store_id: Optional[uuid.UUID] = None,
    supplier_id: Optional[uuid.UUID] = None,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[List[PurchaseOrder], int]:
    """List purchase orders with store/supplier/status filtering and line counts."""
    query = (
        select(PurchaseOrder)
        .options(
            joinedload(PurchaseOrder.supplier),
            joinedload(PurchaseOrder.store),
            joinedload(PurchaseOrder.lines),
        )
        .where(PurchaseOrder.organization_id == org_id)
    )

    if store_id:
        query = query.where(PurchaseOrder.store_id == store_id)
    if supplier_id:
        query = query.where(PurchaseOrder.supplier_id == supplier_id)
    if status:
        query = query.where(PurchaseOrder.status == status.strip().upper())

    total = db.execute(select(func.count(PurchaseOrder.id)).where(PurchaseOrder.organization_id == org_id)).scalar() or 0
    items = db.execute(
        query.order_by(PurchaseOrder.created_at.desc()).limit(limit).offset(offset)
    ).unique().scalars().all()

    return list(items), total


def update_purchase_order_status(
    db: Session,
    org_id: uuid.UUID,
    po_id: uuid.UUID,
    payload: PurchaseOrderStatusUpdate,
) -> PurchaseOrder:
    """Manage lifecycle status transitions of a Purchase Order."""
    po = get_purchase_order(db, org_id, po_id)
    current_status = po.status
    target_status = payload.status

    # Validate transition
    allowed_transitions = {
        "DRAFT": {"ISSUED", "CANCELLED"},
        "ISSUED": {"CANCELLED", "PARTIALLY_RECEIVED", "COMPLETED"},
        "PARTIALLY_RECEIVED": {"COMPLETED", "CANCELLED"},
        "COMPLETED": set(),  # Terminal state
        "CANCELLED": set(),  # Terminal state
    }

    if target_status not in allowed_transitions.get(current_status, set()):
        raise InvalidPOStateTransitionError(
            f"Cannot transition Purchase Order from '{current_status}' to '{target_status}'. "
            f"Allowed next states: {sorted(allowed_transitions.get(current_status, set())) or 'None (Terminal state)'}"
        )

    po.status = target_status
    db.commit()
    db.refresh(po)
    return po

