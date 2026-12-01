"""
Product Catalogue & Barcode Management Service Layer (Phase One).

Enforces strict tenant isolation, price resolution hierarchy, and barcode lifecycle rules:
  1. Store-specific price resolution: store_selling_price if configured, otherwise base_selling_price.
  2. If product is not mapped to the requested store, returns ProductNotMappedToStoreError.
  3. Single active primary barcode constraint per product.
  4. Barcode lookup returns only active barcodes for active products within the caller's organization.
"""
from __future__ import annotations

import uuid
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.models.core import Product, ProductBarcode, Store, StoreProduct
from app.schemas.product import (
    BarcodeCreate,
    BarcodeResponse,
    BarcodeStatusUpdate,
    ProductCreate,
    ProductUpdate,
    ResolvedProductPriceResponse,
)


class ProductServiceError(Exception):
    """Base exception for product catalog operations."""
    pass


class ProductNotFoundError(ProductServiceError):
    pass


class DuplicateSKUError(ProductServiceError):
    pass


class DuplicateBarcodeError(ProductServiceError):
    pass


class BarcodeNotFoundError(ProductServiceError):
    pass


class ProductNotMappedToStoreError(ProductServiceError):
    pass


def create_product(db: Session, payload: ProductCreate) -> Product:
    """
    Create a new catalog product with optional initial primary barcode.
    Enforces tenant-scoped SKU uniqueness and non-negative pricing.
    """
    # 1. Check SKU uniqueness within organization
    existing_sku = db.execute(
        select(Product).where(
            Product.organization_id == payload.organization_id,
            Product.sku == payload.sku.strip(),
        )
    ).scalar_one_or_none()
    if existing_sku:
        raise DuplicateSKUError(f"SKU '{payload.sku}' already exists in this organization.")

    # 2. Check initial barcode if provided
    initial_barcode = payload.initial_barcode.strip() if payload.initial_barcode else None
    if initial_barcode:
        existing_bc = db.execute(
            select(ProductBarcode).where(
                ProductBarcode.organization_id == payload.organization_id,
                ProductBarcode.barcode == initial_barcode,
            )
        ).scalar_one_or_none()
        if existing_bc:
            raise DuplicateBarcodeError(f"Barcode '{initial_barcode}' is already registered in this organization.")

    # 3. Instantiate and persist Product
    product = Product(
        id=uuid.uuid4(),
        organization_id=payload.organization_id,
        sku=payload.sku.strip(),
        name=payload.name.strip(),
        category=payload.category.strip() if payload.category else None,
        brand=payload.brand.strip() if payload.brand else None,
        unit_of_measure=payload.unit_of_measure.strip(),
        base_purchase_price=payload.base_purchase_price,
        base_selling_price=payload.base_selling_price,
        tax_rate_pct=payload.tax_rate_pct,
        is_perishable=payload.is_perishable,
        status=payload.status,
    )
    db.add(product)
    db.flush()

    # 4. Attach initial barcode if requested
    if initial_barcode:
        barcode_rec = ProductBarcode(
            id=uuid.uuid4(),
            organization_id=payload.organization_id,
            product_id=product.id,
            barcode=initial_barcode,
            barcode_type=payload.barcode_type or "EAN13",
            is_primary=True,
            is_active=True,
        )
        db.add(barcode_rec)
        db.flush()

    # 5. Map product to requested store(s) so it is immediately scannable at POS
    target_store_ids: list[uuid.UUID] = []
    if getattr(payload, "store_id", None) is not None:
        st = db.execute(
            select(Store).where(Store.organization_id == payload.organization_id, Store.id == payload.store_id)
        ).scalar_one_or_none()
        if not st:
            raise ValueError("Selected store does not belong to this organization.")
        target_store_ids.append(st.id)
    elif getattr(payload, "map_to_all_stores", False):
        target_store_ids = list(
            db.execute(
                select(Store.id).where(Store.organization_id == payload.organization_id, Store.status == "ACTIVE")
            ).scalars().all()
        )

    for sid in target_store_ids:
        db.add(
            StoreProduct(
                id=uuid.uuid4(),
                organization_id=payload.organization_id,
                store_id=sid,
                product_id=product.id,
                is_active=True,
            )
        )

    db.commit()
    db.refresh(product)
    return product


