"""
Pydantic schemas for Stock Count and Physical Reconciliation (Phase Eight).
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class StockCountItemInput(BaseModel):
    product_id: uuid.UUID
    batch_id: Optional[uuid.UUID] = None
    counted_sellable: Decimal = Field(default=Decimal("0.000"), ge=0, description="Physically counted sellable units")
    counted_quarantined: Decimal = Field(default=Decimal("0.000"), ge=0, description="Physically counted damaged/quarantined units")
    notes: Optional[str] = None


class RecordCountItemsRequest(BaseModel):
    items: List[StockCountItemInput] = Field(..., min_length=1, description="List of counted items")


class StockCountSessionCreate(BaseModel):
    organization_id: uuid.UUID
    store_id: uuid.UUID
    counted_by: Optional[str] = Field(default="Inventory Auditor", max_length=100)
    notes: Optional[str] = None


class StockCountCommitRequest(BaseModel):
    approved_by: str = Field(default="Store Manager", min_length=1, max_length=100)
    notes: Optional[str] = None


class StockCountItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    session_id: uuid.UUID
    product_id: uuid.UUID
    product_sku: Optional[str] = None
    product_name: Optional[str] = None
    product_barcode: Optional[str] = None
    batch_id: Optional[uuid.UUID] = None
    system_sellable: Decimal
    system_quarantined: Decimal
    counted_sellable: Decimal
    counted_quarantined: Decimal
    variance_sellable: Decimal
    variance_quarantined: Decimal
    discrepancy_class: str
    notes: Optional[str] = None
    created_at: datetime


class StockCountSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    store_id: uuid.UUID
    session_code: str
    status: str
    counted_by: Optional[str] = None
    approved_by: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    total_items_count: int = 0
    discrepancy_count: int = 0
    items: List[StockCountItemResponse] = []
