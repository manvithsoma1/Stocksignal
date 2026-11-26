# StockSignal — Existing System Audit Report (Phase Zero)

**Date of Audit:** 2026-11-22  
**Auditor Role:** Senior Software Architect & Lead Full-Stack Engineer  
**System Evaluated:** StockSignal Retail Operations & Inventory Intelligence Platform  
**Audit Purpose:** Comprehensive assessment of current codebase, schemas, APIs, intelligence modules, and operational gaps prior to Phase One execution.

---

## 1. Feature Classification Matrix

Every capability requested across the target platform architecture is classified below according to empirical inspection:

| Domain | Capability / Feature | Status | Notes & Evidence |
| :--- | :--- | :--- | :--- |
| **Inventory Core** | Double-Entry Immutable Ledger | **IMPLEMENTED AND VERIFIED** | `inventory_movements` and `inventory_movement_postings` with PostgreSQL triggers (`stocksignal_check_movement_postings`) guaranteeing delta balancing. |
| **Inventory Core** | Reversals & Constraints | **IMPLEMENTED AND VERIFIED** | Composite foreign keys `(organization_id, reversed_movement_id)` prevent cross-tenant leakage; partial unique index enforces single reversal. |
| **Inventory Core** | Bucket Segregation (SELLABLE vs QUARANTINED) | **IMPLEMENTED AND VERIFIED** | `BucketType` enum, `/api/v1/inventory/reclassify` endpoint, and posting checks verified. |
| **Inventory Core** | Store Stock Transfers | **IMPLEMENTED AND VERIFIED** | Atomic paired movements (`TRANSFER_OUT` and `TRANSFER_IN`) via `/api/v1/inventory/transfers`. |
| **Inventory Core** | Batch & Expiry Tracking | **IMPLEMENTED AND VERIFIED** | `batches` table linked to store-products with expiry and received dates. |
| **Retail Ops** | Product & SKU Catalog | **PARTIALLY IMPLEMENTED** | `products` table has `id`, `org_id`, `sku`, `name`, `category`, `unit_of_measure`, `is_perishable`. **Missing:** `barcode`, `purchase_price`, `selling_price`, `tax_rate`, `brand`. |
| **Retail Ops** | Barcode Management & Search | **NOT IMPLEMENTED** | No barcode column, no barcode search endpoints, no alternative barcodes. |
| **Retail Ops** | Barcode Scanner Simulator | **NOT IMPLEMENTED** | No dedicated scanner input, auto-focus, or keystroke simulation in UI. |
| **Retail Ops** | Supplier Management | **NOT IMPLEMENTED** | No `suppliers` table, no supplier API endpoints, no supplier UI. |
| **Retail Ops** | Purchase Orders | **NOT IMPLEMENTED** | No `purchase_orders` or `purchase_order_items` tables or workflows. |
| **Retail Ops** | Goods Receiving (GRN Workflow) | **PARTIALLY IMPLEMENTED** | Backend ingestion service has CSV parser for `GOODS_RECEIVED` generating ledger movements, but no interactive UI, no PO matching, no partial receipt verification screen. |
| **Retail Ops** | Point of Sale (POS Billing) | **NOT IMPLEMENTED** | No cashier checkout interface, no register session model, no bill generation, no cart management. |
| **Retail Ops** | Sales Invoicing & Receipts | **NOT IMPLEMENTED** | No `invoices` or `invoice_items` tables, no receipt generator. `SALE` movements are currently created only via CSV import or synthetic scripts. |
| **Retail Ops** | Returns & Refunds Workflow | **PARTIALLY IMPLEMENTED** | `RETURN_SELLABLE` and `RETURN_UNSELLABLE` movement types exist in ledger enum, but no invoice linkage, no return validation workflow, and no UI. |
| **Retail Ops** | Physical Stock Count Audit | **PARTIALLY IMPLEMENTED** | `/api/v1/decision-support/reconcile/product` compares physical count to ledger and categorizes discrepancies (SHRINKAGE, MISCLASSIFICATION, SURPLUS). **Missing:** Session management, count sheet, approval workflow, and ledger adjustment commit. |
| **Intelligence** | Demand Forecasting Engine | **IMPLEMENTED AND VERIFIED** | LightGBM M5 benchmark model + heuristic autoregressive multi-step lag generator. Recently enhanced with lag-28 padding disclosures, backtest comparison, and confidence scoring. |
| **Intelligence** | Stockout Risk Prediction | **IMPLEMENTED AND VERIFIED** | Days of supply and stockout runway calculated dynamically from sellable balance and average daily sales. |
| **Intelligence** | Perishable Risk & FEFO Ranking | **IMPLEMENTED AND VERIFIED** | `assess_batch` computes expected demand, unsold units, value at risk, and risk tiers (CRITICAL, URGENT, WATCH, SAFE, EXPIRED). FEFO sequential ranking enhanced with exposure and quantity secondary tiebreakers. |
| **Intelligence** | Action Recommendations Engine | **IMPLEMENTED AND VERIFIED** | Heuristic generator outputs `MARKDOWN_REVIEW`, `RESTOCK`, `PHYSICAL_COUNT`, `MONITOR`. Full lifecycle (PENDING -> APPROVED -> IN_PROGRESS -> COMPLETED -> VERIFIED) tracked in `action_recommendations`. |
| **Intelligence** | Data Ingestion & Linage | **IMPLEMENTED AND VERIFIED** | `data_upload_batches` tracks SHA-256 deduplicated CSV/Excel imports with validation states. |
| **Administration** | Multi-Tenant Data Isolation | **PARTIALLY IMPLEMENTED** | All core tables carry `organization_id` with composite FKs. Header `X-Organization-ID` is supported in config. **Missing:** True row-level security (RLS) enforcement and authenticated identity claims. |
| **Administration** | User & Role Management (RBAC) | **NOT IMPLEMENTED** | No `users`, `roles`, or `permissions` tables. Currently no login or session authentication exists (single anonymous client). |
| **Administration** | Store/Branch Management UI | **PARTIALLY IMPLEMENTED** | `stores` table exists with 2 seeded branches. Read-only dropdown in top navbar. No UI to create, edit, or configure stores. |
| **Administration** | Platform Super Admin (SaaS) | **NOT IMPLEMENTED** | No SaaS tenant onboarding, subscription plan management, limits enforcement, or platform audit logs. |

