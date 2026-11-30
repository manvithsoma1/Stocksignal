# ADMIN–POS GAPS AND RISKS
## StockSignal — Issue Register
**Audit Date:** 2026-11-29  
**Auditor:** Antigravity AI — Inspection-Only  
**Total Issues:** 20 (3 CRITICAL, 6 HIGH, 7 MEDIUM, 4 LOW)  

---

## CRITICAL Issues

---

### ISSUE-001
- **Issue ID:** ISSUE-001  
- **Module:** Authentication / Multi-Tenancy  
- **Severity:** CRITICAL  
- **File:** `backend/app/api/auth.py`, `backend/app/api/pos.py`, `backend/app/api/inventory.py`, `backend/app/api/products.py`, `backend/app/api/returns.py`, `backend/app/api/procurement.py`, `backend/app/api/grn.py`, `backend/app/api/stock_counts.py`, `backend/app/api/decision_support.py`  
- **Function/Endpoint:** ALL API endpoints accepting `organization_id`  
- **Title:** Client-supplied `organization_id` not validated against authenticated user's token

**Reproduction Steps:**
1. Register user in Organization A, obtain token via `POST /api/v1/auth/login`
2. Note Organization B's UUID (guessed, shared, or leaked)
3. Send: `GET /api/v1/auth/users?organization_id={org_B_uuid}` with any valid token header (even if token is from Org A)
4. Note: At this time, the token is not even verified by any middleware
5. Response contains Org B's complete user roster

**Actual Behaviour:** Any request with a valid-looking `organization_id` returns that organization's data. The token from login is never verified on subsequent API calls.

**Expected Behaviour:** `organization_id` should be extracted from the verified token; client-supplied value should be validated against token-embedded `oid` field.

**Business Impact:** Complete multi-tenant data breach. Competitors can access each other's pricing, inventory, customers, users, and financial data.

**Recommended Correction:**
1. Add `get_current_user` dependency that verifies HMAC-SHA256 token signature and expiry
2. Extract `organization_id` from token; reject requests where query/body `org_id ≠ token org_id`
3. Apply `Depends(get_current_user)` to all protected endpoints

---

### ISSUE-002
- **Issue ID:** ISSUE-002  
- **Module:** Authentication / Secret Management  
- **Severity:** CRITICAL  
- **File:** `backend/app/services/auth_service.py`  
- **Line:** 35  
- **Function:** `create_access_token()`  
- **Title:** Authentication secret hardcoded in source code

**Reproduction Steps:**
1. Read `backend/app/services/auth_service.py` line 35
2. `AUTH_SECRET = "stocksignal-secure-auth-secret-key-2026"` is visible
3. Use this secret to construct a valid token with any payload (SUPER_ADMIN, any org_id)

**Actual Behaviour:** Auth secret is a string literal in committed source code.

**Expected Behaviour:** `AUTH_SECRET = os.environ.get("AUTH_SECRET")` with startup check.

**Business Impact:** Complete authentication bypass if source code is exposed. All existing sessions can be forged.

**Recommended Correction:** Move to environment variable; rotate immediately after fix; consider using established JWT library (PyJWT) with RSA or ES256 signing.

---

### ISSUE-003
- **Issue ID:** ISSUE-003  
- **Module:** Authorization / RBAC  
- **Severity:** CRITICAL  
- **File:** All 10 files in `backend/app/api/`  
- **Function/Endpoint:** All endpoints  
- **Title:** No server-side role enforcement on any API endpoint

**Reproduction Steps:**
1. Log in as CASHIER user, receive token
2. Send `POST /api/v1/auth/users` with `{"organization_id": "...", "email": "hacker@test.com", "role": "SUPER_ADMIN", "password": "pass", "full_name": "Hacker"}`
3. Response: 201 Created — new SUPER_ADMIN user created by CASHIER

**Actual Behaviour:** Role shown in `currentUserRole` React state only; not enforced at server.

**Expected Behaviour:** `CASHIER` role should receive HTTP 403 for administrative endpoints.

**Business Impact:** Role escalation, unauthorized user creation, subscription manipulation, audit log access.

**Recommended Correction:** Implement `require_role()` dependency; apply to each endpoint based on minimum required role.

---

## HIGH Issues

---

### ISSUE-004
- **Issue ID:** ISSUE-004  
- **Module:** Authentication  
- **Severity:** HIGH  
- **File:** `backend/app/api/auth.py` (missing endpoint), `backend/app/services/auth_service.py`  
- **Title:** No session revocation — deactivated users retain valid tokens

**Reproduction Steps:**
1. Log in as User X — receive 7-day token
2. Admin deactivates User X: `PATCH /auth/users/{id}` with `status=INACTIVE`
3. User X sends any API request with the token
4. Backend does not check user status (token not verified at all currently)

**Actual Behaviour:** No `/auth/logout` endpoint. Token remains valid for 7 days after user deactivation.

**Expected Behaviour:** Deactivation should invalidate existing sessions; logout endpoint should blacklist token.

