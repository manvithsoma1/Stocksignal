"""
FastAPI router for Returns & Refunds (Phase Six).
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
from app.schemas.returns import (
    InvoiceReturnLookupResponse,
    ProcessReturnRequest,
    ReturnOrderResponse,
)
from app.services import returns_service

router = APIRouter(prefix="/api/v1/returns", tags=["Returns & Refunds"])


class ReturnListResponse(BaseModel):
    items: List[ReturnOrderResponse]
    total: int
    limit: int
    offset: int


def _unwrap(val, default_val=None):
    if hasattr(val, "default"):
        from pydantic_core import PydanticUndefined
        if val.default is None or val.default is ... or val.default is PydanticUndefined:
            return default_val
        return val.default
    return val if val is not None else default_val


@router.get("/lookup-invoice/{invoice_identifier}", response_model=InvoiceReturnLookupResponse)
def lookup_invoice(
    invoice_identifier: str,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    current_user: User = Depends(require_permission("returns:process")),
    db: Session = Depends(get_db),
):
    """
    Lookup invoice details and remaining returnable quantity per line item.
    Supports barcode lookup or typing invoice number / UUID.
    """
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, organization_id)
    try:
        res = returns_service.lookup_invoice_for_return(
            db=db,
            org_id=scoped_org,
            invoice_identifier=invoice_identifier,
        )
        if actor:
            enforce_store_scope(db, actor, res.store_id)
        return res
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/", response_model=ReturnOrderResponse, status_code=status.HTTP_201_CREATED)
def process_return(
    payload: ProcessReturnRequest,
    current_user: User = Depends(require_permission("returns:process")),
    db: Session = Depends(get_db),
):
    """
    Process sales return and refund:
    - Enforces maximum returnable quantities per invoice line
    - Generates return order credit note
    - Posts atomic double-entry ledger transactions:
      * SELLABLE items -> MovementType.RETURN_SELLABLE -> BucketType.SELLABLE
      * DAMAGED_UNSELLABLE items -> MovementType.RETURN_UNSELLABLE -> BucketType.QUARANTINED
    """
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, payload.organization_id)
    scoped_store = enforce_store_scope(db, actor, payload.store_id)
    if actor:
        payload = payload.model_copy(update={"organization_id": scoped_org, "store_id": scoped_store, "processed_by": actor.full_name})
    try:
        return returns_service.process_return(db=db, payload=payload)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/", response_model=ReturnListResponse)
def list_returns(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    store_id: Optional[uuid.UUID] = Query(None, description="Filter by store"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_permission("returns:process")),
    db: Session = Depends(get_db),
):
    """
    List sales return orders for an organization.
    """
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

    items = returns_service.list_returns(
        db=db,
        org_id=scoped_org,
        store_id=store_id_val,
        limit=limit_val,
        offset=offset_val,
    )
    return ReturnListResponse(
        items=items,
        total=len(items),
        limit=limit_val,
        offset=offset_val,
    )


@router.get("/{return_id}", response_model=ReturnOrderResponse)
def get_return(
    return_id: uuid.UUID,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    current_user: User = Depends(require_permission("returns:process")),
    db: Session = Depends(get_db),
):
    """
    Get full details of a return order and its line items.
    """
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, organization_id)
    try:
        ret = returns_service.get_return_by_id(
            db=db,
            org_id=scoped_org,
            return_id=return_id,
        )
        if actor:
            enforce_store_scope(db, actor, ret.store_id)
        return ret
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