def update_product(db: Session, org_id: uuid.UUID, product_id: uuid.UUID, payload: ProductUpdate) -> Product:
    """Update catalog product metadata, prices, or status."""
    product = db.execute(
        select(Product).where(
            Product.organization_id == org_id,
            Product.id == product_id,
        )
    ).scalar_one_or_none()
    if not product:
        raise ProductNotFoundError(f"Product '{product_id}' not found for organization '{org_id}'.")

    if payload.name is not None:
        product.name = payload.name.strip()
    if payload.category is not None:
        product.category = payload.category.strip() if payload.category else None
    if payload.brand is not None:
        product.brand = payload.brand.strip() if payload.brand else None
    if payload.unit_of_measure is not None:
        product.unit_of_measure = payload.unit_of_measure.strip()
    if payload.base_purchase_price is not None:
        product.base_purchase_price = payload.base_purchase_price
    if payload.base_selling_price is not None:
        product.base_selling_price = payload.base_selling_price
    if payload.tax_rate_pct is not None:
        product.tax_rate_pct = payload.tax_rate_pct
    if payload.is_perishable is not None:
        product.is_perishable = payload.is_perishable
    if payload.status is not None:
        product.status = payload.status

    db.commit()
    db.refresh(product)
    return product


def get_product(db: Session, org_id: uuid.UUID, product_id: uuid.UUID) -> Product:
    """Retrieve product with all barcodes attached."""
    product = db.execute(
        select(Product).where(
            Product.organization_id == org_id,
            Product.id == product_id,
        )
    ).scalar_one_or_none()
    if not product:
        raise ProductNotFoundError(f"Product '{product_id}' not found for organization '{org_id}'.")
    return product


def search_products(
    db: Session,
    org_id: uuid.UUID,
    search: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> Tuple[List[Product], int]:
    """Search products by name, SKU, or brand with pagination."""
    stmt = select(Product).where(Product.organization_id == org_id)

    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Product.name.ilike(term),
                Product.sku.ilike(term),
                Product.brand.ilike(term),
            )
        )

    if category:
        stmt = stmt.where(Product.category == category)

    if status:
        stmt = stmt.where(Product.status == status)

    # Count total
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total_count = db.execute(count_stmt).scalar() or 0

    # Fetch page
    stmt = stmt.order_by(Product.name.asc()).offset(offset).limit(limit)
    items = db.execute(stmt).scalars().all()

    return list(items), total_count


def add_barcode(
    db: Session,
    org_id: uuid.UUID,
    product_id: uuid.UUID,
    payload: BarcodeCreate,
) -> ProductBarcode:
    """
    Register an additional barcode for a product.
    Enforces tenant uniqueness and single-active-primary constraint.
    """
    # 1. Verify product existence in this organization
    product = db.execute(
        select(Product).where(
            Product.organization_id == org_id,
            Product.id == product_id,
        )
    ).scalar_one_or_none()
    if not product:
        raise ProductNotFoundError(f"Product '{product_id}' not found for organization '{org_id}'.")

    cleaned_barcode = payload.barcode.strip()

    # 2. Check barcode uniqueness in organization
    existing = db.execute(
        select(ProductBarcode).where(
            ProductBarcode.organization_id == org_id,
            ProductBarcode.barcode == cleaned_barcode,
        )
    ).scalar_one_or_none()
    if existing:
        raise DuplicateBarcodeError(f"Barcode '{cleaned_barcode}' already exists in this organization.")

    # 3. If new barcode is primary, demote existing primary barcodes for this product
    if payload.is_primary:
        existing_primaries = db.execute(
            select(ProductBarcode).where(
                ProductBarcode.organization_id == org_id,
                ProductBarcode.product_id == product_id,
                ProductBarcode.is_primary == True,
            )
        ).scalars().all()
        for b in existing_primaries:
            b.is_primary = False
        db.flush()

    barcode_rec = ProductBarcode(
        id=uuid.uuid4(),
        organization_id=org_id,
        product_id=product_id,
        barcode=cleaned_barcode,
        barcode_type=payload.barcode_type,
        is_primary=payload.is_primary,
        is_active=payload.is_active,
    )
    db.add(barcode_rec)
    db.commit()
    db.refresh(barcode_rec)
    return barcode_rec


def update_barcode_status(
    db: Session,
    org_id: uuid.UUID,
    barcode_id: uuid.UUID,
    payload: BarcodeStatusUpdate,
) -> ProductBarcode:
    """Controlled activation, deactivation, or primary designation of an existing barcode."""
    barcode_rec = db.execute(
        select(ProductBarcode).where(
            ProductBarcode.organization_id == org_id,
            ProductBarcode.id == barcode_id,
        )
    ).scalar_one_or_none()
    if not barcode_rec:
        raise BarcodeNotFoundError(f"Barcode record '{barcode_id}' not found for organization '{org_id}'.")

    # If promoting to primary, demote other active barcodes for the same product
    if payload.is_primary is True:
        existing_primaries = db.execute(
            select(ProductBarcode).where(
                ProductBarcode.organization_id == org_id,
                ProductBarcode.product_id == barcode_rec.product_id,
                ProductBarcode.id != barcode_id,
                ProductBarcode.is_primary == True,
            )
        ).scalars().all()
        for b in existing_primaries:
            b.is_primary = False
        barcode_rec.is_primary = True

    if payload.is_active is not None:
        barcode_rec.is_active = payload.is_active

    db.commit()
    db.refresh(barcode_rec)
    return barcode_rec


