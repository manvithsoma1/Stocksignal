"""
API router for inventory reconciliation, perishable risks, and recommendations.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from typing import Annotated, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import enforce_org_scope, enforce_store_scope, get_current_user, require_permission, resolve_actor
from app.db.session import get_db
from app.models.core import Batch, BucketType, Invoice, Product, Store, StoreProduct, User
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
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List stores within the authenticated user's authorized scope."""
    actor = resolve_actor(current_user)
    scoped_org = enforce_org_scope(actor, organization_id)
    query = select(Store)
    if scoped_org:
        query = query.where(Store.organization_id == scoped_org)
    stores = db.execute(query).scalars().all()
    if actor and actor.role.upper() not in {"SUPER_ADMIN", "RETAILER_ADMIN"}:
        from app.services import auth_service
        assigned_ids = set(auth_service.get_user_assigned_store_ids(db, actor))
        stores = [s for s in stores if s.id in assigned_ids]
    return [
        {
            "id": s.id,
            "organization_id": s.organization_id,
            "store_code": s.store_code,
            "name": s.name,
            "timezone": s.timezone,
            "status": s.status,
            "payment_qr_data_url": s.payment_qr_data_url,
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
    current_user: User = Depends(require_permission("stores:view", "recommendations:view", "pos:access")),
    db: Session = Depends(get_db),
):
    """
    Returns real-time dynamic dashboard summary metrics for a store:
      - Total active SKUs
      - Current total on-hand stock (sellable & quarantined)
      - Urgent perishable batch count & estimated value at risk
      - Total pending action recommendations
    """
    actor = resolve_actor(current_user)
    organization_id = enforce_org_scope(actor, organization_id)
    store_id = enforce_store_scope(db, actor, store_id)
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


@router.get("/organization-overview")
def get_organization_overview(
    organization_id: uuid.UUID,
    current_user: User = Depends(require_permission("org:view", "platform:view")),
    db: Session = Depends(get_db),
):
    """
    Returns organization-level macro KPIs and overview for the Admin Dashboard:
    - total_stores, total_products, total_users
    - today_sales_amount, total_invoices_count, total_sales_amount
    - total_inventory_valuation across all stores
    - low_stock_count, out_of_stock_count
    - urgent_batches_count, urgent_batches_value
    - recent_transactions (latest completed invoices)
    - store_performance_list (breakdown by store)
    """
    actor = resolve_actor(current_user)
    organization_id = enforce_org_scope(actor, organization_id)
    # 1. Stores count
    stores = db.execute(
        select(Store).where(Store.organization_id == organization_id)
    ).scalars().all()
    total_stores = len(stores)
    active_stores = len([s for s in stores if s.status == "ACTIVE"])

    # 2. Products count
    products = db.execute(
        select(Product).where(Product.organization_id == organization_id)
    ).scalars().all()
    total_products = len(products)
    prod_map = {p.id: p for p in products}

    # 3. Users count
    total_users = db.execute(
        select(func.count(User.id)).where(User.organization_id == organization_id)
    ).scalar() or 0

    # 4. Sales & Invoices Analytics
    inv_stats = db.execute(
        select(
            func.count(Invoice.id),
            func.coalesce(func.sum(Invoice.total_amount), Decimal("0.000")),
        ).where(
            Invoice.organization_id == organization_id,
            Invoice.status == "COMPLETED",
        )
    ).first()
    total_invoices_count = inv_stats[0] if inv_stats else 0
    total_sales_amount = float(inv_stats[1]) if inv_stats else 0.0

    # Today's sales
    start_of_today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today_stats = db.execute(
        select(
            func.count(Invoice.id),
            func.coalesce(func.sum(Invoice.total_amount), Decimal("0.000")),
        ).where(
            Invoice.organization_id == organization_id,
            Invoice.status == "COMPLETED",
            Invoice.sale_datetime >= start_of_today,
        )
    ).first()
    today_invoices_count = today_stats[0] if today_stats else 0
    today_sales_amount = float(today_stats[1]) if today_stats else 0.0

    # 5. Inventory across all stores
    total_valuation = Decimal("0.000")
    total_sellable = Decimal("0.000")
    total_quarantined = Decimal("0.000")
    low_stock_total = 0
    out_of_stock_total = 0
    store_performance = []

    for s in stores:
        balances = ledger.get_store_stock_balances(db, organization_id, s.id)
        s_sellable = sum(b.sellable for b in balances.values())
        s_quarantined = sum(b.quarantined for b in balances.values())
        s_valuation = sum(
            (b.sellable * prod_map[pid].base_purchase_price)
            for pid, b in balances.items()
            if pid in prod_map and b.sellable > Decimal("0.000")
        )
        total_valuation += s_valuation
        total_sellable += s_sellable
        total_quarantined += s_quarantined

        # Store sales
        s_sales = db.execute(
            select(func.coalesce(func.sum(Invoice.total_amount), Decimal("0.000"))).where(
                Invoice.organization_id == organization_id,
                Invoice.store_id == s.id,
                Invoice.status == "COMPLETED",
            )
        ).scalar() or Decimal("0.000")

        # Low stock and out of stock
        s_products = db.execute(
            select(StoreProduct).where(
                StoreProduct.organization_id == organization_id,
                StoreProduct.store_id == s.id,
            )
        ).scalars().all()

        s_out = sum(1 for sp in s_products if balances.get(sp.product_id) is None or balances[sp.product_id].sellable <= Decimal("0.000"))
        s_low = sum(
            1 for sp in s_products
            if balances.get(sp.product_id)
            and balances[sp.product_id].sellable > Decimal("0.000")
            and sp.reorder_level is not None
            and balances[sp.product_id].sellable <= sp.reorder_level
        )
        low_stock_total += s_low
        out_of_stock_total += s_out

        store_performance.append({
            "store_id": str(s.id),
            "store_code": s.store_code,
            "name": s.name,
            "status": s.status,
            "active_skus": len(s_products),
            "sellable_units": float(s_sellable),
            "quarantined_units": float(s_quarantined),
            "inventory_valuation": float(s_valuation),
            "total_sales": float(s_sales),
            "low_stock_count": s_low,
            "out_of_stock_count": s_out,
        })

    # 6. Urgent perishable risk across all stores
    urgent_all = []
    for s in stores:
        u = perishable.find_urgent_batches(db, organization_id, s.id, min_tier=perishable.RiskTier.WATCH)
        urgent_all.extend(u)
    total_urgent_value = sum(b.value_at_risk for b in urgent_all)

    # 7. Recent Transactions (latest 8 invoices)
    recent_invoices = db.execute(
        select(Invoice)
        .where(Invoice.organization_id == organization_id)
        .order_by(Invoice.sale_datetime.desc())
        .limit(8)
    ).scalars().all()

    store_names = {s.id: s.name for s in stores}
    recent_txs = [
        {
            "invoice_id": str(inv.id),
            "invoice_number": inv.invoice_number,
            "store_name": store_names.get(inv.store_id, "Store"),
            "customer_name": inv.customer_name or "Walk-in Customer",
            "cashier_name": inv.cashier_name or "Cashier",
            "payment_method": inv.payment_method,
            "total_amount": float(inv.total_amount),
            "status": inv.status,
            "sale_datetime": inv.sale_datetime.isoformat() if inv.sale_datetime else None,
        }
        for inv in recent_invoices
    ]

    return {
        "organization_id": str(organization_id),
        "total_stores": total_stores,
        "active_stores": active_stores,
        "total_products": total_products,
        "total_users": total_users,
        "today_sales_amount": today_sales_amount,
        "today_invoices_count": today_invoices_count,
        "total_sales_amount": total_sales_amount,
        "total_invoices_count": total_invoices_count,
        "total_inventory_valuation": float(total_valuation),
        "total_sellable_units": float(total_sellable),
        "total_quarantined_units": float(total_quarantined),
        "total_physical_units": float(total_sellable + total_quarantined),
        "low_stock_count": low_stock_total,
        "out_of_stock_count": out_of_stock_total,
        "urgent_perishable_count": len(urgent_all),
        "urgent_perishable_value": float(total_urgent_value),
        "store_performance": store_performance,
        "recent_transactions": recent_txs,
    }



@router.post("/reconcile/product")
def reconcile_single_product(
    payload: ReconcileRequest,
    current_user: User = Depends(require_permission("stock_counts:manage", "ledger:view")),
    db: Session = Depends(get_db),
):
    """Reconciles physical count against inventory ledger for a single product."""
    actor = resolve_actor(current_user)
    org_id = enforce_org_scope(actor, payload.organization_id)
    store_id = enforce_store_scope(db, actor, payload.store_id)
    report = reconciliation.reconcile_product(
        db=db,
        org_id=org_id,
        store_id=store_id,
        product_id=payload.product_id,
        physical_counts=payload.counts,
    )
    return report


@router.get("/perishable/urgent")
def get_urgent_batches(
    organization_id: uuid.UUID,
    store_id: Optional[uuid.UUID] = None,
    min_tier: perishable.RiskTier = perishable.RiskTier.URGENT,
    current_user: User = Depends(require_permission("perishables:view", "recommendations:view")),
    db: Session = Depends(get_db),
):
    """Identifies perishable batches requiring FEFO intervention or markdowns."""
    actor = resolve_actor(current_user)
    organization_id = enforce_org_scope(actor, organization_id)
    if store_id:
        store_id = enforce_store_scope(db, actor, store_id)
    elif actor and actor.role.upper() not in {"SUPER_ADMIN", "RETAILER_ADMIN"}:
        store_id = actor.store_id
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
    current_user: User = Depends(require_permission("recommendations:view", "recommendations:view_own")),
    db: Session = Depends(get_db),
):
    """
    Synthesizes current stock levels, shelf-life expiry, and physical audit discrepancies
    into prioritized, actionable operational interventions dynamically.
    """
    actor = resolve_actor(current_user)
    organization_id = enforce_org_scope(actor, organization_id)
    store_id = enforce_store_scope(db, actor, store_id)
    sp_list = db.execute(
        select(StoreProduct).where(
            StoreProduct.organization_id == organization_id,
            StoreProduct.store_id == store_id,
            StoreProduct.is_active == True,
        )
    ).scalars().all()

    recs = _build_store_recommendations(db, organization_id, store_id, sp_list)

    filtered = recommendations.filter_recommendations(recs, min_priority=min_priority)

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
            "assigned_to": getattr(r, "assigned_to", None),
            "resolution_notes": getattr(r, "resolution_notes", None),
            "completed_at": getattr(r, "completed_at", None),
            "verified_at": getattr(r, "verified_at", None),
            "verified_by": getattr(r, "verified_by", None),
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
    current_user: User = Depends(require_permission("recommendations:approve")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    org_id = enforce_org_scope(actor, payload.organization_id)
    try:
        return outcome_tracking.approve_recommendation(
            db=db,
            rec_id=id,
            org_id=org_id,
            approver_name=actor.full_name if actor else payload.approver_name,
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
    current_user: User = Depends(require_permission("recommendations:approve")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    org_id = enforce_org_scope(actor, payload.organization_id)
    try:
        return outcome_tracking.reject_recommendation(
            db=db,
            rec_id=id,
            org_id=org_id,
            rejecter_name=actor.full_name if actor else payload.rejecter_name,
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
    current_user: User = Depends(require_permission("recommendations:assign", "recommendations:approve")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    org_id = enforce_org_scope(actor, payload.organization_id)
    try:
        return outcome_tracking.assign_recommendation(
            db=db,
            rec_id=id,
            org_id=org_id,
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
    current_user: User = Depends(require_permission("recommendations:execute")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    org_id = enforce_org_scope(actor, payload.organization_id)
    try:
        return outcome_tracking.execute_recommendation(
            db=db,
            rec_id=id,
            org_id=org_id,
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
    current_user: User = Depends(require_permission("recommendations:verify", "recommendations:approve")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    org_id = enforce_org_scope(actor, payload.organization_id)
    try:
        return outcome_tracking.verify_recommendation_outcome(
            db=db,
            rec_id=id,
            org_id=org_id,
            verifier_name=actor.full_name if actor else payload.verifier_name,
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
    current_user: User = Depends(require_permission("recommendations:view", "recommendations:view_own")),
    db: Session = Depends(get_db),
):
    actor = resolve_actor(current_user)
    organization_id = enforce_org_scope(actor, organization_id)
    if store_id:
        store_id = enforce_store_scope(db, actor, store_id)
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
    current_user: User = Depends(require_permission("forecasting:view")),
    db: Session = Depends(get_db),
):
    """
    ML demand forecast and stockout risk projection using trained LightGBM model.
    """
    actor = resolve_actor(current_user)
    organization_id = enforce_org_scope(actor, organization_id)
    store_id = enforce_store_scope(db, actor, store_id)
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
    current_user: User = Depends(require_permission("products:view", "pos:access")),
    db: Session = Depends(get_db),
):
    """List catalog store products with SKUs and names."""
    actor = resolve_actor(current_user)
    organization_id = enforce_org_scope(actor, organization_id)
    store_id = enforce_store_scope(db, actor, store_id)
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
