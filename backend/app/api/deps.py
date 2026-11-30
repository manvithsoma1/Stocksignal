"""
Shared Authentication, RBAC Permission, and Multi-Tenant Isolation Dependencies.
"""
from __future__ import annotations

import uuid
from typing import Any, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import has_permission
from app.db.session import get_db
from app.models.core import Organization, User
from app.services import auth_service

security_scheme = HTTPBearer(auto_error=False)


def _validate_token_to_user(token: str, db: Session) -> User:
    """Decode Bearer token, verify session is active & unrevoked, and return active User."""
    payload = auth_service.decode_access_token(token)
    user_id = uuid.UUID(payload["uid"])

    jti_str = payload.get("jti")
    if jti_str:
        if not auth_service.is_session_valid(db, uuid.UUID(jti_str)):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has expired or been revoked. Please log in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account not found")
    if user.status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"User account is {user.status}",
        )

    org = db.execute(select(Organization).where(Organization.id == user.organization_id)).scalar_one_or_none()
    if org and org.status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Organization is {org.status}",
        )
    return user


def get_current_user_optional(
    auth: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Resolve authenticated user from Bearer token if provided."""
    if not auth or not auth.credentials:
        return None
    try:
        return _validate_token_to_user(auth.credentials, db)
    except Exception:
        return None


def get_current_user(
    auth: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Enforce valid Bearer token, active session, and active user identity."""
    if not auth or not auth.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication bearer token required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return _validate_token_to_user(auth.credentials, db)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token")


def require_role(*allowed_roles: str):
    """Enforce role membership on endpoint."""
    allowed_upper = {r.upper() for r in allowed_roles}

    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role.upper() not in allowed_upper:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: Role '{current_user.role}' lacks permission for this action.",
            )
        return current_user

    return role_checker


def require_permission(*required_permissions: str):
    """Enforce that the authenticated user holds at least one of the required permissions."""

    def perm_checker(current_user: User = Depends(get_current_user)) -> User:
        custom_perms = getattr(current_user, "custom_permissions", None)
        if any(has_permission(current_user.role, p, custom_perms) for p in required_permissions):
            return current_user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied: Missing required permission ({', '.join(required_permissions)}).",
        )

    return perm_checker


def resolve_actor(current_user: Any) -> Optional[User]:
    """Return User when injected by FastAPI Depends; None on direct Python unit-test calls."""
    return current_user if isinstance(current_user, User) else None


def enforce_org_scope(actor: Optional[User], requested_org_id: Optional[uuid.UUID]) -> Optional[uuid.UUID]:
    """
    Validate and return authoritative organization_id from authenticated actor.
    SUPER_ADMIN may target any requested_org_id; all other roles are locked to actor.organization_id.
    """
    if actor is None:
        return requested_org_id
    if actor.role.upper() == "SUPER_ADMIN":
        return requested_org_id or actor.organization_id
    if requested_org_id is not None and requested_org_id != actor.organization_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-organization access denied.",
        )
    return actor.organization_id


def enforce_store_scope(db: Session, actor: Optional[User], requested_store_id: Optional[uuid.UUID]) -> Optional[uuid.UUID]:
    """
    Ensure store-scoped roles (STORE_MANAGER, CASHIER, SUPERVISOR, etc.) can only access
    stores explicitly assigned to them.
    """
    if actor is None or requested_store_id is None:
        return requested_store_id
    if actor.role.upper() in {"SUPER_ADMIN", "RETAILER_ADMIN"}:
        return requested_store_id
    assigned = auth_service.get_user_assigned_store_ids(db, actor)
    if requested_store_id not in assigned:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You are not assigned to this store.",
        )
    return requested_store_id