---

## 2. What Is Already Working

1. **Double-Entry Ledger Foundation:**
   - Strict quantity-balanced movements with database-level trigger checks (`stocksignal_check_movement_postings`).
   - Clean bucket separation (`SELLABLE` vs `QUARANTINED`).
   - Immutable movements with formal reversals via `reversed_movement_id`.
   - Batch-level postings and store-level stock aggregation without N+1 query overhead.
2. **Decision Support & Intelligence:**
   - Dynamic store overview KPI computation.
   - Perishable batch tracking with FEFO ranking and risk tiering.
   - LightGBM demand forecasting with 14-day projection curves and stockout runway.
   - Action recommendations with approval/rejection lifecycle.
3. **Data Ingestion Wizard:**
   - Drag-and-drop CSV parser with SHA-256 deduplication and validation logging.
4. **Local Runtime:**
   - FastAPI backend runs smoothly on `http://localhost:8000`.
   - Vite React frontend runs smoothly on `http://localhost:5173`.

---

## 3. What Needs Improvement

1. **Product Master Data:**
   - Currently, `Product` has no barcode, selling price, purchase cost, or tax rate. These are required for POS billing, margin calculations, and dynamic markdowns.
2. **Recommendation Engine Formulae:**
   - Markdown percentages were previously fixed at 40%. Need dynamic margin-aware and shelf-life-aware calculations.
