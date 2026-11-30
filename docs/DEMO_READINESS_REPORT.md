# StockSignal — Live Demo-Ready Application Report & Walkthrough Guide

## 1. System Status & Service Architecture

The complete **StockSignal Enterprise Inventory & Point of Sale (POS) Platform** is fully initialized, seeded with realistic operational data, and actively running on local services:

| Component | Technology | Local URL / Port | Status |
| :--- | :--- | :--- | :--- |
| **Database** | PostgreSQL 15 | `localhost:5432` (`stocksignal`) | **ONLINE** (Verified, 11 Migrations) |
| **Backend API** | FastAPI + SQLAlchemy 2.0 (Python 3.12) | `http://localhost:8000` | **ONLINE** (`/api/v1`) |
| **Frontend UI** | React 18 + Vite + Lucide Icons | `http://localhost:5173` | **ONLINE** (Production build clean) |
| **API Docs (Swagger)**| FastAPI OpenAPI UI | `http://localhost:8000/docs` | **ONLINE** |

---

## 2. Seeded Multi-Store Enterprise Dataset

The application is loaded with a complete, idempotent retail supermarket dataset under organization **StockSignal Demo Retail** (`STOCKSIGNAL_DEMO`):

### A. Store Network (3 Branches)
1. **STORE001 — Chennai Central Flagship** (Active, High Volume, 2 Express POS Registers)
2. **STORE002 — Chennai South Express** (Active, Neighborhood Micro-Store)
3. **STORE003 — Bangalore Cyber City Hub** (Active, Tech Park Premium Outlet with +5% Store Price Override)

### B. SaaS Subscription & Quotas
- **Tier:** `GROWTH` (Active through December 31, 2027)
- **Store Limit:** 5 Stores (3 Active, 2 Remaining Quota)
- **User Limit:** 25 Users (6 Active, 19 Remaining Quota)
- **SKU Limit:** 20,000 SKUs (28 Active Monitored Products)
- **Features:** AI Forecasting, FEFO Perishable Batch Tracking, Double-Entry Ledger, POS Thermal Billing.

---

## 3. Demo Roles & Authenticated User Roster

All demo accounts are provisioned with password: **`Admin@123`**

| Role | Name | Email | Assigned Store Scope | Key Permissions & Capabilities |
| :--- | :--- | :--- | :--- | :--- |
| **SUPER_ADMIN** | Root System Admin | `superadmin@stocksignal.io` | Global / Cross-Org | Provision organizations, adjust SaaS subscription tiers and store/user quota limits, view global audit trail. |
| **RETAILER_ADMIN**| Arun Kumar | `retailer.admin@stocksignal.io`| Organization-Wide | Create/edit stores, provision staff accounts, assign store managers, manage supplier master, view macro P&L metrics. |
| **STORE_MANAGER** | Priya Sharma | `store.manager@stocksignal.io` | `STORE001` (Chennai Flagship) | Approve POs, receive GRNs, conduct cycle counts, process customer returns, view store-level sales & forecasting. |
| **STORE_MANAGER** | Karthik Subramanian | `manager.south@stocksignal.io` | `STORE002` (Chennai South) | Store-level operations for South branch. |
| **CASHIER** | Ramesh | `cashier1@stocksignal.io` | `STORE001` (Express Lane 1)| POS barcode scanning, cart updates, multi-tender billing (Cash/UPI/Card), thermal receipt generation. |
| **CASHIER** | Suresh | `cashier2@stocksignal.io` | `STORE001` (Express Lane 2)| Secondary cashier register lane. |

> **Interactive Role Switcher:** In the top navigation bar of the web interface (`http://localhost:5173`), you can switch between **Cashier**, **Store Manager**, **Retailer Admin**, and **Super Admin** with one click to test UI and backend permissions live!

---

## 4. Complete Operational Screen Walkthrough (10-Minute Demo Script)

### Step 1: Point of Sale (POS) Billing (`pos` tab)
1. Navigate to **Store Operations → POS Billing & Checkout**.
2. Notice the live Cashier identity (`Ramesh (Cashier 01)`) and Register (`REG-STORE001-EXPRESS`).
3. Click **"Manual SKU Search"** (or use the simulated barcode input).
4. Search for `Milk` or `Amul` and click **"Add to Cart"** (SKU: `DAI-MILK-500ML`, Barcode: `8901262010015`).
5. Scan or add `Modern Whole Wheat Bread` (`8901262010053`) and `Real Fruit Juice` (`8901262010060`).
6. Update quantities; notice subtotal, 5% and 12% GST tax splits recalculate automatically.
7. Click **"Tender & Checkout"**:
   - Select **Cash**: Enter `₹500.00`; notice the live change calculator displays `₹287.00`.
   - Select **UPI**: Displays scan-to-pay QR instructions.
   - Select **Card**: Ready for POS EDC terminal sync.
