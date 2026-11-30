"""
FastAPI router for Goods Receiving & Goods Receipt Notes (GRN) (Phase Four).
"""
from __future__ import annotations

import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.db.session import get_db
from app.schemas.grn import (
    GRNCreate,
    GRNResponse,
    GRNReceiveResult,
    GRNUpdateRequest,
)
from app.services import grn_service

router = APIRouter(
    prefix="/api/v1/grn",
    tags=["Goods Receiving (GRN)"],
    dependencies=[Depends(require_permission("grn:view", "grn:manage"))],
)


class GRNListResponse(BaseModel):
    items: List[GRNResponse]
    total: int
    limit: int
    offset: int


@router.post("/", response_model=GRNResponse, status_code=status.HTTP_201_CREATED)
def create_goods_receipt_note(
    payload: GRNCreate,
    db: Session = Depends(get_db),
):
    """
    Create a new Goods Receipt Note in DRAFT status, or immediately post to ledger if auto_receive=True.
    """
    try:
        grn = grn_service.create_goods_receipt_note(db, payload)
        response = grn_service.get_goods_receipt_note(db, payload.organization_id, grn.id)
        if not response:
            raise HTTPException(status_code=500, detail="Failed to retrieve created GRN")
        return response
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/", response_model=GRNListResponse)
def list_goods_receipt_notes(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    store_id: Optional[uuid.UUID] = Query(None, description="Filter by store"),
    status: Optional[str] = Query(None, description="Filter by status (DRAFT, RECEIVED, CANCELLED)"),
    po_id: Optional[uuid.UUID] = Query(None, description="Filter by Purchase Order"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """
    List Goods Receipt Notes with pagination and filters.
    """
    def _unwrap(val, default_val=None):
        if hasattr(val, "default"):
            from pydantic_core import PydanticUndefined
            if val.default is None or val.default is ... or val.default is PydanticUndefined:
                return default_val
            return val.default
        return val if val is not None else default_val

    store_id_val = _unwrap(store_id)
    status_val = _unwrap(status)
    po_id_val = _unwrap(po_id)
    limit_val = int(_unwrap(limit, 50))
    offset_val = int(_unwrap(offset, 0))

    items = grn_service.list_goods_receipt_notes(
        db=db,
        organization_id=organization_id,
        store_id=store_id_val,
        status=status_val,
        po_id=po_id_val,
        limit=limit_val,
        offset=offset_val,
    )
    return GRNListResponse(
        items=items,
        total=len(items),
        limit=limit_val,
        offset=offset_val,
    )


@router.get("/{grn_id}", response_model=GRNResponse)
def get_goods_receipt_note(
    grn_id: uuid.UUID,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    db: Session = Depends(get_db),
):
    """
    Retrieve full details of a specific Goods Receipt Note including line items.
    """
    grn = grn_service.get_goods_receipt_note(db, organization_id=organization_id, grn_id=grn_id)
    if not grn:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Goods Receipt Note {grn_id} not found in this organization",
        )
    return grn


@router.patch("/{grn_id}", response_model=GRNResponse)
def update_goods_receipt_note(
    grn_id: uuid.UUID,
    payload: GRNUpdateRequest,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    db: Session = Depends(get_db),
):
    """Update GRN supplier invoice number, received date, or notes."""
    try:
        return grn_service.update_goods_receipt_note(
            db=db,
            organization_id=organization_id,
            grn_id=grn_id,
            supplier_invoice_number=payload.supplier_invoice_number,
            received_date=payload.received_date,
            notes=payload.notes,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/{grn_id}/receive", response_model=GRNReceiveResult)
def receive_goods_receipt_note(
    grn_id: uuid.UUID,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    db: Session = Depends(get_db),
):
    """
    Commit a Goods Receipt Note directly to the double-entry inventory ledger.
    Posts MovementType.GRN_RECEIPT -> SELLABLE for accepted units and QUARANTINED for rejected units.
    """
    try:
        result = grn_service.receive_goods_receipt_note(
            db=db,
            organization_id=organization_id,
            grn_id=grn_id,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{grn_id}/cancel", response_model=GRNResponse)
def cancel_goods_receipt_note(
    grn_id: uuid.UUID,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    db: Session = Depends(get_db),
):
    """
    Cancel a DRAFT Goods Receipt Note.
    """
    try:
        grn_service.cancel_goods_receipt_note(
            db=db,
            organization_id=organization_id,
            grn_id=grn_id,
        )
        response = grn_service.get_goods_receipt_note(db, organization_id=organization_id, grn_id=grn_id)
        if not response:
            raise HTTPException(status_code=500, detail="Failed to retrieve cancelled GRN")
        return response
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
