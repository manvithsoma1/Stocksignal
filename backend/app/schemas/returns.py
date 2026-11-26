"""
Pydantic schemas for Returns and Refunds Workflow (Phase Six).
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ReturnLineInput(BaseModel):
    original_invoice_line_id: uuid.UUID
    quantity: Decimal = Field(..., gt=0, description="Quantity to return (> 0)")
    condition: str = Field(default="SELLABLE", description="SELLABLE or DAMAGED_UNSELLABLE")
    reason: Optional[str] = Field(default=None, max_length=200)

    @field_validator("condition")
    @classmethod
    def validate_condition(cls, v: str) -> str:
        v_upper = v.strip().upper()
        allowed = {"SELLABLE", "DAMAGED_UNSELLABLE"}
        if v_upper not in allowed:
            raise ValueError(f"Invalid return condition '{v}'. Allowed: {', '.join(allowed)}")
        return v_upper


class ProcessReturnRequest(BaseModel):
    organization_id: uuid.UUID
    store_id: uuid.UUID
    original_invoice_id: uuid.UUID
    items: List[ReturnLineInput] = Field(..., min_length=1, description="Return must contain at least 1 item")
    refund_method: str = Field(default="CASH", max_length=50, description="CASH, ORIGINAL_PAYMENT, STORE_CREDIT, UPI, CARD")
    reason: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = None
    processed_by: Optional[str] = Field(default="Cashier 01", max_length=100)

    @field_validator("refund_method")
    @classmethod
    def validate_refund_method(cls, v: str) -> str:
        v_upper = v.strip().upper()
        allowed = {"CASH", "ORIGINAL_PAYMENT", "STORE_CREDIT", "UPI", "CARD"}
        if v_upper not in allowed:
            raise ValueError(f"Invalid refund method '{v}'. Allowed: {', '.join(allowed)}")
        return v_upper


class ReturnOrderLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    return_order_id: uuid.UUID
    original_invoice_line_id: uuid.UUID
    product_id: uuid.UUID
    product_sku: Optional[str] = None
    product_name: Optional[str] = None
    batch_id: Optional[uuid.UUID] = None
    quantity: Decimal
    refund_unit_price: Decimal
    tax_rate_pct: Decimal
    tax_refund_amount: Decimal
    line_refund_total: Decimal
    condition: str
    reason: Optional[str] = None
    created_at: datetime


class ReturnOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    store_id: uuid.UUID
    original_invoice_id: uuid.UUID
    original_invoice_number: Optional[str] = None
    return_number: str
    status: str
    return_datetime: datetime
    refund_method: str
    total_refund_amount: Decimal
    reason: Optional[str] = None
    notes: Optional[str] = None
    processed_by: Optional[str] = None
    lines: List[ReturnOrderLineResponse]
    created_at: datetime


class InvoiceReturnLookupItem(BaseModel):
    invoice_line_id: uuid.UUID
    product_id: uuid.UUID
    product_sku: str
    product_name: str
    batch_id: Optional[uuid.UUID] = None
    original_quantity: Decimal
    already_returned_quantity: Decimal
    returnable_quantity: Decimal
    unit_price: Decimal
    tax_rate_pct: Decimal
    line_total: Decimal


class InvoiceReturnLookupResponse(BaseModel):
    invoice_id: uuid.UUID
    invoice_number: str
    store_id: uuid.UUID
    sale_datetime: datetime
    payment_method: str
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    total_amount: Decimal
    items: List[InvoiceReturnLookupItem]