3. **Physical Stock Reconciliation:**
   - Currently a single stateless POST calculation endpoint. Needs a persistent session workflow where discrepancies are approved before a `PHYSICAL_COUNT_ADJUSTMENT` movement is posted to the ledger.
4. **Frontend Architecture:**
   - The frontend currently resides in a single monolithic `App.jsx` (~1,280 lines). It needs modularization into clean, dedicated feature views without altering existing styling or layouts.

---

## 4. What Is Completely Missing

1. **Barcode Architecture & USB Scanner Simulator:**
   - Barcode indexing on products.
   - POS input listener simulating USB HID barcode scanner entry (keystrokes + Enter).
2. **Supplier & Purchase Management:**
   - Supplier directory and purchase order lifecycle.
3. **Interactive Goods Receipt Note (GRN):**
   - Step-by-step receipt modal/screen that receives items, captures batch numbers and expiry dates, and immediately posts a `GRN_RECEIPT` to the ledger.
4. **Point of Sale (POS) Billing Screen:**
   - Fast checkout UI, cart state management, tender calculation, receipt generation, and atomic `SALE` ledger deduction.
5. **Customer Returns Workflow:**
   - Invoice lookup, item condition check, and ledger posting (`RETURN_SELLABLE` or `RETURN_UNSELLABLE`).
6. **Authentication & Role-Based Access Control (RBAC):**
   - User authentication, JWT tokens, and role scoping (Cashier, Store Manager, Retailer Admin, Platform Super Admin).
7. **SaaS Multi-Tenant Management:**
   - Tenant onboarding, plan limits, and platform-level administration.

---

## 5. Database Schema Evaluation

### Existing Tables (To Be Preserved & Reused As-Is)
- `organizations`
- `stores`
- `products`
- `store_products`
- `batches`
- `inventory_movements`
- `inventory_movement_postings`
- `action_recommendations`
- `data_upload_batches`

### Required New Tables & Columns (Via Additive Alembic Migrations Only)
1. **Product Extensions (Migration `0005_product_barcode_pricing`):**
   - `products.barcode` (VARCHAR(100), indexed, tenant-unique)
   - `products.brand` (VARCHAR(120), nullable)
   - `products.purchase_price` (NUMERIC(12, 3), default 0.000)
   - `products.selling_price` (NUMERIC(12, 3), default 0.000)
   - `products.tax_rate_pct` (NUMERIC(5, 2), default 0.00)
2. **Suppliers & Purchase Orders (Migration `0006_suppliers_and_procurement`):**
   - `suppliers` (`id`, `organization_id`, `name`, `contact_person`, `phone`, `email`, `address`, `gstin`, `status`)
   - `purchase_orders` (`id`, `organization_id`, `store_id`, `supplier_id`, `po_number`, `status`, `total_amount`, `created_at`)
   - `purchase_order_items` (`id`, `organization_id`, `po_id`, `product_id`, `ordered_qty`, `unit_cost`, `received_qty`)
   - `goods_receipt_notes` (`id`, `organization_id`, `store_id`, `supplier_id`, `po_id`, `grn_number`, `received_at`, `status`, `notes`)
   - `goods_receipt_items` (`id`, `organization_id`, `grn_id`, `product_id`, `batch_code`, `expiry_date`, `received_qty`, `unit_cost`)
3. **Sales & POS Billing (Migration `0007_pos_sales_and_invoices`):**
   - `pos_registers` (`id`, `organization_id`, `store_id`, `register_code`, `status`)
   - `invoices` (`id`, `organization_id`, `store_id`, `register_id`, `invoice_number`, `cashier_name`, `subtotal`, `discount_total`, `tax_total`, `grand_total`, `payment_method`, `status`, `created_at`)
   - `invoice_items` (`id`, `organization_id`, `invoice_id`, `product_id`, `quantity`, `unit_price`, `discount_amount`, `tax_amount`, `line_total`)
   - `sales_returns` (`id`, `organization_id`, `store_id`, `invoice_id`, `return_number`, `return_type`, `total_refunded`, `reason`, `processed_by`, `created_at`)
   - `sales_return_items` (`id`, `organization_id`, `return_id`, `product_id`, `quantity`, `condition`, `refund_amount`)