**Business Impact:** Terminated employees can continue accessing systems for up to 7 days.

**Recommended Correction:** Add token blacklist (Redis or DB table) checked on every request; add `POST /auth/logout`.

---

### ISSUE-005
- **Issue ID:** ISSUE-005  
- **Module:** SaaS / Subscription  
- **Severity:** HIGH  
- **File:** `backend/app/services/auth_service.py` — `get_or_create_subscription()`  
- **Field:** `saas_subscriptions.valid_until`  
- **Title:** Subscription expiry date never checked

**Actual Behaviour:** `valid_until` column stored but never read in business logic. Expired subscriptions continue operating.

**Expected Behaviour:** Operations should fail with clear error message when subscription is expired.

**Business Impact:** Revenue loss — customers can use the platform indefinitely without payment.

---

### ISSUE-006
- **Issue ID:** ISSUE-006  
- **Module:** Inventory / Concurrency  
- **Severity:** HIGH  
- **File:** `backend/app/services/pos_service.py` — `checkout_cart()`, `backend/app/services/ledger.py` — `get_stock_balance()`  
- **Title:** No pessimistic locking — concurrent checkouts can oversell stock

**Reproduction Steps:**
1. Product has 1 unit of sellable stock
2. Send two simultaneous `POST /pos/checkout` requests for 1 unit of same product
3. Both requests read `sellable = 1` before either has committed
4. Both pass the stock check; both insert SALE movements
5. Net stock = -1 (oversold)

**Actual Behaviour:** No `SELECT FOR UPDATE` or row-level lock prevents concurrent reads.

**Expected Behaviour:** Pessimistic locking or optimistic concurrency control should prevent overselling.

**Business Impact:** Inventory shrinkage, negative stock balances, customer disputes.

---

### ISSUE-007
- **Issue ID:** ISSUE-007  
- **Module:** SaaS / Store Quota  
- **Severity:** HIGH  
- **File:** `backend/app/services/auth_service.py` — no `max_stores` check  
- **Title:** `max_stores` quota not enforced on store creation

**Actual Behaviour:** `saas_subscriptions.max_stores` is stored and displayed but never checked when stores are created.

**Expected Behaviour:** `create_store()` should check active store count vs `sub.max_stores`.

**Business Impact:** Organizations can create unlimited stores regardless of their subscription tier.

---

### ISSUE-008
- **Issue ID:** ISSUE-008  
- **Module:** POS / Product Validation  
- **Severity:** HIGH  
- **File:** `backend/app/services/pos_service.py` — `checkout_cart()`  
- **Line:** ~177–181  
- **Title:** Inactive products can be sold at checkout

**Reproduction Steps:**
1. Set product status to `INACTIVE` via product update endpoint
2. Send `POST /pos/checkout` with that product's `product_id` (bypassing scanner, using direct API call)
3. Response: 201 Created — sale succeeds

**Actual Behaviour:** `checkout_cart()` checks `product.organization_id == org_id` but not `product.status`

**Expected Behaviour:** Inactive products should raise `ValueError` and return HTTP 400.

**Business Impact:** Deleted/discontinued products can be sold, causing inventory and pricing integrity issues.

---

## MEDIUM Issues

---

### ISSUE-009
- **Issue ID:** ISSUE-009  
- **Module:** Security / CORS  
- **Severity:** MEDIUM  
- **File:** `backend/app/main.py` lines 18–24  
- **Title:** Wildcard CORS with `allow_credentials=True`

**Actual Behaviour:** `allow_origins=["*"]` with `allow_credentials=True` — browsers will reject this combination per CORS spec.

**Expected Behaviour:** Restrict `allow_origins` to known frontend domain(s) in production.

---

### ISSUE-010
- **Issue ID:** ISSUE-010  
- **Module:** POS / Non-Repudiation  
- **Severity:** MEDIUM  
- **File:** `frontend/src/components/POSWorkspace.jsx` lines 65–66  
- **Title:** Cashier identity hardcoded — invoices always attributed to "Operator (Cashier 01)"

**Actual Behaviour:** `cashierName` is a hardcoded constant; not derived from logged-in user.

**Expected Behaviour:** `cashierName` should come from authenticated user's session / token.

**Business Impact:** Cannot audit individual cashier transactions; theft investigation impossible.

---

### ISSUE-011
- **Issue ID:** ISSUE-011  
- **Module:** Cryptography  
- **Severity:** MEDIUM  
- **File:** `backend/app/services/auth_service.py` lines 40–42  
- **Title:** Password salt entropy below NIST minimum (64-bit vs recommended 128-bit)

**Actual Behaviour:** `uuid.uuid4().hex[:16]` generates 64-bit salt.

**Expected Behaviour:** `secrets.token_hex(32)` for 256-bit salt.

---

### ISSUE-012
- **Issue ID:** ISSUE-012  
- **Module:** Admin / UI  
- **Severity:** MEDIUM  
- **File:** `frontend/src/components/AdminWorkspace.jsx`  
- **Title:** Admin workspace has no store management UI

