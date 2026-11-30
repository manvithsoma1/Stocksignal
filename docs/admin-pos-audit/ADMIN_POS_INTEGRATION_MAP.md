# ADMIN–POS INTEGRATION MAP
## StockSignal Complete Dependency Chain
**Audit Date:** 2026-11-29  
**Type:** Inspection-Only Architecture Trace  

---

## Full Dependency Chain

```
Organization → Store → User → Role → Product → Barcode → StorePrice → Inventory → POS Invoice → Movement → AuditLog
```

---

## Entity Relationship Map

### 1. Organization
- **Model:** `Organization` (table: `organizations`)
- **Key fields:** `id (UUID PK)`, `name`, `slug`, `status`
- **Relationships:** Has many Stores, Users, SaaSSubscriptions, PlatformAuditLogs
- **Multi-tenancy root:** All other entities carry `organization_id`

### 2. Store
- **Model:** `Store` (table: `stores`)
- **Key fields:** `organization_id (FK)`, `id (UUID)`, `store_code`, `name`, `status`
- **Composite PK:** `(organization_id, id)` enforced by unique constraint `uq_stores_org_id`
- **Relationships:** Has many Users, StoreProducts, Batches, InventoryMovements, Invoices

### 3. User
- **Model:** `User` (table: `users`)
- **Key fields:** `organization_id (FK)`, `store_id (FK nullable)`, `id`, `email`, `hashed_password`, `role`, `status`
- **Unique:** `uq_users_org_email (organization_id, email)` — no duplicate emails per org
- **Role enum values:** `CASHIER`, `STORE_MANAGER`, `RETAILER_ADMIN`, `SUPER_ADMIN`
- **Status values:** `ACTIVE`, `INACTIVE`
- **Token:** Embeds `uid`, `oid`, `rol` in HMAC-SHA256 token on login

### 4. Role → Permissions (Design Intent)
```
CASHIER       → POS only (checkout, scan, view invoices)
STORE_MANAGER → CASHIER + GRN + procurement + stock counts + inventory
RETAILER_ADMIN→ STORE_MANAGER + user management + subscription
SUPER_ADMIN   → Full platform access across all organizations
```
⚠️ **Currently not enforced at API level**

### 5. Product Catalogue
- **Model:** `Product` (table: `products`)
- **Key fields:** `organization_id`, `id`, `sku (unique per org)`, `name`, `category`, `base_purchase_price`, `base_selling_price`, `tax_rate_pct`, `status`
- **Barcode link:** `ProductBarcode` (table: `product_barcodes`) — many barcodes per product
- **Store price:** `StoreProduct` (table: `store_products`) — per-store selling price override

### 6. Barcode
- **Model:** `ProductBarcode` (table: `product_barcodes`)
- **Key fields:** `organization_id`, `product_id`, `barcode (unique per org)`, `is_primary`, `status`
- **Scanner resolution:** `GET /api/v1/products/by-barcode/{barcode}?organization_id=...&store_id=...`
  - Returns product details + resolved selling price
  - Applies store override if `StoreProduct` mapping exists
  - Applies `is_primary` for display purposes

### 7. Store-Specific Price (StoreProduct)
- **Model:** `StoreProduct` (table: `store_products`)
- **Key fields:** `organization_id`, `store_id`, `product_id`, `store_selling_price (nullable)`, `reorder_level`, `target_stock_level`
- **Price cascade:**
  ```
  store_selling_price (not null and >= 0) → use it
  else → product.base_selling_price
  ```
  Resolved server-side in `pos_service._resolve_product_price()` ✓

### 8. Inventory Ledger
- **Model:** `InventoryMovement` + `InventoryMovementPosting`
- **Design:** Double-entry, append-only ledger
- **Movement types:** `GRN_RECEIPT`, `SALE`, `RETURN_SELLABLE`, `RETURN_UNSELLABLE`, `ADJUSTMENT`, `RECLASSIFY`, `TRANSFER_IN`, `TRANSFER_OUT`, `REVERSAL`, `STOCK_COUNT`
- **Bucket types:** `SELLABLE`, `QUARANTINED`
- **Balance:** Calculated as `SUM(quantity_delta)` from all postings per bucket
- **Idempotency:** `idempotency_key` field on movements prevents duplicate postings

### 9. POS Invoice
- **Model:** `Invoice` + `InvoiceLine`
- **Invoice fields:** `organization_id`, `store_id`, `invoice_number`, `status = "COMPLETED"`, `payment_method`, `cashier_name`, totals
- **InvoiceLine:** References `product_id`, `batch_id`, quantities, prices, taxes
- **Created atomically with:** SALE inventory movements

