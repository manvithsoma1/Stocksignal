"""
Pydantic schemas for Authentication, RBAC, SaaS Subscriptions, and Audit Logs (Phases 13 & 14).
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserLoginRequest(BaseModel):
    email: str = Field(..., min_length=2, max_length=200, description="Assigned email or username")
    password: str = Field(..., min_length=4)
    organization_id: Optional[uuid.UUID] = None


class UserCreateRequest(BaseModel):
    organization_id: uuid.UUID
    store_id: Optional[uuid.UUID] = None
    assigned_store_ids: Optional[List[uuid.UUID]] = None
    email: str = Field(..., min_length=3, max_length=200)
    username: Optional[str] = Field(None, min_length=2, max_length=100)
    password: str = Field(..., min_length=6)
    full_name: str = Field(..., min_length=1, max_length=150)
    role: str = Field(
        default="CASHIER",
        description="CASHIER, STORE_MANAGER, RETAILER_ADMIN, SUPER_ADMIN, INVENTORY_EXECUTIVE, PROCUREMENT_EXECUTIVE, SUPERVISOR",
    )
    custom_permissions: Optional[List[str]] = None


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = Field(None, min_length=6)
    role: Optional[str] = None
    status: Optional[str] = None
    store_id: Optional[uuid.UUID] = None
    assigned_store_ids: Optional[List[uuid.UUID]] = None
    custom_permissions: Optional[List[str]] = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    store_id: Optional[uuid.UUID] = None
    assigned_store_ids: List[uuid.UUID] = []
    email: str
    username: Optional[str] = None
    full_name: str
    role: str
    custom_permissions: Optional[List[str]] = None
    permissions: List[str] = []
    status: str
    last_login_at: Optional[datetime] = None
    failed_login_attempts: int = 0
    locked_until: Optional[datetime] = None
    created_at: datetime


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: Optional[datetime] = None
    user: UserResponse
    permissions: List[str] = []
    assigned_store_ids: List[uuid.UUID] = []


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=4)
    new_password: str = Field(..., min_length=6)


class PasswordResetRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    organization_id: Optional[uuid.UUID] = None


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=6)


class AdminPasswordResetRequest(BaseModel):
    new_password: str = Field(..., min_length=6)


class LoginHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: Optional[uuid.UUID] = None
    user_id: Optional[uuid.UUID] = None
    email_attempted: str
    success: bool
    failure_reason: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: datetime


class SaaSSubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    plan_name: str
    status: str
    max_stores: int
    max_users: int
    monthly_cost_inr: float = 7999.0
    started_at: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    cost_updated_at: Optional[datetime] = None
    cost_update_note: Optional[str] = None
    billing_qr_data_url: Optional[str] = None
    created_at: datetime


class SubscriptionPaymentRequest(BaseModel):
    months: int = Field(1, ge=1, le=36)
    payment_method: str = Field("UPI")
    amount_paid: float = Field(..., gt=0)
    reference_number: Optional[str] = None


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


class StoreCreateRequest(BaseModel):
    organization_id: uuid.UUID
    store_code: str = Field(..., min_length=2, max_length=50)
    name: str = Field(..., min_length=2, max_length=200)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)


class StoreUpdateRequest(BaseModel):
    name: Optional[str] = None
    store_code: Optional[str] = None
    status: Optional[str] = None
    timezone: Optional[str] = None
    payment_qr_data_url: Optional[str] = None


class StoreResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    store_code: str
    name: str
    timezone: str
    status: str
    payment_qr_data_url: Optional[str] = None
    created_at: datetime


class StoreListResponse(BaseModel):
    items: List[StoreResponse]
    total: int


class CurrentUserResponse(BaseModel):
    user: UserResponse
    store: Optional[StoreResponse] = None
    assigned_stores: List[StoreResponse] = []
    subscription: Optional[SaaSSubscriptionResponse] = None
    permissions: List[str] = []
    organization_name: Optional[str] = None

