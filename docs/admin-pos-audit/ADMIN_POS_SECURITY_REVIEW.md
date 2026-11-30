# ADMIN–POS SECURITY REVIEW
## StockSignal Security Architecture Audit
**Audit Date:** 2026-11-29  
**Auditor:** Antigravity AI — Inspection-Only, No Code Modified  
**Classification:** CONFIDENTIAL — Internal Technical Audit  

---

## Security Findings Summary

| Issue ID | Severity | Category | Title |
|---|---|---|---|
| SEC-001 | CRITICAL | Multi-tenancy | No server-side org_id validation from token |
| SEC-002 | CRITICAL | Authentication | Hardcoded auth secret in source code |
| SEC-003 | CRITICAL | RBAC | No server-side role enforcement on any endpoint |
| SEC-004 | HIGH | Authentication | No session revocation / logout endpoint |
| SEC-005 | HIGH | Subscription | Subscription expiry never checked |
| SEC-006 | HIGH | Concurrency | No SELECT FOR UPDATE for stock balance reads |
| SEC-007 | HIGH | Store Quota | max_stores quota not enforced on store creation |
| SEC-008 | MEDIUM | CORS | Wildcard CORS allows all origins |
| SEC-009 | MEDIUM | Cashier Identity | Cashier name hardcoded in POS UI |
| SEC-010 | MEDIUM | Password | Salt entropy below NIST recommendation |
| SEC-011 | MEDIUM | Audit Coverage | Most operational events not audit-logged |
| SEC-012 | LOW | Invoice Numbers | Low uniqueness entropy on invoice suffix |

---

## Detailed Findings

---

### SEC-001 — CRITICAL: No Server-Side Organization Isolation Validation

**Category:** Multi-Tenant Data Isolation  
**File:** All API routers (`auth.py`, `pos.py`, `inventory.py`, `products.py`, `returns.py`, `procurement.py`, `grn.py`, `stock_counts.py`, `decision_support.py`)  
**Function/Endpoint:** Every endpoint that accepts `organization_id`

**Description:**  
Every API endpoint receives `organization_id` from the HTTP request (query parameter or request body). This value is used directly to scope database queries. The backend **does not verify** that the authenticated user (identified by their session token) belongs to the organization they are querying.

