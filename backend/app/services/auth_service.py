"""
Authentication, RBAC & SaaS Tenancy Service (Phases 13 & 14).

Provides:
- PBKDF2 cryptographic password hashing and verification (zero external deps).
- Token generation and session validation.
- User management and role-based permissions (CASHIER, STORE_MANAGER, RETAILER_ADMIN, SUPER_ADMIN).
- SaaS subscription plan limits (max stores, max users).
- Platform-level audit logging.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.core import Organization, PlatformAuditLog, SaaSSubscription, Store, User
from app.schemas.auth import (
    AuditLogResponse,
    LoginResponse,
    SaaSSubscriptionResponse,
    SaaSSubscriptionUpdateRequest,
    UserCreateRequest,
    UserResponse,
    UserUpdateRequest,
)

AUTH_SECRET = "stocksignal-secure-auth-secret-key-2026"


def hash_password(password: str) -> str:
    """Generate PBKDF2-HMAC-SHA256 salted password hash."""
    salt = uuid.uuid4().hex[:16]
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000)
    return f"{salt}:{dk.hex()}"


def verify_password(password: str, hashed: str) -> bool:
    """Verify raw password against stored salted hash."""
    try:
        salt, expected_hex = hashed.split(":", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def create_access_token(user_id: uuid.UUID, org_id: uuid.UUID, role: str) -> str:
    """Create signed HMAC-SHA256 bearer token."""
    payload = {
        "uid": str(user_id),
        "oid": str(org_id),
        "rol": role,
        "exp": int((datetime.now(timezone.utc) + timedelta(days=7)).timestamp()),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")
    sig = hmac.new(AUTH_SECRET.encode("utf-8"), b64_payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"


def log_audit_event(
    db: Session,
    org_id: uuid.UUID,
    action: str,
    resource: str,
    actor_id: Optional[uuid.UUID] = None,
    actor_name: str = "System",
    details: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> PlatformAuditLog:
    """Record an audit trail event for security and compliance."""
    log = PlatformAuditLog(
        organization_id=org_id,
        actor_id=actor_id,
        actor_name=actor_name,
        action=action,
        resource=resource,
        details=details,
        ip_address=ip_address,
    )
    db.add(log)
    db.flush()
    return log


def get_or_create_subscription(db: Session, org_id: uuid.UUID) -> SaaSSubscription:
    """Retrieve existing SaaS subscription or provision default GROWTH plan."""
    sub = db.execute(
        select(SaaSSubscription).where(SaaSSubscription.organization_id == org_id)
    ).scalar_one_or_none()
    if not sub:
        sub = SaaSSubscription(
            organization_id=org_id,
            plan_name="GROWTH",
            status="ACTIVE",
            max_stores=5,
            max_users=25,
            valid_until=datetime.now(timezone.utc) + timedelta(days=365),
        )
        db.add(sub)
        db.flush()
    return sub


def create_user(
    db: Session,
    req: UserCreateRequest,
    actor_name: str = "System",
) -> UserResponse:
    """Create a new user within tenant, enforcing subscription user limit."""
    org_id = req.organization_id
    email_clean = req.email.strip().lower()

    # 1. Enforce subscription limits
    sub = get_or_create_subscription(db, org_id)
    user_count = db.execute(
        select(func.count(User.id)).where(User.organization_id == org_id, User.status == "ACTIVE")
    ).scalar() or 0
    if user_count >= sub.max_users:
        raise ValueError(f"Subscription limit reached: Current active users ({user_count}) >= Plan maximum ({sub.max_users})")

    # 2. Check duplicate email in org
    existing = db.execute(
        select(User).where(User.organization_id == org_id, User.email == email_clean)
    ).scalar_one_or_none()
    if existing:
        raise ValueError(f"User with email '{email_clean}' already exists in this organization")

    # 3. Create user
    hashed = hash_password(req.password)
    user = User(
        organization_id=org_id,
        store_id=req.store_id,
        email=email_clean,
        hashed_password=hashed,
        full_name=req.full_name.strip(),
        role=req.role.upper(),
        status="ACTIVE",
    )
    db.add(user)
    db.flush()

    log_audit_event(
        db=db,
        org_id=org_id,
        action="USER_CREATED",
        resource=f"User:{user.id}",
        actor_name=actor_name,
        details=f"Created user {user.full_name} ({user.email}) with role {user.role}",
    )
    db.commit()
    db.refresh(user)

    return UserResponse.model_validate(user)


def authenticate_user(
    db: Session,
    email: str,
    password: str,
    org_id: Optional[uuid.UUID] = None,
    ip_address: Optional[str] = None,
) -> LoginResponse:
    """Authenticate credentials and return session token."""
    email_clean = email.strip().lower()
    stmt = select(User).where(User.email == email_clean)
    if org_id:
        stmt = stmt.where(User.organization_id == org_id)

    user = db.execute(stmt).scalar_one_or_none()
    if not user:
        raise ValueError("Invalid email or password")

    if not verify_password(password, user.hashed_password):
        log_audit_event(
            db=db,
            org_id=user.organization_id,
            action="AUTH_FAILED",
            resource=f"User:{user.id}",
            actor_name=user.full_name,
            details=f"Password mismatch for {email_clean}",
            ip_address=ip_address,
        )
        db.commit()
        raise ValueError("Invalid email or password")

    if user.status != "ACTIVE":
        raise ValueError(f"User account is {user.status}")

    token = create_access_token(user.id, user.organization_id, user.role)
    log_audit_event(
        db=db,
        org_id=user.organization_id,
        action="AUTH_LOGIN",
        resource=f"User:{user.id}",
        actor_id=user.id,
        actor_name=user.full_name,
        details=f"Successful login for role {user.role}",
        ip_address=ip_address,
    )
    db.commit()

    return LoginResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


def list_users(
    db: Session,
    org_id: uuid.UUID,
    store_id: Optional[uuid.UUID] = None,
    role: Optional[str] = None,
) -> List[UserResponse]:
    """List users for an organization."""
    stmt = select(User).where(User.organization_id == org_id).order_by(User.created_at.desc())
    if store_id:
        stmt = stmt.where(User.store_id == store_id)
    if role:
        stmt = stmt.where(User.role == role.upper())

    users = db.execute(stmt).scalars().all()
    return [UserResponse.model_validate(u) for u in users]


def update_user(
    db: Session,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    req: UserUpdateRequest,
    actor_name: str = "System",
) -> UserResponse:
    """Update user attributes (role, status, store assignment)."""
    user = db.execute(
        select(User).where(User.organization_id == org_id, User.id == user_id)
    ).scalar_one_or_none()
    if not user:
        raise ValueError(f"User {user_id} not found in this organization")

    if req.full_name is not None:
        user.full_name = req.full_name.strip()
    if req.role is not None:
        user.role = req.role.upper()
    if req.status is not None:
        user.status = req.status.upper()
    if req.store_id is not None:
        user.store_id = req.store_id

    log_audit_event(
        db=db,
        org_id=org_id,
        action="USER_UPDATED",
        resource=f"User:{user.id}",
        actor_name=actor_name,
        details=f"Updated user {user.email}: role={user.role}, status={user.status}",
    )
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)


def update_subscription(
    db: Session,
    org_id: uuid.UUID,
    req: SaaSSubscriptionUpdateRequest,
    actor_name: str = "System",
) -> SaaSSubscriptionResponse:
    """Update subscription plan and resource quotas."""
    sub = get_or_create_subscription(db, org_id)
    if req.plan_name:
        sub.plan_name = req.plan_name.upper()
    if req.status:
        sub.status = req.status.upper()
    if req.max_stores is not None:
        sub.max_stores = req.max_stores
    if req.max_users is not None:
        sub.max_users = req.max_users

    log_audit_event(
        db=db,
        org_id=org_id,
        action="SUBSCRIPTION_UPDATED",
        resource=f"SaaSSubscription:{sub.id}",
        actor_name=actor_name,
        details=f"Plan {sub.plan_name}: max_stores={sub.max_stores}, max_users={sub.max_users}",
    )
    db.commit()
    db.refresh(sub)
    return SaaSSubscriptionResponse.model_validate(sub)


def list_audit_logs(
    db: Session,
    org_id: uuid.UUID,
    limit: int = 100,
) -> List[AuditLogResponse]:
    """Retrieve recent platform audit logs."""
    stmt = (
        select(PlatformAuditLog)
        .where(PlatformAuditLog.organization_id == org_id)
        .order_by(PlatformAuditLog.created_at.desc())
        .limit(limit)
    )
    logs = db.execute(stmt).scalars().all()
    return [AuditLogResponse.model_validate(l) for l in logs]
