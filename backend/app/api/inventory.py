"""
FastAPI router for Inventory Ledger API endpoints.
"""
from __future__ import annotations

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.db.session import SessionLocal
from app.schemas.inventory import (
    BatchBalancesResponse,
    LedgerIntegrityCheckResponse,
    MovementCreate,
    MovementResponse,
    ReclassifyCreate,
    ReversalCreate,
    StockBalanceResponse,
    StoreStockSummaryResponse,
    TransferCreate,
)
from app.services import ledger

router = APIRouter(
    prefix="/api/v1/inventory",
    tags=["inventory"],
    dependencies=[Depends(require_permission("ledger:view"))],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post(
    "/movements",
    response_model=MovementResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record an immutable inventory movement",
)
def record_movement(
    payload: MovementCreate,
    db: Session = Depends(get_db),
):
    try:
        movement = ledger.record_movement(db, payload)
        db.commit()
        db.refresh(movement)
        return movement
    except ledger.EntityNotFoundError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ledger.InsufficientStockError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/movements/{movement_id}/reverse",
    response_model=MovementResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Reverse an existing inventory movement",
)
def record_reversal(
    movement_id: uuid.UUID,
    payload: ReversalCreate,
    organization_id: uuid.UUID = Query(..., description="Organization ID"),
    allow_negative_stock: bool = Query(False, description="Allow reversal to drive balance negative"),
    db: Session = Depends(get_db),
):
    try:
        reversal = ledger.record_reversal(db, movement_id, payload, organization_id, allow_negative_stock=allow_negative_stock)
        db.commit()
        db.refresh(reversal)
        return reversal
    except ledger.EntityNotFoundError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ledger.MovementAlreadyReversedError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/reclassify",
    response_model=MovementResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Reclassify inventory between buckets (e.g. SELLABLE to QUARANTINED)",
)
def record_reclassify(
    payload: ReclassifyCreate,
    db: Session = Depends(get_db),
):
    try:
        movement = ledger.record_reclassify(db, payload)
        db.commit()
        db.refresh(movement)
        return movement
    except ledger.EntityNotFoundError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ledger.InsufficientStockError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/transfers",
    response_model=List[MovementResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Transfer stock between two stores",
)
def record_transfer(
    payload: TransferCreate,
    db: Session = Depends(get_db),
):
    try:
        outbound, inbound = ledger.record_transfer(db, payload)
        db.commit()
        db.refresh(outbound)
        db.refresh(inbound)
        return [outbound, inbound]
    except ledger.EntityNotFoundError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except ledger.InsufficientStockError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get(
    "/balance",
    response_model=StockBalanceResponse,
    summary="Get current stock balance by store and product",
)
def get_balance(
    organization_id: uuid.UUID = Query(...),
    store_id: uuid.UUID = Query(...),
    product_id: uuid.UUID = Query(...),
    db: Session = Depends(get_db),
):
    return ledger.get_stock_balance(db, organization_id, store_id, product_id)


@router.get(
    "/batches",
    response_model=BatchBalancesResponse,
    summary="Get batch-level balances by store and product",
)
def get_batches(
    organization_id: uuid.UUID = Query(...),
    store_id: uuid.UUID = Query(...),
    product_id: uuid.UUID = Query(...),
    db: Session = Depends(get_db),
):
    return ledger.get_batch_balances(db, organization_id, store_id, product_id)


@router.get(
    "/balances/store",
    response_model=StoreStockSummaryResponse,
    summary="Get comprehensive store-wide stock balance matrix with valuation and status",
)
def get_store_stock_summary(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    store_id: uuid.UUID = Query(..., description="Store to query"),
    search: Optional[str] = Query(None, description="Search by SKU, product name, or category"),
    low_stock_only: bool = Query(False, description="Filter for low stock or out of stock SKUs only"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return ledger.get_store_stock_summary(
        db=db,
        organization_id=organization_id,
        store_id=store_id,
        search=search,
        low_stock_only=low_stock_only,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/integrity",
    response_model=LedgerIntegrityCheckResponse,
    summary="Audit double-entry ledger balance integrity and zero imbalance proof",
)
def check_ledger_integrity(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    store_id: uuid.UUID = Query(..., description="Store scope"),
    db: Session = Depends(get_db),
):
    return ledger.verify_ledger_integrity(
        db=db,
        organization_id=organization_id,
        store_id=store_id,
    )


@router.get(
    "/history",
    response_model=List[MovementResponse],
    summary="Get movement ledger history with filtering",
)
def get_history(
    organization_id: uuid.UUID = Query(...),
    store_id: Optional[uuid.UUID] = Query(None),
    product_id: Optional[uuid.UUID] = Query(None),
    movement_type: Optional[str] = Query(None, description="Filter by movement type (SALE, GRN_RECEIPT, etc.)"),
    search: Optional[str] = Query(None, description="Search document ID, notes, or idempotency key"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    def _unwrap(val, default_val=None):
        if hasattr(val, "default"):
            from pydantic_core import PydanticUndefined
            if val.default is None or val.default is ... or val.default is PydanticUndefined:
                return default_val
            return val.default
        return val if val is not None else default_val

    store_id_val = _unwrap(store_id)
    product_id_val = _unwrap(product_id)
    movement_type_val = _unwrap(movement_type)
    search_val = _unwrap(search)
    limit_val = int(_unwrap(limit, 50))
    offset_val = int(_unwrap(offset, 0))

    return ledger.get_movement_history(
        db=db,
        organization_id=organization_id,
        store_id=store_id_val,
        product_id=product_id_val,
        movement_type=movement_type_val,
        search=search_val,
        limit=limit_val,
        offset=offset_val,
    )