**Reproduction Steps:**
1. Register as User A in Organization A (`org_A_uuid`)
2. Log in as User A → receive token with payload `{"oid": "org_A_uuid", ...}`
3. Send: `GET /api/v1/auth/users?organization_id=org_B_uuid` (Org B's UUID, obtained by guessing or social engineering)
4. Backend executes: `SELECT * FROM users WHERE organization_id = 'org_B_uuid'`
5. Response contains all of Org B's users, roles, emails — **complete data breach**

**Affected Data:**
- User roster (email, role, store assignment, status)
- SaaS subscription details
- Platform audit logs
- Product catalogue
- Inventory balances and movements
- POS invoices and transaction history
- Procurement and GRN records
- Return order history

**Actual Behaviour:** Organization A's users can read and modify Organization B's data by supplying Org B's UUID in any request.

**Expected Behaviour:** `organization_id` must be derived from the authenticated session token and cross-validated on every request. Client-supplied `organization_id` must be rejected or verified against the token-embedded org.

**Business Impact:** Complete multi-tenant data isolation failure. This is a SaaS-critical vulnerability. Retail competitors could read each other's pricing, inventory, and customer data.

**Recommended Correction:**
1. Implement `get_current_user(token: str = Depends(oauth2_scheme))` — verify HMAC signature, check expiry, extract `org_id` and `role` from token payload
2. Use `current_user.organization_id` for all data queries; reject requests where client `org_id ≠ token org_id`
3. Apply `Depends(get_current_user)` to every sensitive router endpoint

---

### SEC-002 — CRITICAL: Hardcoded Authentication Secret

**Category:** Secret Management  
**File:** `backend/app/services/auth_service.py` line 35  
**Code:** `AUTH_SECRET = "stocksignal-secure-auth-secret-key-2026"`

**Description:**  
The HMAC-SHA256 signing key for all session tokens is hardcoded as a string literal in the source file. If the source code is ever committed to a public repository, shared in a screenshot, or leaked through any channel, an attacker can forge valid session tokens for any user, any organization, any role.

**Reproduction:** Read `auth_service.py`; copy the secret; use Python to construct a valid token:
```python
import hmac, hashlib, json, base64, uuid
# Using the exposed secret to forge a SUPER_ADMIN token
```

**Business Impact:** Complete authentication bypass. An attacker can mint tokens granting `SUPER_ADMIN` access to any organization.

**Recommended Correction:**
```python
import os
AUTH_SECRET = os.environ.get("AUTH_SECRET")
if not AUTH_SECRET:
    raise RuntimeError("AUTH_SECRET environment variable is required")
```
Rotate the secret immediately after the fix.

---

### SEC-003 — CRITICAL: No Server-Side RBAC on Any Endpoint

**Category:** Authorization  
**File:** All 10 routers in `backend/app/api/`  
**Endpoint:** All endpoints

**Description:**  
No FastAPI endpoint uses a role-checking dependency. Any authenticated user (even `CASHIER`) can call administrative endpoints directly via HTTP:

| Endpoint | CASHIER Should Access? | Currently Can? |
|---|---|---|
| `POST /auth/users` | No | Yes |
| `PATCH /auth/users/{id}` | No | Yes |
| `GET /auth/audit-logs` | No | Yes |
| `PATCH /auth/subscription` | No | Yes |
| `POST /inventory/movements` | No | Yes |
| `POST /procurement/purchase-orders` | No | Yes |

**Business Impact:** Role escalation, privilege abuse, unauthorized data access. A rogue cashier can create admin accounts, modify subscriptions, or post arbitrary inventory movements.

**Recommended Correction:**
```python
# Example dependency
def require_role(*roles: str):
    def checker(current_user: User = Depends(get_current_user)):
        if current_user.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return current_user
    return checker

# Applied to endpoint
@router.post("/users", dependencies=[Depends(require_role("RETAILER_ADMIN", "SUPER_ADMIN"))])
def create_user(...):
```

---

### SEC-004 — HIGH: No Session Revocation / Token Blacklist

**Category:** Authentication Lifecycle  
**File:** `backend/app/api/auth.py` — no `/logout` endpoint exists  
**File:** `backend/app/services/auth_service.py` — no token revocation logic

**Description:**  
When a user is deactivated (status = `INACTIVE`), their existing HMAC token remains cryptographically valid for its full 7-day lifespan. The backend has no way to invalidate issued tokens without changing `AUTH_SECRET` (which would invalidate all tokens for all users).

**Actual Behaviour:** `PATCH /auth/users/{id}` sets status to `INACTIVE` in the database but the user's token continues to authenticate requests.

**Expected Behaviour:** Token revocation should trigger on deactivation, termination, or explicit logout.

**Recommended Correction:** Options include:
1. Short-lived tokens (15–60 min) with refresh tokens
2. Redis-backed token blacklist checked on every request
3. Database-backed token store with revocation flag

---

### SEC-005 — HIGH: Subscription Expiry Never Checked

**Category:** Business Logic / SaaS Quota  
**File:** `backend/app/services/auth_service.py` — `get_or_create_subscription()`  
**Field:** `saas_subscriptions.valid_until`

**Description:**  
The `valid_until` column is populated when a subscription is created (`NOW() + 365 days`) and can be updated via API. However, **no code path checks this date** before allowing operations. Expired subscriptions continue to function indefinitely.

**Recommended Correction:**
```python
if sub.valid_until and sub.valid_until < datetime.now(timezone.utc):
    raise ValueError("Subscription expired. Please renew to continue.")
```

---

### SEC-006 — HIGH: No Pessimistic Locking for Stock Balance Reads

**Category:** Concurrency / Race Condition  
**File:** `backend/app/services/ledger.py` — `get_stock_balance()`  
**File:** `backend/app/services/pos_service.py` — `checkout_cart()`

**Description:**  
The stock balance check in `checkout_cart()` reads the current sellable balance and then proceeds to insert a SALE movement. Under concurrent load, two checkout requests for the same SKU could both read "1 unit available" before either deducts, causing both to succeed — resulting in -1 net stock (oversold).

The PostgreSQL trigger `trg_check_postings_rows` only validates that posting deltas match the movement header delta. It does NOT enforce non-negative stock balance at the database level.

**Recommended Correction:** Use `SELECT ... FOR UPDATE` on the product's inventory state within the checkout transaction:
```sql
SELECT SUM(quantity_delta) FROM inventory_movement_postings 
  JOIN inventory_movements ON ...
  WHERE ... FOR UPDATE
```

---

### SEC-007 — HIGH: Max Stores Quota Not Enforced

**Category:** SaaS Quota  
**File:** `backend/app/api/decision_support.py` — no store creation endpoint in Admin  
**Note:** Stores appear to be pre-seeded or created outside the Admin UI

**Description:**  
`saas_subscriptions.max_stores` is stored and displayed but no code checks it when creating a new store. An organization on a STARTER plan could create unlimited stores.

---

### SEC-008 — MEDIUM: Wildcard CORS Configuration

**Category:** Web Security  
**File:** `backend/app/main.py` lines 18–24

**Code:**
```python
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, ...)
```

**Description:**  
`allow_origins=["*"]` with `allow_credentials=True` is an invalid combination per the CORS specification (browsers reject it). However, it represents a broad configuration that should be locked to the specific frontend domain in production.

**Recommended Correction:**
```python
allow_origins=["https://your-frontend.example.com"]
```

---

### SEC-009 — MEDIUM: Cashier Identity Hardcoded in POS

**Category:** Data Integrity / Non-Repudiation  
**File:** `frontend/src/components/POSWorkspace.jsx` lines 65–66

**Code:**
```javascript
const registerCode = "REG-01-EXPRESS";
const cashierName = "Operator (Cashier 01)";
```

**Description:**  
Every POS receipt is attributed to "Operator (Cashier 01)" regardless of who is actually logged in. This breaks non-repudiation for transaction disputes and theft investigation.

**Recommended Correction:** Populate `cashierName` from the authenticated user's session token payload.

---

### SEC-010 — MEDIUM: Password Salt Below NIST Minimum

**Category:** Cryptography  
**File:** `backend/app/services/auth_service.py` lines 40–42

**Description:**  
Salt is generated as `uuid.uuid4().hex[:16]` — only 16 hex characters = 8 bytes = 64-bit entropy.  
NIST SP 800-132 recommends a minimum salt of 128 bits (16 bytes).

**Recommended Correction:** Use `secrets.token_hex(32)` (256-bit) for salt generation.

---

### SEC-011 — MEDIUM: Insufficient Audit Coverage

**Category:** Audit / Compliance  
**Description:**  
Only 5 event types are logged to `platform_audit_logs`. Major operational events including inventory movements, POS sales, product changes, procurement, GRN receiving, and stock count adjustments produce no audit trail.

**Missing Events (Not Logged):**
- Product create/update/deactivate
- Inventory movement creation (all types)
- POS checkout (invoice created, amount)
- Procurement PO approval/cancellation
- GRN receipt
- Stock count session open/close/adjust
- Returns processed

---

### SEC-012 — LOW: Invoice Number Collision Risk

**Category:** Data Integrity  
**File:** `backend/app/services/pos_service.py` lines 59–63

**Description:**  
Invoice suffix is 4 hex characters from UUID4 = 16 bits = 65,536 possibilities per day. With high transaction volume (e.g., >1,000 transactions/day), collision probability reaches ~1% (birthday paradox). No UNIQUE constraint on `invoice_number` verified.

**Recommended Correction:** Use 8 hex characters (32-bit, ~4 billion combinations) or add a DB unique constraint.

---

## Security Posture Summary

| Domain | Rating | Key Issue |
|---|---|---|
| Password security | ✅ Good | PBKDF2-HMAC-SHA256, 100K iterations |
| Token signing | ⚠️ Medium | HMAC-SHA256 but hardcoded secret |
| Token verification | ❌ Critical | Not enforced on any API request |
| Multi-tenant isolation | ❌ Critical | org_id trusted from client, not token |
| Role-based access | ❌ Critical | No server-side enforcement |
| Session management | ⚠️ High | No revocation on deactivation |
| Quota enforcement | ⚠️ High | Partial (users ✓, stores/expiry ✗) |
| Audit logging | ⚠️ Medium | Auth events only, missing operational logs |
| Cryptography | ✅ Good | Standard algorithms, no custom crypto |
| Payment security | ⚠️ N/A | No real payment gateway — recording only |
