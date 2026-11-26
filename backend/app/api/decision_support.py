"""
API router for inventory reconciliation, perishable risks, and recommendations.
"""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Annotated, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.core import Batch, BucketType, Product, Store, StoreProduct
from app.models.uploads import DataUploadBatch, UploadStatus
from app.services import ledger, outcome_tracking, perishable, reconciliation, recommendations
from app.services.forecasting import inference

router = APIRouter(prefix="/api/v1/decision-support", tags=["Decision Support & Integrity"])


class ReconcileRequest(BaseModel):
    organization_id: uuid.UUID
    store_id: uuid.UUID
    product_id: uuid.UUID
    counts: dict[BucketType, Decimal]


class ApproveRecommendationRequest(BaseModel):
    organization_id: uuid.UUID
    approver_name: str = "Store Manager"
    notes: Optional[str] = None


class RejectRecommendationRequest(BaseModel):
    organization_id: uuid.UUID
    rejecter_name: str = "Store Manager"
    reason: str = "Operationally unfeasible"


class AssignRecommendationRequest(BaseModel):
    organization_id: uuid.UUID
    assignee_name: str


class ExecuteRecommendationRequest(BaseModel):
    organization_id: uuid.UUID
    execution_notes: str = "Action executed on floor"


class VerifyRecommendationRequest(BaseModel):
    organization_id: uuid.UUID
    verifier_name: str
    realized_benefit: Decimal
    outcome_notes: str


@router.get("/stores")
def get_stores(
    organization_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
):
    """List all stores for selector dropdowns."""
    query = select(Store)
    if organization_id:
        query = query.where(Store.organization_id == organization_id)
    stores = db.execute(query).scalars().all()
    return [
        {
            "id": s.id,
            "organization_id": s.organization_id,
            "store_code": s.store_code,
            "name": s.name,
            "status": s.status,
        }
        for s in stores
    ]


def _build_store_recommendations(
    db: Session,
    organization_id: uuid.UUID,
    store_id: uuid.UUID,
    sp_list: Sequence[StoreProduct],
) -> list[recommendations.ActionRecommendation]:
    """Helper to generate and persist store recommendations efficiently in minimal queries."""
    if not sp_list:
        return []

    # 1. Preload products & store stock balances in 2 queries instead of 2 * N
    products = db.execute(
        select(Product).where(Product.organization_id == organization_id)
    ).scalars().all()
    prod_map = {p.id: p for p in products}

    balances_map = ledger.get_store_stock_balances(db, organization_id, store_id)

    stock_levels = []
    for sp in sp_list:
        prod = prod_map.get(sp.product_id)
        bal = balances_map.get(sp.product_id)
        sellable_qty = bal.sellable if bal else Decimal("0.000")
        stock_levels.append({
            "org_id": organization_id,
            "store_id": store_id,
            "product_id": sp.product_id,
            "sku": prod.sku if prod else str(sp.product_id),
            "store_code": "",
            "current_sellable": sellable_qty,
            "reorder_level": sp.reorder_level,
            "target_stock": sp.target_stock_level,
        })

    # 2. Only assess perishable products that actually have batches in this store
    batch_pids = set(
        db.execute(
            select(Batch.product_id).where(
                Batch.organization_id == organization_id,
                Batch.store_id == store_id,
            ).distinct()
        ).scalars().all()
    )

    perishable_reports = []
    for pid in batch_pids:
        p_report = perishable.assess_product(
            db=db,
            org_id=organization_id,
            store_id=store_id,
            product_id=pid,
        )
        if p_report.batches:
            perishable_reports.append(p_report)

    recs = recommendations.generate_recommendations(
        perishable_reports=perishable_reports,
        stock_levels=stock_levels,
    )

    try:
        outcome_tracking.persist_recommendations(db, recs)
    except Exception:
        db.rollback()

    return recs