8. Click **"Confirm & Complete Sale"**:
   - The backend validates stock in `BucketType.SELLABLE`.
   - Posts atomic double-entry deductions (`MovementType.SALE`).
   - Generates an official tax invoice (`INV-2026-XXXXX`).
   - Opens the thermal print-ready receipt modal with print button.
   - The transaction immediately appears in the **Recent Store Invoices** table below.

### Step 2: Returns & Refunds (`returns` tab)
1. Navigate to **Store Operations → Returns & Refunds**.
2. Enter the invoice number just generated (or click an existing invoice like `INV-2026-00101`).
3. Select an item to return, choose reason ("Defective packaging" or "Customer change of mind"), and choose restock destination (**Restock to Sellable** or **Quarantine**).
4. Submit return: generates credit note and posts compensatory `MovementType.RETURN_SELLABLE` ledger entry.

### Step 3: Product Master & Store-Level Pricing (`products` tab)
1. Navigate to **Store Operations → Product Master & Barcodes**.
2. View all 28 products with categories (Dairy, Bakery, Beverages, Snacks, Personal Care, Household, Staples).
3. Click the **"Edit"** button on any product row:
   - Edit modal opens allowing real-time modification of product name, brand, purchase price, selling price, and GST rate %.
   - Changes persist directly to PostgreSQL.
4. Click **"Barcodes"** to view primary and secondary barcodes.

### Step 4: Procurement & Goods Receiving (`procurement` & `grn` tabs)
1. Navigate to **Suppliers & Purchase Orders**:
   - View existing suppliers (Heritage Dairy, Britannia, HUL).
   - View PO `PO-2026-001` (COMPLETED) and `PO-2026-002` (ISSUED).
2. Navigate to **Goods Receiving (GRN)**:
   - View GRN `GRN-2026-001` verifying received vs accepted lots, temperature logging, and batch assignment.

### Step 5: Unified Double-Entry Ledger (`ledger` tab)
1. Navigate to **Inventory & Ledger → Unified Double-Entry Ledger**.
2. Inspect the immutable audit log:
   - Every movement (`GRN_RECEIPT`, `SALE`, `RETURN_SELLABLE`) contains timestamp, actor, idempotency key, batch code, and bucket split (`SELLABLE` vs `QUARANTINED`).
   - Mathematical proof: Sum of debits and credits strictly balances.

### Step 6: Physical Stock Audit & Cycle Count (`reconciliation` tab)
1. Navigate to **Physical Stock Audit & Count**.
2. View completed audit session `SCN-2026-W47`.
3. View itemized reconciliation comparing system book quantity against physical counted quantity with zero phantom inventory variance.

### Step 7: AI Demand Forecasting & FEFO Perishables (`forecasting` & `perishables` tabs)
1. Navigate to **AI & Decision Support → Perishable Expiry (FEFO)**:
   - Identifies batches with near-term expiry (urgent batches expiring in 2-3 days).
   - Demonstrates automated markdown recommendations to prevent supermarket wastage.
2. Navigate to **Demand Forecast (ML)**:
   - Displays 14-day demand forecast curves, expected stock requirements, and safety stock reorder triggers.

### Step 8: Staff RBAC & SaaS Controls (`admin` tab)
1. Navigate to **Administration → Staff RBAC & SaaS Controls**.
2. Explore the 5 administrative sub-tabs:
   - **Executive Dashboard:** Macro store performance table, aggregated inventory valuation, live transaction stream.
   - **Stores & Branches:** List stores, add new store modal (with quota limit enforcement), edit store details/status.
   - **Staff Directory & RBAC:** View staff roster across all 4 roles, provision new staff account modal, edit user status/role modal.
   - **SaaS Subscription:** View current `GROWTH` tier, max stores (5), max users (25), SKU limits, and modify subscription modal.
   - **Security Audit Trail:** Immutable tamper-evident audit logs of logins, store provisioning, subscription changes, and role assignments.

---

## 5. Startup Commands Reference

If restarting the server in the future:

```powershell
# 1. Start PostgreSQL (Port 5432)
& "C:\Program Files\PostgreSQL\15\bin\postgres.exe" -D "C:\Program Files\PostgreSQL\15\data"

# 2. Start Backend API (Port 8000)
$env:PYTHONPATH="backend"
$env:DATABASE_URL="postgresql://postgres:postgres@localhost:5432/stocksignal"
py -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 3. Start Frontend UI (Port 5173)
cd frontend
npm run dev -- --host 0.0.0.0 --port 5173
```