**Actual Behaviour:** AdminWorkspace shows Users, Subscription, and Audit Logs tabs only. Stores cannot be created, edited, or deactivated from the Admin UI.

**Expected Behaviour:** A Stores tab with CRUD operations for branches.

---

### ISSUE-013
- **Issue ID:** ISSUE-013  
- **Module:** Admin / Subscription  
- **Severity:** MEDIUM  
- **File:** `backend/app/services/auth_service.py` — `create_user()`  
- **Title:** `max_skus` quota column does not exist in the database schema

**Actual Behaviour:** `saas_subscriptions` table has no `max_skus` column; SKU limits cannot be enforced.

**Expected Behaviour:** Each plan tier should define and enforce a maximum SKU count.

---

### ISSUE-014
- **Issue ID:** ISSUE-014  
- **Module:** Audit Logging  
- **Severity:** MEDIUM  
- **File:** All service files outside `auth_service.py`  
- **Title:** Operational events (POS sales, inventory movements, procurement, GRN) not logged to `platform_audit_logs`

**Actual Behaviour:** Only 5 auth event types are logged. No POS, inventory, or procurement audit trail.

**Expected Behaviour:** All significant business events should produce audit log entries for compliance.

---

### ISSUE-015
- **Issue ID:** ISSUE-015  
- **Module:** Authentication  
- **Severity:** MEDIUM  
- **File:** `backend/app/api/auth.py` — missing endpoint  
- **Title:** No password reset / forgot-password functionality

**Actual Behaviour:** No `POST /auth/reset-password` or `POST /auth/forgot-password` endpoint exists.

**Expected Behaviour:** Users who forget passwords cannot recover access without admin intervention.

---

## LOW Issues

---

### ISSUE-016
- **Issue ID:** ISSUE-016  
- **Module:** POS / Data Integrity  
- **Severity:** LOW  
- **File:** `backend/app/services/pos_service.py` lines 59–63  
- **Title:** Invoice number has 16-bit collision space (65,536 combinations per day)

**Actual Behaviour:** `INV-YYYYMMDD-{uuid4().hex[:4].upper()}` — 4 hex chars = 65,536 combinations/day.

**Expected Behaviour:** 8 hex chars (32-bit) or unique DB constraint on `invoice_number`.

---

### ISSUE-017
- **Issue ID:** ISSUE-017  
- **Module:** Admin / UI  
- **Severity:** LOW  
- **File:** `frontend/src/components/AdminWorkspace.jsx`  
- **Title:** Default password pre-filled in user creation modal ("Password@123")

**Actual Behaviour:** `newPassword` state initialized to `"Password@123"` — a guessable default.

**Expected Behaviour:** Password field should be empty; require admin to type a strong password.

---

### ISSUE-018
- **Issue ID:** ISSUE-018  
- **Module:** POS / Discounts  
- **Severity:** LOW  
- **File:** `frontend/src/components/POSWorkspace.jsx` — checkout handler  
- **Title:** `discount_amount` is always 0 at checkout — discount UI not implemented

**Actual Behaviour:** Backend supports `discount_amount` on Invoice; frontend always sends 0.

**Expected Behaviour:** Discount UI for authorized users (managers).

---

### ISSUE-019
- **Issue ID:** ISSUE-019  
- **Module:** POS / Printing  
- **Severity:** LOW  
- **File:** `frontend/src/components/POSWorkspace.jsx`  
- **Title:** Receipt printing uses `window.print()` — no thermal printer integration

**Actual Behaviour:** Browser print dialog opens. No POS thermal printer (ESC/POS protocol) support.

**Expected Behaviour:** For supermarket operations, thermal receipt printer integration via WebUSB or backend print service is required.

---

### ISSUE-020
- **Issue ID:** ISSUE-020  
- **Module:** Admin / Error Handling  
- **Severity:** LOW  
- **File:** `frontend/src/components/AdminWorkspace.jsx` — all data fetch handlers  
- **Title:** Backend errors silently logged to console; no user-facing error message in Admin UI

**Actual Behaviour:** `catch(err) { console.error(...) }` — no error shown in UI.

**Expected Behaviour:** `setStatusMessage({ type: 'error', text: ... })` to display inline error alerts.

---

## Issue Count by Severity and Module

| Module | CRITICAL | HIGH | MEDIUM | LOW |
|---|---|---|---|---|
| Authentication | 1 | 2 | 1 | 0 |
| Multi-Tenancy | 1 | 0 | 0 | 0 |
| RBAC | 1 | 0 | 0 | 0 |
| SaaS / Subscription | 0 | 2 | 1 | 0 |
| POS / Inventory | 0 | 2 | 0 | 2 |
| Admin / UI | 0 | 0 | 2 | 2 |
| Audit Logging | 0 | 0 | 1 | 0 |
| Cryptography | 0 | 0 | 1 | 0 |
| Security / CORS | 0 | 0 | 1 | 0 |
| **Total** | **3** | **6** | **7** | **4** |
