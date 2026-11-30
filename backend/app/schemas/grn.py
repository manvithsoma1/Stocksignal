"""
Pydantic schemas for Goods Receipt Notes (GRN) and Goods Receiving workflow.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GRNLineCreate(BaseModel):
    product_id: uuid.UUID
    po_line_id: Optional[uuid.UUID] = None
    received_quantity: Decimal = Field(..., gt=0, description="Accepted units received into inventory (> 0)")
    rejected_quantity: Decimal = Field(default=Decimal("0.000"), ge=0, description="Damaged or rejected units on arrival (>= 0)")
    unit_cost: Decimal = Field(default=Decimal("0.000"), ge=0, description="Unit cost in standard currency (>= 0)")
    tax_rate_pct: Decimal = Field(default=Decimal("0.00"), ge=0, le=100, description="Tax / GST rate percentage (0 - 100)")
    batch_code: Optional[str] = Field(default=None, max_length=100, description="Manufacturer / lot batch code")
    expiry_date: Optional[date] = Field(default=None, description="Expiration date for perishable batches")
    notes: Optional[str] = Field(default=None, max_length=255)

    @field_validator("batch_code")
    @classmethod
    def clean_batch_code(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            return v if v else None
        return None


class GRNCreate(BaseModel):
    organization_id: uuid.UUID
    store_id: uuid.UUID
    supplier_id: uuid.UUID
    purchase_order_id: Optional[uuid.UUID] = None
    grn_number: Optional[str] = Field(default=None, max_length=80, description="Auto-generated if omitted")
    received_date: Optional[date] = None
    supplier_invoice_number: Optional[str] = Field(default=None, max_length=100)
    notes: Optional[str] = None
    lines: List[GRNLineCreate] = Field(..., min_length=1, description="At least one line item is required")
    auto_receive: bool = Field(default=False, description="If True, immediately posts receipt to double-entry ledger")


class GRNLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    grn_id: uuid.UUID
    po_line_id: Optional[uuid.UUID] = None
    product_id: uuid.UUID
    batch_id: Optional[uuid.UUID] = None
    received_quantity: Decimal
    rejected_quantity: Decimal
    unit_cost: Decimal
    tax_rate_pct: Decimal
    line_total: Decimal
    batch_code: Optional[str] = None
    expiry_date: Optional[date] = None
    notes: Optional[str] = None
    created_at: datetime
    product_sku: Optional[str] = None
    product_name: Optional[str] = None


class GRNResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    store_id: uuid.UUID
    supplier_id: uuid.UUID
    purchase_order_id: Optional[uuid.UUID] = None
    grn_number: str
    status: str
    received_date: date
    supplier_invoice_number: Optional[str] = None
    total_received_units: Decimal
    total_rejected_units: Decimal
    total_received_amount: Decimal
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    lines: List[GRNLineResponse] = []
    supplier_name: Optional[str] = None
    store_name: Optional[str] = None
    po_number: Optional[str] = None


class GRNUpdateRequest(BaseModel):
    supplier_invoice_number: Optional[str] = Field(default=None, max_length=100)
    received_date: Optional[date] = None
    notes: Optional[str] = None


class GRNReceiveResult(BaseModel):
    grn: GRNResponse
    movements_created: int
    batches_created: int
    po_status_updated: Optional[str] = None
    message: str
