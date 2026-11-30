"""
FastAPI router for POS Billing & Checkout (Phase Five).
"""
from __future__ import annotations

import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import enforce_org_scope, enforce_store_scope, require_permission, resolve_actor
from app.db.session import get_db
from app.models.core import User
from app.schemas.pos import (
    CartItemInput,
    CartValidationResponse,
    InvoiceListResponse,
    InvoiceResponse,
    POSCheckoutRequest,
)
from app.services import pos_service
from app.services.ledger import InsufficientStockError

router = APIRouter(prefix="/api/v1/pos", tags=["POS Billing & Checkout"])


class CartValidationRequest(BaseModel):
    organization_id: uuid.UUID
    store_id: uuid.UUID
    items: List[CartItemInput]


@router.post("/validate-cart", response_model=CartValidationResponse)
def validate_cart(
    payload: CartValidationRequest,
    current_user: User = Depends(require_permission("pos:access")),
    db: Session = Depends(get_db),
):
    """
    Validate a draft cart before checkout.
    Resolves official server-side prices, verifies live sellable stock balances,
    and returns itemized totals without mutating the inventory ledger.
    """
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, payload.organization_id)
    scoped_store = enforce_store_scope(db, actor, payload.store_id)
    try:
        return pos_service.validate_cart(
            db=db,
            org_id=scoped_org,
            store_id=scoped_store,
            items=payload.items,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/checkout", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
def checkout_cart(
    payload: POSCheckoutRequest,
    current_user: User = Depends(require_permission("pos:access")),
    db: Session = Depends(get_db),
):
    """
    Execute atomic POS checkout.
    Deducts stock via MovementType.SALE from BucketType.SELLABLE and creates a Sales Invoice.
    """
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, payload.organization_id)
    scoped_store = enforce_store_scope(db, actor, payload.store_id)
    if actor:
        payload = payload.model_copy(
            update={"organization_id": scoped_org, "store_id": scoped_store, "cashier_name": actor.full_name}
        )
    try:
        return pos_service.checkout_cart(db=db, payload=payload)
    except InsufficientStockError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/invoices", response_model=InvoiceListResponse)
def list_invoices(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    store_id: Optional[uuid.UUID] = Query(None, description="Filter by store"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_permission("pos:invoices:view_own", "pos:invoices:view_store", "pos:invoices:view_org")),
    db: Session = Depends(get_db),
):
    """
    List completed sales invoices for a store with pagination.
    """
    def _unwrap(val, default_val=None):
        if hasattr(val, "default"):
            from pydantic_core import PydanticUndefined
            if val.default is None or val.default is ... or val.default is PydanticUndefined:
                return default_val
            return val.default
        return val if val is not None else default_val

    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, organization_id)
    store_id_val = _unwrap(store_id)
    if actor:
        if store_id_val:
            enforce_store_scope(db, actor, store_id_val)
        elif actor.role.upper() not in {"SUPER_ADMIN", "RETAILER_ADMIN"}:
            store_id_val = actor.store_id
    limit_val = int(_unwrap(limit, 50))
    offset_val = int(_unwrap(offset, 0))

    items = pos_service.list_invoices(
        db=db,
        org_id=scoped_org,
        store_id=store_id_val,
        limit=limit_val,
        offset=offset_val,
    )
    if actor and actor.role.upper() == "CASHIER":
        items = [i for i in items if not i.cashier_name or i.cashier_name == actor.full_name]
    return InvoiceListResponse(
        items=items,
        total=len(items),
        limit=limit_val,
        offset=offset_val,
    )


@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
def get_invoice(
    invoice_id: uuid.UUID,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    current_user: User = Depends(require_permission("pos:invoices:view_own", "pos:invoices:view_store", "pos:invoices:view_org")),
    db: Session = Depends(get_db),
):
    """
    Retrieve full details of a specific Sales Invoice.
    """
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, organization_id)
    invoice = pos_service.get_invoice(db=db, org_id=scoped_org, invoice_id=invoice_id)
    if not invoice:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invoice {invoice_id} not found in this organization",
        )
    if actor:
        enforce_store_scope(db, actor, invoice.store_id)
    return invoice
