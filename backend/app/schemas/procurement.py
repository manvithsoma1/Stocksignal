"""
Pydantic v2 schemas for Supplier & Purchase Order Procurement (Phase Three).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


# =========================================================================== #
# Supplier Schemas                                                            #
# =========================================================================== #

class SupplierBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=255, description="Supplier company or trade name")
    supplier_code: str = Field(..., min_length=1, max_length=60, description="Unique supplier code per organization")
    contact_person: Optional[str] = Field(None, max_length=120)
    email: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=50)
    address: Optional[str] = None
    gstin: Optional[str] = Field(None, max_length=20, description="Goods and Services Tax Identification Number (India)")
    payment_terms_days: int = Field(30, ge=0, le=365, description="Credit payment terms in days")
    is_active: bool = True

    @field_validator("name", "supplier_code")
    @classmethod
    def trim_strings(cls, v: str) -> str:
        trimmed = v.strip()
        if not trimmed:
            raise ValueError("Field cannot be empty or whitespace only.")
        return trimmed


class SupplierCreate(SupplierBase):
    organization_id: uuid.UUID


class SupplierUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    contact_person: Optional[str] = Field(None, max_length=120)
    email: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=50)
    address: Optional[str] = None
    gstin: Optional[str] = Field(None, max_length=20)
    payment_terms_days: Optional[int] = Field(None, ge=0, le=365)
    is_active: Optional[bool] = None


class SupplierResponse(SupplierBase):
    id: uuid.UUID
    organization_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# =========================================================================== #
# Purchase Order Line Schemas                                                 #
# =========================================================================== #

class POLineCreate(BaseModel):
    product_id: uuid.UUID
    ordered_quantity: Decimal = Field(..., gt=0, description="Quantity to purchase (must be > 0)")
    unit_cost: Decimal = Field(..., ge=0, description="Purchase cost per unit excluding tax")
    tax_rate_pct: Decimal = Field(Decimal("0.00"), ge=0, le=100, description="Applicable GST tax rate percentage")
    notes: Optional[str] = Field(None, max_length=255)


class POLineResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    purchase_order_id: uuid.UUID
    product_id: uuid.UUID
    product_sku: Optional[str] = None
    product_name: Optional[str] = None
    ordered_quantity: Decimal
    received_quantity: Decimal
    unit_cost: Decimal
    tax_rate_pct: Decimal
    line_total: Decimal
    notes: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# =========================================================================== #
# Purchase Order Schemas                                                      #
# =========================================================================== #

class PurchaseOrderCreate(BaseModel):
    organization_id: uuid.UUID
    store_id: uuid.UUID
    supplier_id: uuid.UUID
    po_number: Optional[str] = Field(None, max_length=80, description="Optional custom PO number; generated if omitted")
    order_date: Optional[date] = None
    expected_delivery_date: Optional[date] = None
    notes: Optional[str] = None
    lines: List[POLineCreate] = Field(..., min_length=1, description="Purchase order must contain at least one line item")


class PurchaseOrderUpdate(BaseModel):
    expected_delivery_date: Optional[date] = None
    notes: Optional[str] = None


class PurchaseOrderStatusUpdate(BaseModel):
    status: str = Field(..., description="Target status: ISSUED, CANCELLED")

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        valid_statuses = {"DRAFT", "ISSUED", "PARTIALLY_RECEIVED", "COMPLETED", "CANCELLED"}
        v_upper = v.strip().upper()
        if v_upper not in valid_statuses:
            raise ValueError(f"Invalid PO status '{v}'. Allowed: {sorted(valid_statuses)}")
        return v_upper


class PurchaseOrderResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    store_id: uuid.UUID
    supplier_id: uuid.UUID
    po_number: str
    status: str
    order_date: date
    expected_delivery_date: Optional[date] = None
    subtotal_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    supplier_name: Optional[str] = None
    store_name: Optional[str] = None
    lines_count: Optional[int] = 0

    model_config = ConfigDict(from_attributes=True)


class PurchaseOrderDetailResponse(PurchaseOrderResponse):
    lines: List[POLineResponse] = []

