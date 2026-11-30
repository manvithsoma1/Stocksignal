"""
FastAPI router for Product Catalogue & Barcode Management API (Phase One).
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
from app.schemas.product import (
    BarcodeCreate,
    BarcodeResponse,
    BarcodeStatusUpdate,
    ProductCreate,
    ProductResponse,
    ProductUpdate,
    ResolvedProductPriceResponse,
)
from app.services import product_service

router = APIRouter(prefix="/api/v1/products", tags=["Product Catalogue & Barcodes"])


class ProductListResponse(BaseModel):
    items: List[ProductResponse]
    total: int
    limit: int
    offset: int


@router.get("", response_model=ProductListResponse, summary="List catalog products with pagination and search")
def list_products(
    organization_id: uuid.UUID = Query(..., description="Organization ID"),
    search: Optional[str] = Query(None, description="Search by product name, SKU, or brand"),
    category: Optional[str] = Query(None, description="Filter by category"),
    status: Optional[str] = Query(None, description="Filter by status (ACTIVE/INACTIVE)"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(require_permission("products:view")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, organization_id)
    items, total = product_service.search_products(
        db=db,
        org_id=scoped_org,
        search=search,
        category=category,
        status=status,
        limit=limit,
        offset=offset,
    )
    return ProductListResponse(items=items, total=total, limit=limit, offset=offset)


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED, summary="Create a new catalog product")
def create_product(
    payload: ProductCreate,
    current_user: User = Depends(require_permission("products:manage")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, payload.organization_id)
    if scoped_org != payload.organization_id:
        payload = payload.model_copy(update={"organization_id": scoped_org})
    try:
        product = product_service.create_product(db, payload)
        return product
    except product_service.DuplicateSKUError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except product_service.DuplicateBarcodeError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/by-barcode/{barcode}", response_model=ResolvedProductPriceResponse, summary="Authoritative barcode resolution for POS")
def get_product_by_barcode(
    barcode: str,
    organization_id: uuid.UUID = Query(..., description="Organization ID"),
    store_id: Optional[uuid.UUID] = Query(None, description="Store ID for store-specific price resolution"),
    current_user: User = Depends(require_permission("pos:access", "products:view")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, organization_id)
    scoped_store = enforce_store_scope(db, actor, store_id)
    try:
        return product_service.resolve_product_by_barcode(
            db=db,
            org_id=scoped_org,
            barcode=barcode,
            store_id=scoped_store,
        )
    except product_service.BarcodeNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except product_service.ProductNotMappedToStoreError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{product_id}/price", summary="Resolve store-specific selling price for a product")
def get_product_price(
    product_id: uuid.UUID,
    organization_id: uuid.UUID = Query(..., description="Organization ID"),
    store_id: Optional[uuid.UUID] = Query(None, description="Store ID for store-specific price resolution"),
    current_user: User = Depends(require_permission("pos:access", "products:view")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, organization_id)
    scoped_store = enforce_store_scope(db, actor, store_id)
    try:
        return product_service.resolve_product_price_by_id(
            db=db,
            org_id=scoped_org,
            product_id=product_id,
            store_id=scoped_store,
        )
    except product_service.ProductNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except product_service.ProductNotMappedToStoreError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/{product_id}", response_model=ProductResponse, summary="Get product details by ID")
def get_product_by_id(
    product_id: uuid.UUID,
    organization_id: uuid.UUID = Query(..., description="Organization ID"),
    current_user: User = Depends(require_permission("products:view")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, organization_id)
    try:
        return product_service.get_product(db, scoped_org, product_id)
    except product_service.ProductNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.put("/{product_id}", response_model=ProductResponse, summary="Update product details and pricing")
def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdate,
    organization_id: uuid.UUID = Query(..., description="Organization ID"),
    current_user: User = Depends(require_permission("products:manage", "pricing:manage")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, organization_id)
    try:
        return product_service.update_product(db, scoped_org, product_id, payload)
    except product_service.ProductNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/{product_id}/barcodes", response_model=BarcodeResponse, status_code=status.HTTP_201_CREATED, summary="Add alternative barcode")
def add_barcode_to_product(
    product_id: uuid.UUID,
    payload: BarcodeCreate,
    organization_id: uuid.UUID = Query(..., description="Organization ID"),
    current_user: User = Depends(require_permission("products:manage")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, organization_id)
    try:
        return product_service.add_barcode(db, scoped_org, product_id, payload)
    except product_service.ProductNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except product_service.DuplicateBarcodeError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.patch("/{product_id}/barcodes/{barcode_id}", response_model=BarcodeResponse, summary="Update barcode active or primary status")
def update_barcode(
    product_id: uuid.UUID,
    barcode_id: uuid.UUID,
    payload: BarcodeStatusUpdate,
    organization_id: uuid.UUID = Query(..., description="Organization ID"),
    current_user: User = Depends(require_permission("products:manage")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, organization_id)
    try:
        return product_service.update_barcode_status(db, scoped_org, barcode_id, payload)
    except product_service.BarcodeNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

