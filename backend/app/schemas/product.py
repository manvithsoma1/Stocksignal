"""
Pydantic schemas for Product Catalogue & Barcode Management (Phase One).
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class BarcodeBase(BaseModel):
    barcode: str = Field(..., min_length=3, max_length=100, description="Product barcode (EAN, UPC, Code128, etc.)")
    barcode_type: str = Field("EAN13", max_length=20, description="Barcode standard symbology")
    is_primary: bool = Field(True, description="Primary barcode indicator")
    is_active: bool = Field(True, description="Barcode active status")

    @field_validator("barcode")
    @classmethod
    def validate_and_trim_barcode(cls, v: str) -> str:
        trimmed = v.strip()
        if not trimmed:
            raise ValueError("Barcode cannot be empty or whitespace only.")
        # Allow standard barcode characters: alphanumeric and hyphens
        if not re.match(r"^[A-Za-z0-9\-_]+$", trimmed):
            raise ValueError("Barcode contains invalid characters. Only alphanumeric, dashes and underscores permitted.")
        return trimmed


class BarcodeCreate(BarcodeBase):
    pass


class BarcodeStatusUpdate(BaseModel):
    is_active: Optional[bool] = None
    is_primary: Optional[bool] = None


class BarcodeResponse(BarcodeBase):
    id: uuid.UUID
    organization_id: uuid.UUID
    product_id: uuid.UUID
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ProductBase(BaseModel):
    sku: str = Field(..., min_length=1, max_length=80, description="Stock Keeping Unit")
    name: str = Field(..., min_length=1, max_length=250, description="Product Name")
    category: Optional[str] = Field(None, max_length=120)
    brand: Optional[str] = Field(None, max_length=120)
    unit_of_measure: str = Field("unit", max_length=30)
    base_purchase_price: Decimal = Field(Decimal("0.000"), ge=0, description="Standard procurement cost (non-negative)")
    base_selling_price: Decimal = Field(Decimal("0.000"), ge=0, description="Standard catalog retail price (non-negative)")
    tax_rate_pct: Decimal = Field(Decimal("0.00"), ge=0, le=100, description="Tax percentage (0 to 100%)")
    is_perishable: bool = Field(False)
    status: str = Field("ACTIVE", max_length=20)

    @field_validator("sku", "name")
    @classmethod
    def trim_strings(cls, v: str) -> str:
        trimmed = v.strip()
        if not trimmed:
            raise ValueError("Field cannot be empty or whitespace only.")
        return trimmed


class ProductCreate(ProductBase):
    organization_id: uuid.UUID
    initial_barcode: Optional[str] = Field(None, description="Optional primary barcode to attach upon creation")
    barcode_type: Optional[str] = Field("EAN13", description="Type of initial barcode")
    store_id: Optional[uuid.UUID] = Field(None, description="Optional specific store to map this product to")
    map_to_all_stores: bool = Field(False, description="Map this product to all active stores in the organization")


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=250)
    category: Optional[str] = Field(None, max_length=120)
    brand: Optional[str] = Field(None, max_length=120)
    unit_of_measure: Optional[str] = Field(None, max_length=30)
    base_purchase_price: Optional[Decimal] = Field(None, ge=0)
    base_selling_price: Optional[Decimal] = Field(None, ge=0)
    tax_rate_pct: Optional[Decimal] = Field(None, ge=0, le=100)
    is_perishable: Optional[bool] = None
    status: Optional[str] = Field(None, max_length=20)

    @field_validator("name")
    @classmethod
    def trim_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            trimmed = v.strip()
            if not trimmed:
                raise ValueError("Name cannot be empty.")
            return trimmed
        return v


class ProductResponse(ProductBase):
    id: uuid.UUID
    organization_id: uuid.UUID
    created_at: datetime
    barcodes: List[BarcodeResponse] = []
    model_config = ConfigDict(from_attributes=True)


class ResolvedProductPriceResponse(BaseModel):
    """
    Authoritative resolved price for POS scanning and inventory valuation.
    Follows: store_selling_price if configured, otherwise base_selling_price.
    """
    product_id: uuid.UUID
    organization_id: uuid.UUID
    store_id: uuid.UUID
    sku: str
    product_name: str
    category: Optional[str] = None
    brand: Optional[str] = None
    unit_of_measure: str
    is_perishable: bool
    is_available_for_sale: bool
    scanned_barcode: Optional[str] = None

    # Resolved pricing
    resolved_selling_price: Decimal
    is_store_override: bool
    store_selling_price: Optional[Decimal] = None
    base_selling_price: Decimal
    base_purchase_price: Decimal
    tax_rate_pct: Decimal
    available_stock: Optional[Decimal] = None
