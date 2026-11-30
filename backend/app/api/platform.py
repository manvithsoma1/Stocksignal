"""
FastAPI router for StockSignal Software Owner (Root Admin / SUPER_ADMIN) Platform Governance.

Strictly restricted to SUPER_ADMIN. Provides cross-organization visibility and control
over client supermarket chains, SaaS subscriptions, quotas, global users, and audit logs.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.db.session import get_db
from app.models.core import (
    Organization,
    PlatformAuditLog,
    SaaSSubscription,
    Store,
    User,
)
from app.services import auth_service

router = APIRouter(
    prefix="/api/v1/platform",
    tags=["Platform Owner (Root Admin)"],
    dependencies=[Depends(require_role("SUPER_ADMIN"))],
)

PLAN_MRR_INR = {
    "STARTER": 2999,
    "GROWTH": 7999,
    "ENTERPRISE": 19999,
}


class ClientOrgCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    code: str = Field(..., min_length=2, max_length=50)
    plan_name: str = Field(default="GROWTH")
    max_stores: int = Field(default=5, ge=1)
    max_users: int = Field(default=25, ge=1)
    monthly_cost_inr: Optional[float] = Field(None, ge=0)
    admin_email: str = Field(..., min_length=3, max_length=200)
    admin_full_name: str = Field(..., min_length=1, max_length=150)
    admin_password: str = Field(..., min_length=6)


class ClientOrgUpdateRequest(BaseModel):
    name: Optional[str] = None
    status: Optional[str] = None  # ACTIVE, SUSPENDED


class PlatformSubscriptionUpdateRequest(BaseModel):
    plan_name: Optional[str] = None
    status: Optional[str] = None  # TRIAL, ACTIVE, PAST_DUE, SUSPENDED, CANCELLED, EXPIRED
    max_stores: Optional[int] = Field(None, ge=1)
    max_users: Optional[int] = Field(None, ge=1)
    monthly_cost_inr: Optional[float] = Field(None, ge=0)
    cost_update_note: Optional[str] = None
    started_at: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    extend_days: Optional[int] = Field(None, ge=1, le=3650)
    billing_qr_data_url: Optional[str] = None


@router.get("/overview")
def get_platform_overview(db: Session = Depends(get_db)):
    """Return platform-wide SaaS owner metrics across all client organizations."""
    orgs = db.execute(select(Organization).order_by(Organization.created_at.desc())).scalars().all()
    subs = db.execute(select(SaaSSubscription)).scalars().all()
    sub_map = {s.organization_id: s for s in subs}

    total_stores = db.execute(select(func.count(Store.id))).scalar() or 0
    total_users = db.execute(select(func.count(User.id))).scalar() or 0
    active_orgs = sum(1 for o in orgs if o.status == "ACTIVE")
    suspended_orgs = sum(1 for o in orgs if o.status != "ACTIVE")

    active_subs = sum(1 for s in subs if s.status == "ACTIVE")
    trial_subs = sum(1 for s in subs if s.status == "TRIAL")
    past_due_subs = sum(1 for s in subs if s.status in {"PAST_DUE", "SUSPENDED", "EXPIRED"})
    estimated_mrr_inr = sum(
        float(s.monthly_cost_inr) if s.monthly_cost_inr is not None else PLAN_MRR_INR.get((s.plan_name or "GROWTH").upper(), 7999)
        for s in subs
        if s.status == "ACTIVE"
    )

    return {
        "total_organizations": len(orgs),
        "active_organizations": active_orgs,
        "suspended_organizations": suspended_orgs,
        "total_stores": total_stores,
        "total_users": total_users,
        "active_subscriptions": active_subs,
        "trial_subscriptions": trial_subs,
        "at_risk_subscriptions": past_due_subs,
        "estimated_mrr_inr": estimated_mrr_inr,
        "recent_organizations": [
            {
                "id": str(o.id),
                "name": o.name,
                "code": o.code,
                "status": o.status,
                "plan_name": sub_map[o.id].plan_name if o.id in sub_map else "NONE",
                "subscription_status": sub_map[o.id].status if o.id in sub_map else "NONE",
                "created_at": o.created_at.isoformat() if o.created_at else None,
            }
            for o in orgs[:10]
        ],
    }


@router.get("/organizations")
def list_client_organizations(db: Session = Depends(get_db)):
    """List all client supermarket chain organizations with usage & subscription details."""
    orgs = db.execute(select(Organization).order_by(Organization.created_at.desc())).scalars().all()
    items = []
    for org in orgs:
        store_count = db.execute(select(func.count(Store.id)).where(Store.organization_id == org.id)).scalar() or 0
        user_count = db.execute(select(func.count(User.id)).where(User.organization_id == org.id)).scalar() or 0
        sub = auth_service.get_or_create_subscription(db, org.id)
        items.append({
            "id": str(org.id),
            "name": org.name,
            "code": org.code,
            "status": org.status,
            "store_count": store_count,
            "user_count": user_count,
            "plan_name": sub.plan_name,
            "subscription_status": sub.status,
            "max_stores": sub.max_stores,
            "max_users": sub.max_users,
            "monthly_cost_inr": float(sub.monthly_cost_inr) if sub.monthly_cost_inr is not None else PLAN_MRR_INR.get((sub.plan_name or "GROWTH").upper(), 7999),
            "started_at": (sub.started_at or sub.created_at).isoformat() if (sub.started_at or sub.created_at) else None,
            "valid_until": sub.valid_until.isoformat() if sub.valid_until else None,
            "cost_updated_at": sub.cost_updated_at.isoformat() if sub.cost_updated_at else None,
            "cost_update_note": sub.cost_update_note,
            "billing_qr_data_url": sub.billing_qr_data_url,
            "created_at": org.created_at.isoformat() if org.created_at else None,
        })
    db.commit()
    return {"items": items, "total": len(items)}


@router.post("/organizations", status_code=status.HTTP_201_CREATED)
def create_client_organization(
    payload: ClientOrgCreateRequest,
    current_user: User = Depends(require_role("SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    """Onboard a new supermarket chain client with subscription and primary Retailer Admin."""
    code_clean = payload.code.strip().upper()
    dup = db.execute(select(Organization).where(Organization.code == code_clean)).scalar_one_or_none()
    if dup:
        raise HTTPException(status_code=400, detail=f"Organization code '{code_clean}' already exists")

    org = Organization(
        id=uuid.uuid4(),
        name=payload.name.strip(),
        code=code_clean,
        status="ACTIVE",
    )
    db.add(org)
    db.flush()

    now = datetime.now(timezone.utc)
    plan_upper = payload.plan_name.strip().upper()
    cost_inr = payload.monthly_cost_inr if payload.monthly_cost_inr is not None else float(PLAN_MRR_INR.get(plan_upper, 7999))
    sub = SaaSSubscription(
        id=uuid.uuid4(),
        organization_id=org.id,
        plan_name=plan_upper,
        status="ACTIVE",
        max_stores=payload.max_stores,
        max_users=payload.max_users,
        monthly_cost_inr=cost_inr,
        started_at=now,
        valid_until=now + timedelta(days=365),
    )
    db.add(sub)
    db.flush()

    admin_user = User(
        id=uuid.uuid4(),
        organization_id=org.id,
        email=payload.admin_email.strip().lower(),
        hashed_password=auth_service.hash_password(payload.admin_password),
        full_name=payload.admin_full_name.strip(),
        role="RETAILER_ADMIN",
        status="ACTIVE",
    )
    db.add(admin_user)
    db.flush()

    auth_service.log_audit_event(
        db=db,
        org_id=org.id,
        action="PLATFORM_ORG_ONBOARDED",
        resource=f"Organization:{org.id}",
        actor_id=current_user.id,
        actor_name=current_user.full_name,
        details=f"Root Admin onboarded client '{org.name}' ({org.code}) on {sub.plan_name} with admin {admin_user.email}",
    )
    db.commit()
    return {
        "id": str(org.id),
        "name": org.name,
        "code": org.code,
        "status": org.status,
        "plan_name": sub.plan_name,
        "admin_email": admin_user.email,
    }


@router.patch("/organizations/{org_id}")
def update_client_organization(
    org_id: uuid.UUID,
    payload: ClientOrgUpdateRequest,
    current_user: User = Depends(require_role("SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    """Suspend, activate, or rename a client organization."""
    org = db.execute(select(Organization).where(Organization.id == org_id)).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=404, detail="Client organization not found")

    prev = f"name={org.name}, status={org.status}"
    if payload.name is not None and payload.name.strip():
        org.name = payload.name.strip()
    if payload.status is not None:
        org.status = payload.status.strip().upper()

    auth_service.log_audit_event(
        db=db,
        org_id=org.id,
        action="PLATFORM_ORG_UPDATED",
        resource=f"Organization:{org.id}",
        actor_id=current_user.id,
        actor_name=current_user.full_name,
        details=f"Updated client org: [{prev}] -> [name={org.name}, status={org.status}]",
    )
    db.commit()
    return {"id": str(org.id), "name": org.name, "code": org.code, "status": org.status}


@router.get("/subscriptions")
def list_all_subscriptions(db: Session = Depends(get_db)):
    """View all client organizations' SaaS subscriptions, quotas, and usage."""
    return list_client_organizations(db=db)


