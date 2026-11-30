"""
FastAPI router for Physical Stock Count & Reconciliation (Phase Eight).
"""
from __future__ import annotations

import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.db.session import get_db
from app.schemas.stock_count import (
    RecordCountItemsRequest,
    StockCountCommitRequest,
    StockCountSessionCreate,
    StockCountSessionResponse,
)
from app.services import stock_count_service

router = APIRouter(
    prefix="/api/v1/stock-counts",
    tags=["Physical Stock Counts"],
    dependencies=[Depends(require_permission("stock_counts:view", "stock_counts:manage"))],
)


class StockCountSessionListResponse(BaseModel):
    items: List[StockCountSessionResponse]
    total: int


def _unwrap(val, default_val=None):
    if hasattr(val, "default"):
        from pydantic_core import PydanticUndefined
        if val.default is None or val.default is ... or val.default is PydanticUndefined:
            return default_val
        return val.default
    return val if val is not None else default_val


@router.post("/sessions", response_model=StockCountSessionResponse, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: StockCountSessionCreate,
    db: Session = Depends(get_db),
):
    """
    Create a new physical stock count session for a store.
    Pre-populates the sheet with active products and snapshot balances.
    """
    try:
        return stock_count_service.create_stock_count_session(db=db, session_in=payload)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/sessions", response_model=StockCountSessionListResponse)
def list_sessions(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    store_id: Optional[uuid.UUID] = Query(None, description="Optional store filter"),
    session_status: Optional[str] = Query(None, alias="status", description="Optional status filter"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """List physical stock count sessions for an organization."""
    try:
        store_id_val = _unwrap(store_id)
        status_val = _unwrap(session_status)
        limit_val = int(_unwrap(limit, 50))

        items = stock_count_service.list_stock_count_sessions(
            db=db,
            org_id=organization_id,
            store_id=store_id_val,
            status=status_val,
            limit=limit_val,
        )
        return StockCountSessionListResponse(items=items, total=len(items))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/sessions/{session_id}", response_model=StockCountSessionResponse)
def get_session(
    session_id: uuid.UUID,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    db: Session = Depends(get_db),
):
    """Get full details of a stock count session including items and discrepancies."""
    try:
        return stock_count_service.get_stock_count_session(
            db=db,
            org_id=organization_id,
            session_id=session_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/sessions/{session_id}/items", response_model=StockCountSessionResponse)
def record_counts(
    session_id: uuid.UUID,
    payload: RecordCountItemsRequest,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    db: Session = Depends(get_db),
):
    """
    Record or update physically counted quantities on a count session.
    Automatically recalculates variances and discrepancy classifications.
    """
    try:
        return stock_count_service.record_count_items(
            db=db,
            org_id=organization_id,
            session_id=session_id,
            req=payload,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/sessions/{session_id}/review", response_model=StockCountSessionResponse)
def review_session(
    session_id: uuid.UUID,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    db: Session = Depends(get_db),
):
    """
    Perform audit review of count session against live ledger balances.
    Updates all variances and discrepancy classifications; marks session REVIEWED.
    """
    try:
        return stock_count_service.review_stock_count_session(
            db=db,
            org_id=organization_id,
            session_id=session_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/sessions/{session_id}/commit", response_model=StockCountSessionResponse)
def commit_session(
    session_id: uuid.UUID,
    payload: StockCountCommitRequest,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    db: Session = Depends(get_db),
):
    """
    Manager Approval & Ledger Adjustment:
    Applies double-entry inventory ledger movements for all non-zero variances.
    Marks session COMMITTED and writes audit trail.
    """
    try:
        return stock_count_service.commit_stock_count_session(
            db=db,
            org_id=organization_id,
            session_id=session_id,
            commit_req=payload,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/sessions/{session_id}/cancel", response_model=StockCountSessionResponse)
def cancel_session(
    session_id: uuid.UUID,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    db: Session = Depends(get_db),
):
    """Cancel an open count session without adjusting inventory."""
    try:
        return stock_count_service.cancel_stock_count_session(
            db=db,
            org_id=organization_id,
            session_id=session_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
