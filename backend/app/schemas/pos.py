"""
Pydantic schemas for POS Billing, Checkout, and Sales Invoices (Phase Five).
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CartItemInput(BaseModel):
    product_id: uuid.UUID
    quantity: Decimal = Field(..., gt=0, description="Sale quantity (> 0)")
    barcode_scanned: Optional[str] = Field(default=None, max_length=100)
    batch_id: Optional[uuid.UUID] = Field(default=None, description="Optional manual batch assignment; if omitted, FEFO applies")


class POSCheckoutRequest(BaseModel):
    organization_id: uuid.UUID
    store_id: uuid.UUID
    items: List[CartItemInput] = Field(..., min_length=1, description="Cart must contain at least 1 item")
    payment_method: str = Field(default="CASH", max_length=50, description="CASH, UPI, CARD, SPLIT")
    amount_paid: Decimal = Field(default=Decimal("0.000"), ge=0, description="Customer tender amount")
    customer_name: Optional[str] = Field(default=None, max_length=120)
    customer_phone: Optional[str] = Field(default=None, max_length=50)
    cashier_name: Optional[str] = Field(default="Cashier 01", max_length=100)
    discount_amount: Decimal = Field(default=Decimal("0.000"), ge=0)
    notes: Optional[str] = None

    @field_validator("payment_method")
    @classmethod
    def validate_payment_method(cls, v: str) -> str:
        v_upper = v.strip().upper()
        allowed = {"CASH", "UPI", "CARD", "SPLIT"}
        if v_upper not in allowed:
            raise ValueError(f"Invalid payment method '{v}'. Allowed: {', '.join(allowed)}")
        return v_upper


class CartValidationItem(BaseModel):
    product_id: uuid.UUID
    sku: str
    product_name: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate_pct: Decimal
    line_subtotal: Decimal
    tax_amount: Decimal
    line_total: Decimal
    available_sellable_stock: Decimal
    is_stock_sufficient: bool
    batch_allocated: Optional[str] = None


class CartValidationResponse(BaseModel):
    items: List[CartValidationItem]
    subtotal_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    is_checkout_allowed: bool
    warnings: List[str] = []


class InvoiceLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    product_sku: Optional[str] = None
    product_name: Optional[str] = None
    quantity: Decimal
    unit_price: Decimal
    tax_rate_pct: Decimal
    discount_amount: Decimal
    line_subtotal: Decimal
    tax_amount: Decimal
    line_total: Decimal
    batch_id: Optional[uuid.UUID] = None
    barcode_scanned: Optional[str] = None


class InvoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    store_id: uuid.UUID
    store_name: Optional[str] = None
    invoice_number: str
    status: str
    sale_datetime: datetime
    payment_method: str
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    cashier_name: Optional[str] = None
    subtotal_amount: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    amount_paid: Decimal
    change_returned: Decimal
    notes: Optional[str] = None
    created_at: datetime
    lines: List[InvoiceLineResponse] = []


class InvoiceListResponse(BaseModel):
    items: List[InvoiceResponse]
    total: int
    limit: int
    offset: int
