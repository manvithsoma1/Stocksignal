"""
FastAPI router for Supplier & Purchase Order Procurement (Phase Three).
"""
from __future__ import annotations

import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.db.session import get_db
from app.schemas.procurement import (
    SupplierCreate,
    SupplierUpdate,
    SupplierResponse,
    PurchaseOrderCreate,
    PurchaseOrderStatusUpdate,
    PurchaseOrderResponse,
    PurchaseOrderDetailResponse,
    POLineResponse,
)
from app.services import procurement_service

router = APIRouter(
    prefix="/api/v1/procurement",
    tags=["Procurement & Suppliers"],
    dependencies=[Depends(require_permission("procurement:view", "procurement:manage"))],
)


class SupplierListResponse(BaseModel):
    items: List[SupplierResponse]
    total: int
    limit: int
    offset: int


class PurchaseOrderListResponse(BaseModel):
    items: List[PurchaseOrderResponse]
    total: int
    limit: int
    offset: int


# =========================================================================== #
# Supplier Endpoints                                                          #
# =========================================================================== #

@router.get("/suppliers", response_model=SupplierListResponse, summary="List suppliers with search and pagination")
def list_suppliers(
    organization_id: uuid.UUID = Query(..., description="Organization ID"),
    search: Optional[str] = Query(None, description="Search by name, code, or GSTIN"),
    is_active: Optional[bool] = Query(None, description="Filter active/inactive suppliers"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    items, total = procurement_service.list_suppliers(
        db=db,
        org_id=organization_id,
        search=search,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )
    return SupplierListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("/suppliers", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED, summary="Create a new supplier")
def create_supplier(
    payload: SupplierCreate,
    db: Session = Depends(get_db),
):
    try:
        return procurement_service.create_supplier(db=db, payload=payload)
    except procurement_service.DuplicateSupplierCodeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except procurement_service.ProcurementError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/suppliers/{supplier_id}", response_model=SupplierResponse, summary="Get supplier details")
def get_supplier(
    supplier_id: uuid.UUID,
    organization_id: uuid.UUID = Query(...),
    db: Session = Depends(get_db),
):
    try:
        return procurement_service.get_supplier(db=db, org_id=organization_id, supplier_id=supplier_id)
    except procurement_service.SupplierNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.put("/suppliers/{supplier_id}", response_model=SupplierResponse, summary="Update supplier profile")
def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdate,
    organization_id: uuid.UUID = Query(...),
    db: Session = Depends(get_db),
):
    try:
        return procurement_service.update_supplier(
            db=db,
            org_id=organization_id,
            supplier_id=supplier_id,
            payload=payload,
        )
    except procurement_service.SupplierNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


# =========================================================================== #
# Purchase Order Endpoints                                                    #
# =========================================================================== #

@router.get("/purchase-orders", response_model=PurchaseOrderListResponse, summary="List purchase orders")
def list_purchase_orders(
    organization_id: uuid.UUID = Query(..., description="Organization ID"),
    store_id: Optional[uuid.UUID] = Query(None),
    supplier_id: Optional[uuid.UUID] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    items, total = procurement_service.list_purchase_orders(
        db=db,
        org_id=organization_id,
        store_id=store_id,
        supplier_id=supplier_id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    po_responses = []
    for po in items:
        resp = PurchaseOrderResponse.model_validate(po)
        resp.supplier_name = po.supplier.name if po.supplier else None
        resp.store_name = po.store.name if po.store else None
        resp.lines_count = len(po.lines) if po.lines else 0
        po_responses.append(resp)

    return PurchaseOrderListResponse(items=po_responses, total=total, limit=limit, offset=offset)


@router.post("/purchase-orders", response_model=PurchaseOrderDetailResponse, status_code=status.HTTP_201_CREATED, summary="Create a new Purchase Order")
def create_purchase_order(
    payload: PurchaseOrderCreate,
    db: Session = Depends(get_db),
):
    try:
        po = procurement_service.create_purchase_order(db=db, payload=payload)
        # Hydrate detail response
        return _build_po_detail(po)
    except procurement_service.DuplicatePONumberError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except (procurement_service.SupplierNotFoundError, procurement_service.InvalidProcurementDataError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/purchase-orders/{po_id}", response_model=PurchaseOrderDetailResponse, summary="Get full Purchase Order details with line items")
def get_purchase_order(
    po_id: uuid.UUID,
    organization_id: uuid.UUID = Query(...),
    db: Session = Depends(get_db),
):
    try:
        po = procurement_service.get_purchase_order(db=db, org_id=organization_id, po_id=po_id)
        return _build_po_detail(po)
    except procurement_service.PurchaseOrderNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.patch("/purchase-orders/{po_id}/status", response_model=PurchaseOrderDetailResponse, summary="Transition Purchase Order lifecycle status")
def update_purchase_order_status(
    po_id: uuid.UUID,
    payload: PurchaseOrderStatusUpdate,
    organization_id: uuid.UUID = Query(...),
    db: Session = Depends(get_db),
):
    try:
        po = procurement_service.update_purchase_order_status(
            db=db,
            org_id=organization_id,
            po_id=po_id,
            payload=payload,
        )
        return _build_po_detail(po)
    except procurement_service.PurchaseOrderNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except procurement_service.InvalidPOStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


def _build_po_detail(po) -> PurchaseOrderDetailResponse:
    resp = PurchaseOrderDetailResponse.model_validate(po)
    resp.supplier_name = po.supplier.name if po.supplier else None
    resp.store_name = po.store.name if po.store else None
    resp.lines_count = len(po.lines) if po.lines else 0

    lines_out = []
    if po.lines:
        for line in po.lines:
            line_resp = POLineResponse.model_validate(line)
            if line.product:
                line_resp.product_sku = line.product.sku
                line_resp.product_name = line.product.name
            lines_out.append(line_resp)
    resp.lines = lines_out
    return resp