@router.patch("/subscriptions/{org_id}")
def update_client_subscription(
    org_id: uuid.UUID,
    payload: PlatformSubscriptionUpdateRequest,
    current_user: User = Depends(require_role("SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    """Root Admin updates any client's subscription plan, status, quotas, or validity."""
    org = db.execute(select(Organization).where(Organization.id == org_id)).scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=404, detail="Client organization not found")

    sub = auth_service.get_or_create_subscription(db, org_id)
    prev = f"plan={sub.plan_name}, status={sub.status}, cost=₹{float(sub.monthly_cost_inr or 0):,.2f}, stores={sub.max_stores}, users={sub.max_users}"
    if payload.plan_name is not None:
        sub.plan_name = payload.plan_name.strip().upper()
    if payload.status is not None:
        sub.status = payload.status.strip().upper()
    if payload.max_stores is not None:
        sub.max_stores = payload.max_stores
    if payload.max_users is not None:
        sub.max_users = payload.max_users
    if payload.started_at is not None:
        sub.started_at = payload.started_at
    if payload.valid_until is not None:
        sub.valid_until = payload.valid_until
    if payload.extend_days is not None:
        base_dt = sub.valid_until if (sub.valid_until and sub.valid_until > datetime.now(timezone.utc)) else datetime.now(timezone.utc)
        sub.valid_until = base_dt + timedelta(days=payload.extend_days)
    if payload.billing_qr_data_url is not None:
        sub.billing_qr_data_url = payload.billing_qr_data_url or None
    if payload.monthly_cost_inr is not None:
        old_cost = float(sub.monthly_cost_inr or 0)
        new_cost = float(payload.monthly_cost_inr)
        sub.monthly_cost_inr = new_cost
        if abs(old_cost - new_cost) > 0.001 or payload.cost_update_note:
            sub.cost_updated_at = datetime.now(timezone.utc)
            note = (payload.cost_update_note or "").strip()
            sub.cost_update_note = (
                f"Root Admin updated subscription cost from ₹{old_cost:,.0f}/mo to ₹{new_cost:,.0f}/mo"
                + (f" — {note}" if note else "")
            )
    elif payload.cost_update_note:
        sub.cost_updated_at = datetime.now(timezone.utc)
        sub.cost_update_note = payload.cost_update_note.strip()

    auth_service.log_audit_event(
        db=db,
        org_id=org.id,
        action="PLATFORM_SUBSCRIPTION_UPDATED",
        resource=f"SaaSSubscription:{sub.id}",
        actor_id=current_user.id,
        actor_name=current_user.full_name,
        details=f"Root Admin updated subscription: [{prev}] -> [plan={sub.plan_name}, status={sub.status}, cost=₹{float(sub.monthly_cost_inr or 0):,.2f}, stores={sub.max_stores}, users={sub.max_users}]",
    )
    db.commit()
    db.refresh(sub)
    return {
        "organization_id": str(org.id),
        "organization_name": org.name,
        "plan_name": sub.plan_name,
        "status": sub.status,
        "max_stores": sub.max_stores,
        "max_users": sub.max_users,
        "monthly_cost_inr": float(sub.monthly_cost_inr or 0),
        "started_at": (sub.started_at or sub.created_at).isoformat() if (sub.started_at or sub.created_at) else None,
        "valid_until": sub.valid_until.isoformat() if sub.valid_until else None,
        "cost_updated_at": sub.cost_updated_at.isoformat() if sub.cost_updated_at else None,
        "cost_update_note": sub.cost_update_note,
        "billing_qr_data_url": sub.billing_qr_data_url,
    }


@router.get("/audit-logs")
def list_platform_audit_logs(
    limit: int = Query(150, ge=1, le=500),
    db: Session = Depends(get_db),
):
    """Cross-organization platform security and subscription audit logs."""
    orgs = {o.id: o.name for o in db.execute(select(Organization)).scalars().all()}
    logs = db.execute(
        select(PlatformAuditLog).order_by(PlatformAuditLog.created_at.desc()).limit(limit)
    ).scalars().all()
    return {
        "items": [
            {
                "id": str(l.id),
                "organization_id": str(l.organization_id),
                "organization_name": orgs.get(l.organization_id, str(l.organization_id)),
                "actor_name": l.actor_name,
                "action": l.action,
                "resource": l.resource,
                "details": l.details,
                "ip_address": l.ip_address,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ],
        "total": len(logs),
    }