def resolve_product_by_barcode(
    db: Session,
    org_id: uuid.UUID,
    barcode: str,
    store_id: Optional[uuid.UUID] = None,
) -> ResolvedProductPriceResponse:
    """
    Authoritative barcode lookup for POS scanning and inventory operations.
    
    Rules:
      1. Returns only active barcodes for active products within the caller's organization.
      2. If store_id is supplied:
         - Verifies product is mapped and active in the store (raises ProductNotMappedToStoreError if not).
         - Resolves price as: store_selling_price if configured, otherwise base_selling_price.
      3. If store_id is None, returns base catalog price.
    """
    cleaned_barcode = barcode.strip()

    # Query active barcode and joined active product in organization
    stmt = (
        select(ProductBarcode, Product)
        .join(Product, Product.id == ProductBarcode.product_id)
        .where(
            ProductBarcode.organization_id == org_id,
            ProductBarcode.barcode == cleaned_barcode,
            ProductBarcode.is_active == True,
            Product.status == "ACTIVE",
        )
    )
    result = db.execute(stmt).first()
    if not result:
        raise BarcodeNotFoundError(
            f"No active product found with barcode '{cleaned_barcode}' in organization '{org_id}'."
        )

    barcode_rec, product = result

    # Resolve store-level pricing and availability
    store_price: Optional[Decimal] = None
    is_store_override = False
    is_available = True
    target_store_id = store_id or uuid.UUID("00000000-0000-0000-0000-000000000000")

    available_stock: Optional[Decimal] = None
    if store_id is not None:
        sp = db.execute(
            select(StoreProduct).where(
                StoreProduct.organization_id == org_id,
                StoreProduct.store_id == store_id,
                StoreProduct.product_id == product.id,
            )
        ).scalar_one_or_none()

        if not sp or not sp.is_active:
            raise ProductNotMappedToStoreError(
                f"Product '{product.name}' ({product.sku}) is not mapped to store '{store_id}' or is currently inactive."
            )

        is_available = sp.is_active
        if sp.store_selling_price is not None and sp.store_selling_price >= Decimal("0.000"):
            store_price = sp.store_selling_price
            resolved_selling_price = sp.store_selling_price
            is_store_override = True
        else:
            resolved_selling_price = product.base_selling_price
            is_store_override = False

        try:
            from app.services.ledger import get_stock_balance
            stock_bal = get_stock_balance(db, org_id, store_id, product.id)
            available_stock = stock_bal.sellable
        except OperationalError:
            available_stock = None
    else:
        resolved_selling_price = product.base_selling_price

    return ResolvedProductPriceResponse(
        product_id=product.id,
        organization_id=product.organization_id,
        store_id=target_store_id,
        sku=product.sku,
        product_name=product.name,
        category=product.category,
        brand=product.brand,
        unit_of_measure=product.unit_of_measure,
        is_perishable=product.is_perishable,
        is_available_for_sale=is_available,
        scanned_barcode=cleaned_barcode,
        resolved_selling_price=resolved_selling_price,
        is_store_override=is_store_override,
        store_selling_price=store_price,
        base_selling_price=product.base_selling_price,
        base_purchase_price=product.base_purchase_price,
        tax_rate_pct=product.tax_rate_pct,
        available_stock=available_stock,
    )


def resolve_product_price_by_id(
    db: Session,
    org_id: uuid.UUID,
    product_id: uuid.UUID,
    store_id: Optional[uuid.UUID] = None,
) -> dict:
    """Resolve store-specific selling price (or base fallback) for a product ID (used by POS manual search)."""
    product = db.execute(
        select(Product).where(Product.organization_id == org_id, Product.id == product_id)
    ).scalar_one_or_none()
    if not product:
        raise ProductNotFoundError(f"Product {product_id} not found")
    if product.status != "ACTIVE":
        raise ProductNotMappedToStoreError(f"Product '{product.name}' is {product.status} and cannot be sold")

    store_price = None
    is_store_override = False
    resolved_selling_price = product.base_selling_price

    if store_id is not None:
        sp = db.execute(
            select(StoreProduct).where(
                StoreProduct.organization_id == org_id,
                StoreProduct.store_id == store_id,
                StoreProduct.product_id == product.id,
            )
        ).scalar_one_or_none()
        if sp and sp.store_selling_price is not None and sp.store_selling_price >= Decimal("0.000"):
            store_price = sp.store_selling_price
            resolved_selling_price = sp.store_selling_price
            is_store_override = True

    return {
        "product_id": str(product.id),
        "sku": product.sku,
        "product_name": product.name,
        "resolved_price": float(resolved_selling_price),
        "resolved_selling_price": float(resolved_selling_price),
        "base_selling_price": float(product.base_selling_price),
        "store_selling_price": float(store_price) if store_price is not None else None,
        "tax_rate_pct": float(product.tax_rate_pct),
        "is_store_specific_override": is_store_override,
    }