@router.get("/overview")
def get_store_overview(
    organization_id: uuid.UUID,
    store_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """
    Returns real-time dynamic dashboard summary metrics for a store:
      - Total active SKUs
      - Current total on-hand stock (sellable & quarantined)
      - Urgent perishable batch count & estimated value at risk
      - Total pending action recommendations
    """
    # 1. Active SKUs
    sp_count = db.execute(
        select(StoreProduct).where(
            StoreProduct.organization_id == organization_id,
            StoreProduct.store_id == store_id,
            StoreProduct.is_active == True,
        )
    ).scalars().all()
    active_skus = len(sp_count)

    # 2. Perishable risks
    urgent_batches = perishable.find_urgent_batches(
        db=db,
        org_id=organization_id,
        store_id=store_id,
        min_tier=perishable.RiskTier.WATCH,
    )
    total_val_at_risk = sum(b.value_at_risk for b in urgent_batches)

    # 3. Generate and persist recommendations in batch
    recs = _build_store_recommendations(db, organization_id, store_id, sp_count)

    # 4. Live Ledger Stock Truth Aggregation
    balances_map = ledger.get_store_stock_balances(db, organization_id, store_id)
    total_sellable_units = sum(b.sellable for b in balances_map.values())
    total_quarantined_units = sum(b.quarantined for b in balances_map.values())
    total_physical_units = total_sellable_units + total_quarantined_units

    products = db.execute(
        select(Product).where(Product.organization_id == organization_id)
    ).scalars().all()
    prod_map = {p.id: p for p in products}

    total_inventory_valuation = sum(
        (b.sellable * prod_map[pid].base_purchase_price)
        for pid, b in balances_map.items()
        if pid in prod_map and b.sellable > Decimal("0.000")
    )
    out_of_stock_count = sum(1 for sp in sp_count if balances_map.get(sp.product_id) is None or balances_map[sp.product_id].sellable <= Decimal("0.000"))
    low_stock_count = sum(
        1 for sp in sp_count
        if balances_map.get(sp.product_id)
        and balances_map[sp.product_id].sellable > Decimal("0.000")
        and sp.reorder_level is not None
        and balances_map[sp.product_id].sellable <= sp.reorder_level
    )

    # 5. Distinguish Demo Data vs. Real Uploaded Data
    real_upload_count = []
    try:
        real_upload_count = db.execute(
            select(DataUploadBatch).where(
                DataUploadBatch.organization_id == organization_id,
                DataUploadBatch.status == UploadStatus.COMPLETED,
            )
        ).scalars().all()
    except Exception:
        real_upload_count = []

    data_mode = "REAL_DATA_MODE" if len(real_upload_count) > 0 else "DEMO_SEED_MODE"

    # Serialize dataclass objects so FastAPI can JSON-encode them
    def _serialize_batch(b: perishable.BatchRiskAssessment) -> dict:
        return {
            "batch_id": str(b.batch_id),
            "batch_code": b.batch_code,
            "sku": b.sku,
            "expiry_date": b.expiry_date.isoformat() if b.expiry_date else None,
            "days_remaining": b.days_remaining,
            "current_qty": float(b.current_qty),
            "estimated_unsold_qty": float(b.estimated_unsold_qty),
            "value_at_risk": float(b.value_at_risk),
            "risk_tier": b.risk_tier.value,
            "fefo_rank": b.fefo_rank,
            "confidence_level": b.confidence_level,
            "assumptions": b.assumptions,
            "notes": b.notes,
        }

    def _serialize_rec(r: recommendations.ActionRecommendation) -> dict:
        return {
            "recommendation_id": r.recommendation_id,
            "sku": r.sku,
            "action_type": r.action_type.value,
            "priority": r.priority.value,
            "reason": r.reason,
            "suggested_action_summary": r.suggested_action_summary,
            "predicted_opportunity_value": float(r.predicted_opportunity_value),
            "estimated_benefit_value": float(r.estimated_benefit_value),
            "requires_approval": r.requires_approval,
            "status": r.status,
        }

    return {
        "organization_id": organization_id,
        "store_id": store_id,
        "data_mode": data_mode,
        "uploaded_datasets_count": len(real_upload_count),
        "active_skus": active_skus,
        "urgent_perishable_count": len(urgent_batches),
        "total_value_at_risk": float(total_val_at_risk),
        "total_sellable_units": float(total_sellable_units),
        "total_quarantined_units": float(total_quarantined_units),
        "total_physical_units": float(total_physical_units),
        "total_inventory_valuation": float(total_inventory_valuation),
        "out_of_stock_count": out_of_stock_count,
        "low_stock_count": low_stock_count,
        "pending_recommendations_count": len(recs),
        "urgent_batches": [_serialize_batch(b) for b in urgent_batches[:5]],
        "top_recommendations": [_serialize_rec(r) for r in recs[:5]],
    }


@router.post("/reconcile/product")
def reconcile_single_product(
    payload: ReconcileRequest,
    db: Session = Depends(get_db),
):
    """Reconciles physical count against inventory ledger for a single product."""
    report = reconciliation.reconcile_product(
        db=db,
        org_id=payload.organization_id,
        store_id=payload.store_id,
        product_id=payload.product_id,
        physical_counts=payload.counts,
    )
    return report


@router.get("/perishable/urgent")
def get_urgent_batches(
    organization_id: uuid.UUID,
    store_id: Optional[uuid.UUID] = None,
    min_tier: perishable.RiskTier = perishable.RiskTier.URGENT,
    db: Session = Depends(get_db),
):
    """Identifies perishable batches requiring FEFO intervention or markdowns."""
    urgent = perishable.find_urgent_batches(
        db=db,
        org_id=organization_id,
        store_id=store_id,
        min_tier=min_tier,
    )
    return [
        {
            "batch_id": str(b.batch_id),
            "batch_code": b.batch_code,
            "org_id": str(b.org_id),
            "store_id": str(b.store_id),
            "product_id": str(b.product_id),
            "sku": b.sku,
            "expiry_date": b.expiry_date.isoformat() if b.expiry_date else None,
            "days_remaining": b.days_remaining,
            "current_qty": float(b.current_qty),
            "avg_daily_demand": float(b.avg_daily_demand),
            "expected_demand_before_expiry": float(b.expected_demand_before_expiry),
            "estimated_unsold_qty": float(b.estimated_unsold_qty),
            "value_at_risk": float(b.value_at_risk),
            "risk_tier": b.risk_tier.value,
            "fefo_rank": b.fefo_rank,
            "confidence_level": b.confidence_level,
            "assumptions": b.assumptions,
            "notes": b.notes,
        }
        for b in urgent
    ]


@router.get("/recommendations")
def get_action_recommendations(
    organization_id: uuid.UUID,
    store_id: uuid.UUID,
    min_priority: recommendations.Priority = recommendations.Priority.MEDIUM,
    db: Session = Depends(get_db),
):
    """
    Synthesizes current stock levels, shelf-life expiry, and physical audit discrepancies
    into prioritized, actionable operational interventions dynamically.
    """
    sp_list = db.execute(
        select(StoreProduct).where(
            StoreProduct.organization_id == organization_id,
            StoreProduct.store_id == store_id,
            StoreProduct.is_active == True,
        )
    ).scalars().all()

    recs = _build_store_recommendations(db, organization_id, store_id, sp_list)

    filtered = recommendations.filter_recommendations(recs, min_priority=min_priority)
    try:
        outcome_tracking.persist_recommendations(db, filtered)
    except Exception:
        # Never break retrieval if background persistence has a transient issue
        db.rollback()

    # Serialize dataclass objects so FastAPI can JSON-encode them
    return [
        {
            "recommendation_id": r.recommendation_id,
            "org_id": str(r.org_id),
            "store_id": str(r.store_id),
            "product_id": str(r.product_id),
            "sku": r.sku,
            "store_code": r.store_code,
            "action_type": r.action_type.value,
            "priority": r.priority.value,
            "reason": r.reason,
            "detail": r.detail,
            "suggested_action_summary": r.suggested_action_summary,
            "predicted_opportunity_value": float(r.predicted_opportunity_value),
            "estimated_benefit_value": float(r.estimated_benefit_value),
            "requires_approval": r.requires_approval,
            "approval_role": r.approval_role,
            "status": r.status,
            "generated_at": r.generated_at.isoformat(),
            "perishable_tier": r.perishable_tier.value if r.perishable_tier else None,
            "stock_vs_reorder": r.stock_vs_reorder,
        }
        for r in filtered
    ]


@router.post("/recommendations/{id}/approve")
def approve_recommendation_endpoint(
    id: uuid.UUID,
    payload: ApproveRecommendationRequest,
    db: Session = Depends(get_db),
):
    try:
        return outcome_tracking.approve_recommendation(
            db=db,
            rec_id=id,
            org_id=payload.organization_id,
            approver_name=payload.approver_name,
            notes=payload.notes,
        )
    except outcome_tracking.RecommendationNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except outcome_tracking.InvalidLifecycleTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/recommendations/{id}/reject")
def reject_recommendation_endpoint(
    id: uuid.UUID,
    payload: RejectRecommendationRequest,
    db: Session = Depends(get_db),
):
    try:
        return outcome_tracking.reject_recommendation(
            db=db,
            rec_id=id,
            org_id=payload.organization_id,
            rejecter_name=payload.rejecter_name,
            reason=payload.reason,
        )
    except outcome_tracking.RecommendationNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except outcome_tracking.InvalidLifecycleTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/recommendations/{id}/assign")
def assign_recommendation_endpoint(
    id: uuid.UUID,
    payload: AssignRecommendationRequest,
    db: Session = Depends(get_db),
):
    try:
        return outcome_tracking.assign_recommendation(
            db=db,
            rec_id=id,
            org_id=payload.organization_id,
            assignee_name=payload.assignee_name,
        )
    except outcome_tracking.RecommendationNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except outcome_tracking.InvalidLifecycleTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/recommendations/{id}/execute")
def execute_recommendation_endpoint(
    id: uuid.UUID,
    payload: ExecuteRecommendationRequest,
    db: Session = Depends(get_db),
):
    try:
        return outcome_tracking.execute_recommendation(
            db=db,
            rec_id=id,
            org_id=payload.organization_id,
            execution_notes=payload.execution_notes,
        )
    except outcome_tracking.RecommendationNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except outcome_tracking.InvalidLifecycleTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/recommendations/{id}/verify")
def verify_recommendation_endpoint(
    id: uuid.UUID,
    payload: VerifyRecommendationRequest,
    db: Session = Depends(get_db),
):
    try:
        return outcome_tracking.verify_recommendation_outcome(
            db=db,
            rec_id=id,
            org_id=payload.organization_id,
            verifier_name=payload.verifier_name,
            realized_benefit=payload.realized_benefit,
            outcome_notes=payload.outcome_notes,
        )
    except outcome_tracking.RecommendationNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except outcome_tracking.InvalidLifecycleTransitionError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/recommendations/outcomes/summary")
def get_recommendation_outcomes_summary(
    organization_id: uuid.UUID,
    store_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
):
    return outcome_tracking.get_outcome_summary(
        db=db,
        org_id=organization_id,
        store_id=store_id,
    )


@router.get("/forecast")
def get_sku_demand_forecast(
    organization_id: uuid.UUID,
    store_id: uuid.UUID,
    product_id: uuid.UUID,
    horizon_days: int = Query(14, ge=1, le=60),
    db: Session = Depends(get_db),
):
    """
    ML demand forecast and stockout risk projection using trained LightGBM model.
    """
    return inference.forecast_sku_demand(
        db=db,
        org_id=organization_id,
        store_id=store_id,
        product_id=product_id,
        horizon_days=horizon_days,
    )


@router.get("/store-products")
def get_store_products(
    organization_id: uuid.UUID,
    store_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    """List catalog store products with SKUs and names."""
    sp_list = db.execute(
        select(StoreProduct).where(
            StoreProduct.organization_id == organization_id,
            StoreProduct.store_id == store_id,
            StoreProduct.is_active == True,
        )
    ).scalars().all()

    items = []
    for sp in sp_list:
        p = db.execute(
            select(Product).where(Product.organization_id == organization_id, Product.id == sp.product_id)
        ).scalar_one_or_none()
        if p:
            items.append({
                "product_id": p.id,
                "sku": p.sku,
                "name": p.name,
                "category": p.category,
                "is_perishable": p.is_perishable,
            })
    return items
