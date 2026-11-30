"""
FastAPI router for Authentication, RBAC, User Management, SaaS Subscriptions & Audit Logs.
"""
from __future__ import annotations

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import (
    enforce_org_scope,
    enforce_store_scope,
    get_current_user,
    get_current_user_optional,
    require_permission,
    require_role,
    resolve_actor,
    security_scheme,
)
from app.core.permissions import ALL_PERMISSIONS, ROLE_HIERARCHY, ROLE_PERMISSIONS, get_effective_permissions
from app.db.session import get_db
from app.models.core import Organization, User
from app.schemas.auth import (
    AdminPasswordResetRequest,
    AuditLogResponse,
    ChangePasswordRequest,
    CurrentUserResponse,
    LoginHistoryResponse,
    LoginResponse,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    SaaSSubscriptionResponse,
    SaaSSubscriptionUpdateRequest,
    SubscriptionPaymentRequest,
    StoreCreateRequest,
    StoreListResponse,
    StoreResponse,
    StoreUpdateRequest,
    UserCreateRequest,
    UserLoginRequest,
    UserResponse,
    UserUpdateRequest,
)
from app.services import auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication & Admin"])


class UserListResponse(BaseModel):
    items: List[UserResponse]
    total: int


class AuditLogListResponse(BaseModel):
    items: List[AuditLogResponse]
    total: int


class LoginHistoryListResponse(BaseModel):
    items: List[LoginHistoryResponse]
    total: int


def _unwrap(val, default_val=None):
    if hasattr(val, "default"):
        from pydantic_core import PydanticUndefined

        if val.default is None or val.default is ... or val.default is PydanticUndefined:
            return default_val
        return val.default
    return val if val is not None else default_val