### 10. Inventory Movement (from POS)
- **Type:** `MovementType.SALE`
- **Posting:** `BucketType.SELLABLE` with negative `quantity_delta`
- **Idempotency key:** `SALE-{invoice_id}-{line_id}`
- **Linked to:** `external_document_id = invoice_number`

### 11. Audit Log
- **Model:** `PlatformAuditLog`
- **Triggered by:** auth events only (login, user create, user update, subscription update)
- **NOT triggered by:** product changes, inventory movements, POS transactions

---

## End-to-End Flow: Admin Creates Cashier → Cashier Scans → Checkout

```mermaid
sequenceDiagram
    participant Admin as RETAILER_ADMIN
    participant API as FastAPI Backend
    participant DB as PostgreSQL

    Admin->>API: POST /auth/users (email, role=CASHIER, store_id)
    API->>DB: Check subscription user limit
    API->>DB: Check duplicate email
    API->>DB: INSERT users (hashed_password via PBKDF2)
    API->>DB: INSERT platform_audit_logs (USER_CREATED)
    DB-->>API: User created
    API-->>Admin: UserResponse

    Note over Admin,DB: Cashier logs in...

    Admin->>API: POST /auth/login (email, password)
    API->>DB: SELECT users WHERE email = ?
    API->>API: verify_password (PBKDF2)
    API->>DB: INSERT platform_audit_logs (AUTH_LOGIN)
    API-->>Admin: access_token (HMAC-SHA256)

    Note over Admin,DB: Cashier scans barcode...

    Admin->>API: GET /products/by-barcode/{barcode}?org_id&store_id
    API->>DB: SELECT product_barcodes WHERE barcode = ? AND org_id = ?
    API->>DB: SELECT store_products WHERE store_id = ? AND product_id = ?
    DB-->>API: Product + resolved_selling_price
    API-->>Admin: ProductData + price

    Note over Admin,DB: Cashier checks out...

    Admin->>API: POST /pos/validate-cart (org_id, store_id, items)
    API->>DB: Verify store, products (org-scoped)
    API->>DB: Aggregate sellable stock from postings
    API-->>Admin: CartValidationResponse (is_checkout_allowed, warnings)

    Admin->>API: POST /pos/checkout (org_id, store_id, items, payment)
    API->>DB: Validate store, products, prices (server-side)
    API->>DB: Check sellable stock balance
    API->>DB: INSERT invoice + invoice_lines
    API->>DB: INSERT inventory_movement (SALE, -qty, SELLABLE)
    API->>DB: INSERT inventory_movement_posting (-qty, SELLABLE)
    API->>DB: db.commit()
    DB-->>API: Committed
    API-->>Admin: InvoiceResponse
```

---

## Cross-System Verification Points

### Admin → POS Dependency Chain

| Step | Prerequisite | Provided By | Used By |
|---|---|---|---|
| Org exists | Org record in DB | Seeded/created externally | All |
| Store exists | Store record in DB | Seeded/decision-support | POS, inventory |
| User created | POST /auth/users | RETAILER_ADMIN | Cashier login |
| Cashier assigned to store | user.store_id set | PATCH /auth/users | Store-level filtering |
| Product in catalogue | products table | Product management | Barcode scan, checkout |
| Barcode mapped | product_barcodes | Barcode management | Scanner resolution |
| Store price set | store_products | StoreProduct mgmt | Price resolution |
| Inventory in SELLABLE bucket | Via GRN → ledger | Procurement → GRN → receive | Stock checks |
| POS checkout | Invoice + movements | Cashier at POS | Sales reporting |
| Returns | ReturnOrder | Returns desk | Refunds, re-stocking |

### What is Fully Connected (End-to-End Verified)
- ✓ Organization → Store → Inventory → POS invoice → SALE movement
- ✓ Barcode → Product → StoreProduct price → POS cart
- ✓ GRN receipt → InventoryMovement (GRN_RECEIPT) → Sellable stock → POS checkout
- ✓ POS invoice → ReturnOrder → RETURN_SELLABLE or RETURN_UNSELLABLE movement
- ✓ Login → AuditLog; User creation → AuditLog; Subscription change → AuditLog

### What is Disconnected
- ✗ Token verification not wired into API request chain
- ✗ User role not enforced by server for any endpoint
- ✗ Organization_id from token not cross-validated against request org_id
- ✗ Stock count adjustments not logged to platform_audit_logs
- ✗ Procurement/GRN events not logged to platform_audit_logs
