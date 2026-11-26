"""
FastAPI router for Authentication, RBAC & SaaS Multi-Tenancy (Phases 13 & 14).
"""
from __future__ import annotations

import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.auth import (
    AuditLogResponse,
    LoginResponse,
    SaaSSubscriptionResponse,
    SaaSSubscriptionUpdateRequest,
    UserCreateRequest,
    UserLoginRequest,
    UserResponse,
    UserUpdateRequest,
)
from app.services import auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication & Administration"])


class UserListResponse(BaseModel):
    items: List[UserResponse]
    total: int


class AuditLogListResponse(BaseModel):
    items: List[AuditLogResponse]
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
    """Authenticate user with email and password and return session token."""
    ip = request.client.host if request and request.client else None
    try:
        return auth_service.authenticate_user(
            db=db,
            email=payload.email,
            password=payload.password,
            org_id=payload.organization_id,
            ip_address=ip,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    db: Session = Depends(get_db),
):
    """Create a new staff user with designated role (CASHIER, STORE_MANAGER, RETAILER_ADMIN, SUPER_ADMIN)."""
    try:
        return auth_service.create_user(db=db, req=payload)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/users", response_model=UserListResponse)
def list_users(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    store_id: Optional[uuid.UUID] = Query(None, description="Optional store filter"),
    role: Optional[str] = Query(None, description="Optional role filter"),
    db: Session = Depends(get_db),
):
    """List staff users belonging to an organization."""
    try:
        store_id_val = _unwrap(store_id)
        role_val = _unwrap(role)
        users = auth_service.list_users(
            db=db,
            org_id=organization_id,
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
    db: Session = Depends(get_db),
):
    """Update user role, status or store assignment."""
    try:
        return auth_service.update_user(
            db=db,
            org_id=organization_id,
            user_id=user_id,
            req=payload,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/subscription", response_model=SaaSSubscriptionResponse)
def get_subscription(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    db: Session = Depends(get_db),
):
    """Retrieve tenant SaaS subscription plan and quota limits."""
    try:
        sub = auth_service.get_or_create_subscription(db=db, org_id=organization_id)
        return SaaSSubscriptionResponse.model_validate(sub)
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.patch("/subscription", response_model=SaaSSubscriptionResponse)
def update_subscription(
    payload: SaaSSubscriptionUpdateRequest,
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    db: Session = Depends(get_db),
):
    """Update tenant plan name and store/user quotas."""
    try:
        return auth_service.update_subscription(
            db=db,
            org_id=organization_id,
            req=payload,
        )
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/audit-logs", response_model=AuditLogListResponse)
def list_audit_logs(
    organization_id: uuid.UUID = Query(..., description="Organization scope"),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    """Retrieve security and business operation audit logs."""
    try:
        limit_val = int(_unwrap(limit, 100))
        logs = auth_service.list_audit_logs(
            db=db,
            org_id=organization_id,
            limit=limit_val,
        )
        return AuditLogListResponse(items=logs, total=len(logs))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