4. **Physical Stock Counts (Migration `0008_physical_stock_counts`):**
   - `stock_count_sessions` (`id`, `organization_id`, `store_id`, `session_code`, `status`, `counted_by`, `approved_by`, `created_at`, `completed_at`)
   - `stock_count_items` (`id`, `organization_id`, `session_id`, `product_id`, `system_sellable`, `system_quarantined`, `counted_sellable`, `counted_quarantined`, `discrepancy_class`, `variance_qty`)
5. **Users & Platform Admin (Migration `0009_users_and_saas_tenancy`):**
   - `users` (`id`, `organization_id`, `email`, `hashed_password`, `full_name`, `role`, `status`, `store_id`)
   - `saas_subscriptions` (`id`, `organization_id`, `plan_name`, `status`, `max_stores`, `max_users`, `valid_until`)
   - `platform_audit_logs` (`id`, `organization_id`, `actor_id`, `action`, `resource`, `details`, `ip_address`, `created_at`)

---

## 6. Security, Integrity & Tenant Isolation Risks

1. **Authentication Deficit:** Currently endpoints accept arbitrary `organization_id` query parameters without validating the caller's authenticated session.
2. **Supabase Cloud Database Status:**
   - Active connection string points to `aws-1-ap-northeast-2.pooler.supabase.com:5432`.
   - Probe confirms the Supabase project `ymvnnunanzbdcexttbbo` is currently **paused** (`FATAL: tenant/user not found`), typical for inactive free-tier instances after 7 days.
   - Local fallback PostgreSQL or resuming the Supabase project is required for live production tests.
3. **Cart Concurrency:** Draft carts must remain in-memory or in an ephemeral draft state; ledger deductions must occur strictly at checkout commit with an `idempotency_key`.

---

## 7. Proposed Sequential Implementation Plan

Following the credit-efficient protocol, the implementation is decomposed into focused, non-breaking phases:

```
[Phase 0: System Audit (COMPLETED)]
           │
           ▼
[Phase 1: Product & Barcode Management] ➔ Add barcode, brand, pricing to schema; implement catalog API & search.
           │
           ▼
[Phase 2: Simulated Barcode Scanner] ➔ POS scanner input widget supporting real USB keystrokes & simulation.
           │
           ▼
[Phase 3 & 4: Procurement & Goods Receiving (GRN)] ➔ Suppliers, POs, and interactive GRN posting to ledger.
           │
           ▼
[Phase 5 & 6: POS Billing, Invoicing & Returns] ➔ Full supermarket checkout, receipts, sale ledger deductions, returns.
           │
           ▼
[Phase 7 & 8: Single Inventory Truth & Stock Counts] ➔ Unify all movements, complete physical stock count session & approvals.
           │
           ▼
[Phase 9 & 10: Operational AI & Forecasting] ➔ Connect posted sales/GRN to LightGBM pipeline with transparent lag reporting.
           │
           ▼
[Phase 11 & 12: Perishable FEFO & Dynamic Recommendations] ➔ Dynamic markdowns and sequential FEFO ranking.
           │
           ▼
[Phase 13 & 14: Retailer Administration & SaaS Multi-Tenancy] ➔ RBAC, user management, and platform tenant administration.
           │
           ▼
[Phase 15 & 16: API Documentation & Commercial UI Polish] ➔ Integration OpenAPI specs and clean navigation groupings.
           │
           ▼
[Phase 17: Comprehensive End-to-End Verification] ➔ Automated integration tests validating the full retail lifecycle.
```

---

## 8. Stopping Condition & Approval Request

Phase Zero is complete. **No application code or database records have been modified.**  
Awaiting user review and authorization to proceed with **Phase One: Product and Barcode Management**.

