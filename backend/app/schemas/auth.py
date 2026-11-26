"""
Pydantic schemas for Authentication, RBAC, SaaS Subscriptions, and Audit Logs (Phases 13 & 14).
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserLoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=4)
    organization_id: Optional[uuid.UUID] = None


class UserCreateRequest(BaseModel):
    organization_id: uuid.UUID
    store_id: Optional[uuid.UUID] = None
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=4)
    full_name: str = Field(..., min_length=1, max_length=150)
    role: str = Field(default="CASHIER", description="CASHIER, STORE_MANAGER, RETAILER_ADMIN, SUPER_ADMIN")


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    role: Optional[str] = None
    status: Optional[str] = None
    store_id: Optional[uuid.UUID] = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    store_id: Optional[uuid.UUID] = None
    email: str
    full_name: str
    role: str
    status: str
    created_at: datetime


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class SaaSSubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    plan_name: str
    status: str
    max_stores: int
    max_users: int
    valid_until: Optional[datetime] = None
    created_at: datetime


class SaaSSubscriptionUpdateRequest(BaseModel):
    plan_name: Optional[str] = None
    status: Optional[str] = None
    max_stores: Optional[int] = Field(None, ge=1)
    max_users: Optional[int] = Field(None, ge=1)


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    actor_id: Optional[uuid.UUID] = None
    actor_name: str
    action: str
    resource: str
    details: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: datetime