@router.post("/login", response_model=LoginResponse)
def login(
    payload: UserLoginRequest,
    request: Request = None,
    db: Session = Depends(get_db),
):
    """Authenticate individual employee with email/username & password and return tracked session token."""
    ip = request.client.host if request and request.client else None
    ua = request.headers.get("user-agent") if request else None
    try:
        return auth_service.authenticate_user(
            db=db,
            email=payload.email,
            password=payload.password,
            org_id=payload.organization_id,
            ip_address=ip,
            user_agent=ua,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/me", response_model=CurrentUserResponse)
def get_current_user_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve full authenticated user profile, assigned stores, permissions, and subscription context."""
    store_obj = None
    if current_user.store_id:
        store_obj = auth_service.get_store(db, current_user.store_id, current_user.organization_id)

    all_org_stores = auth_service.list_stores(db, current_user.organization_id)
    if current_user.role.upper() in {"SUPER_ADMIN", "RETAILER_ADMIN"}:
        assigned_stores = all_org_stores
    else:
        assigned_ids = set(auth_service.get_user_assigned_store_ids(db, current_user))
        assigned_stores = [s for s in all_org_stores if s.id in assigned_ids]

    sub = auth_service.get_or_create_subscription(db, current_user.organization_id)
    org = db.query(Organization).filter(Organization.id == current_user.organization_id).first()
    user_resp = auth_service.build_user_response(db, current_user)
    return CurrentUserResponse(
        user=user_resp,
        store=StoreResponse.model_validate(store_obj) if store_obj else (assigned_stores[0] if assigned_stores else None),
        assigned_stores=assigned_stores,
        subscription=SaaSSubscriptionResponse.model_validate(sub) if sub else None,
        permissions=user_resp.permissions,
        organization_name=org.name if org else None,
    )


@router.post("/logout")
def logout(
    auth: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
):
    """Revoke active session token and record security audit log."""
    if auth and auth.credentials:
        try:
            payload = auth_service.decode_access_token(auth.credentials)
            jti = payload.get("jti")
            if jti:
                auth_service.revoke_session_by_id(db, uuid.UUID(jti), reason="User logged out")
        except Exception:
            pass
    if current_user:
        auth_service.log_audit_event(
            db=db,
            org_id=current_user.organization_id,
            action="AUTH_LOGOUT",
            resource=f"User:{current_user.id}",
            actor_id=current_user.id,
            actor_name=current_user.full_name,
            details=f"User {current_user.email} logged out",
        )
    db.commit()
    return {"status": "success", "message": "Logged out successfully"}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(require_role("STORE_MANAGER", "RETAILER_ADMIN", "SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    """Only Store Manager, Retailer Admin, or Root Admin can update passwords."""
    try:
        auth_service.change_password(
            db=db,
            user=current_user,
            current_password=payload.current_password,
            new_password=payload.new_password,
        )
        return {"status": "success", "message": "Password changed successfully. Please log in again with your new password."}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/password-reset/request")
def request_password_reset(
    payload: PasswordResetRequest,
    db: Session = Depends(get_db),
):
    """Initiate password reset workflow without leaking account existence."""
    auth_service.create_password_reset_token(
        db=db,
        email=payload.email,
        org_id=payload.organization_id,
    )
    return {
        "status": "success",
        "message": "If an account matching that email exists, a password reset instruction has been issued.",
    }


@router.post("/password-reset/confirm")
def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    db: Session = Depends(get_db),
):
    """Complete password reset using a valid single-use reset token."""
    try:
        auth_service.confirm_password_reset(db=db, raw_token=payload.token, new_password=payload.new_password)
        return {"status": "success", "message": "Password has been reset successfully."}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/permissions/matrix")
def get_permission_matrix(
    current_user: User = Depends(get_current_user),
):
    """Expose canonical role hierarchy and permission definitions for authorized admin UI."""
    return {
        "roles": ROLE_HIERARCHY,
        "all_permissions": ALL_PERMISSIONS,
        "role_permissions": {role: sorted(perms) for role, perms in ROLE_PERMISSIONS.items()},
        "current_user_permissions": get_effective_permissions(
            current_user.role, getattr(current_user, "custom_permissions", None)
        ),
    }


def _ensure_credential_manager_role(actor: Optional[User]) -> None:
    if actor is not None and actor.role.upper() not in {"SUPER_ADMIN", "RETAILER_ADMIN", "STORE_MANAGER"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Root Admin, Retailer Admin, or Store Manager can create or edit employee login credentials.",
        )


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    current_user: User = Depends(require_permission("users:manage", "users:manage_store")),
    db: Session = Depends(get_db),
):
    """Create a new staff user enforcing tenant isolation, subscription quota, and role hierarchy."""
    actor = resolve_actor(current_user)
    _ensure_credential_manager_role(actor)
    org_id = enforce_org_scope(actor, payload.organization_id)
    if actor and actor.role.upper() == "STORE_MANAGER":
        if not payload.store_id:
            payload.store_id = actor.store_id
        enforce_store_scope(db, actor, payload.store_id)
    req = payload.model_copy(update={"organization_id": org_id}) if org_id != payload.organization_id else payload
    try:
        return auth_service.create_user(
            db=db,
            req=req,
            actor_name=actor.full_name if actor else "System",
            actor_role=actor.role if actor else None,
            actor_id=actor.id if actor else None,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/users", response_model=UserListResponse)
def list_users(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    store_id: Optional[uuid.UUID] = Query(None, description="Optional store filter"),
    role: Optional[str] = Query(None, description="Optional role filter"),
    current_user: User = Depends(require_permission("users:view", "users:manage", "users:manage_store")),
    db: Session = Depends(get_db),
):
    """List staff users belonging to the authorized organization (and store for store managers)."""
    actor = resolve_actor(current_user)
    scoped_org_id = enforce_org_scope(actor, organization_id)
    store_id_val = _unwrap(store_id)
    if actor and actor.role.upper() == "STORE_MANAGER":
        if store_id_val:
            enforce_store_scope(db, actor, store_id_val)
        else:
            store_id_val = actor.store_id
    role_val = _unwrap(role)
    try:
        users = auth_service.list_users(
            db=db,
            org_id=scoped_org_id,
            store_id=store_id_val,
            role=role_val,
        )
        return UserListResponse(items=users, total=len(users))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: uuid.UUID,
    payload: UserUpdateRequest,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    current_user: User = Depends(require_permission("users:manage", "users:manage_store")),
    db: Session = Depends(get_db),
):
    """Update user role, status, permissions, or store assignment."""
    actor = resolve_actor(current_user)
    _ensure_credential_manager_role(actor)
    scoped_org_id = enforce_org_scope(actor, organization_id)
    if actor and actor.role.upper() == "STORE_MANAGER" and payload.store_id:
        enforce_store_scope(db, actor, payload.store_id)
    try:
        return auth_service.update_user(
            db=db,
            org_id=scoped_org_id,
            user_id=user_id,
            req=payload,
            actor_name=actor.full_name if actor else "System",
            actor_role=actor.role if actor else None,
            actor_id=actor.id if actor else None,
        )
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/users/{user_id}/reset-password")
def admin_reset_user_password(
    user_id: uuid.UUID,
    payload: AdminPasswordResetRequest,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    current_user: User = Depends(require_permission("users:manage", "users:manage_store")),
    db: Session = Depends(get_db),
):
    """Administrator-initiated password reset with active session revocation."""
    actor = resolve_actor(current_user)
    _ensure_credential_manager_role(actor)
    scoped_org_id = enforce_org_scope(actor, organization_id)
    try:
        auth_service.admin_reset_user_password(
            db=db,
            org_id=scoped_org_id,
            user_id=user_id,
            new_password=payload.new_password,
            actor_id=actor.id,
            actor_name=actor.full_name,
            actor_role=actor.role,
        )
        return {"status": "success", "message": "Employee password reset and active sessions revoked."}
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/subscription", response_model=SaaSSubscriptionResponse)
def get_subscription(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    current_user: User = Depends(require_permission("subscription:view", "stores:view", "org:view")),
    db: Session = Depends(get_db),
):
    """Retrieve tenant SaaS subscription plan and quota limits."""
    actor = resolve_actor(current_user)
    scoped_org_id = enforce_org_scope(actor, organization_id)
    try:
        sub = auth_service.get_or_create_subscription(db=db, org_id=scoped_org_id)
        return SaaSSubscriptionResponse.model_validate(sub)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.patch("/subscription", response_model=SaaSSubscriptionResponse)
def update_subscription(
    payload: SaaSSubscriptionUpdateRequest,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    current_user: User = Depends(require_permission("platform:plans:manage", "subscription:manage")),
    db: Session = Depends(get_db),
):
    """Update tenant plan name and store/user quotas (requires subscription:manage or SUPER_ADMIN)."""
    actor = resolve_actor(current_user)
    scoped_org_id = enforce_org_scope(actor, organization_id)
    try:
        return auth_service.update_subscription(
            db=db,
            org_id=scoped_org_id,
            req=payload,
            actor_name=actor.full_name if actor else "System",
        )
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/subscription/pay", response_model=SaaSSubscriptionResponse)
def pay_subscription(
    payload: SubscriptionPaymentRequest,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    current_user: User = Depends(require_role("RETAILER_ADMIN", "SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    """Process retailer subscription payment and extend subscription validity."""
    actor = resolve_actor(current_user)
    scoped_org_id = enforce_org_scope(actor, organization_id)
    try:
        return auth_service.pay_and_extend_subscription(
            db=db,
            org_id=scoped_org_id,
            months=payload.months,
            payment_method=payload.payment_method,
            amount_paid=payload.amount_paid,
            reference_number=payload.reference_number,
            actor_id=actor.id if actor else None,
            actor_name=actor.full_name if actor else "Retailer Admin",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/audit-logs", response_model=AuditLogListResponse)
def list_audit_logs(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    limit: int = Query(100, ge=1, le=500),
    current_user: User = Depends(require_permission("audit:view", "audit:view_store", "platform:audit:view")),
    db: Session = Depends(get_db),
):
    """Retrieve security and business operation audit logs."""
    actor = resolve_actor(current_user)
    scoped_org_id = enforce_org_scope(actor, organization_id)
    try:
        limit_val = int(_unwrap(limit, 100))
        logs = auth_service.list_audit_logs(
            db=db,
            org_id=scoped_org_id,
            limit=limit_val,
        )
        return AuditLogListResponse(items=logs, total=len(logs))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/login-history", response_model=LoginHistoryListResponse)
def list_login_history(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    user_id: Optional[uuid.UUID] = Query(None, description="Optional user filter"),
    limit: int = Query(100, ge=1, le=500),
    current_user: User = Depends(require_permission("audit:view", "audit:view_store", "platform:audit:view")),
    db: Session = Depends(get_db),
):
    """Retrieve login attempt history for organization or employee."""
    actor = resolve_actor(current_user)
    scoped_org_id = enforce_org_scope(actor, organization_id)
    logs = auth_service.list_login_history(
        db=db,
        org_id=scoped_org_id,
        user_id=_unwrap(user_id),
        limit=int(_unwrap(limit, 100)),
    )
    return LoginHistoryListResponse(items=logs, total=len(logs))


@router.get("/stores", response_model=StoreListResponse)
def list_stores(
    organization_id: Optional[uuid.UUID] = Query(None, description="Optional organization filter"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List stores belonging to the authenticated user's authorized scope."""
    actor = resolve_actor(current_user)
    scoped_org_id = enforce_org_scope(actor, _unwrap(organization_id))
    try:
        stores = auth_service.list_stores(db=db, org_id=scoped_org_id)
        if actor and actor.role.upper() not in {"SUPER_ADMIN", "RETAILER_ADMIN"}:
            assigned_ids = set(auth_service.get_user_assigned_store_ids(db, actor))
            stores = [s for s in stores if s.id in assigned_ids]
        return StoreListResponse(items=stores, total=len(stores))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/stores", response_model=StoreResponse, status_code=status.HTTP_201_CREATED)
def create_store(
    payload: StoreCreateRequest,
    current_user: User = Depends(require_permission("stores:manage")),
    db: Session = Depends(get_db),
):
    """Create a new store location within organization enforcing quota."""
    actor = resolve_actor(current_user)
    scoped_org_id = enforce_org_scope(actor, payload.organization_id)
    req = payload.model_copy(update={"organization_id": scoped_org_id}) if scoped_org_id != payload.organization_id else payload
    try:
        return auth_service.create_store(db=db, req=req, actor_name=actor.full_name if actor else "Admin")
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.patch("/stores/{store_id}", response_model=StoreResponse)
def update_store(
    store_id: uuid.UUID,
    payload: StoreUpdateRequest,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    current_user: User = Depends(require_permission("stores:manage")),
    db: Session = Depends(get_db),
):
    """Update store name, code, timezone or status."""
    actor = resolve_actor(current_user)
    scoped_org_id = enforce_org_scope(actor, organization_id)
    try:
        return auth_service.update_store(
            db=db,
            org_id=scoped_org_id,
            store_id=store_id,
            req=payload,
            actor_name=actor.full_name if actor else "Admin",
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
