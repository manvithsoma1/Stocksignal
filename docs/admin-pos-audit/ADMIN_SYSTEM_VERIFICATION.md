# ADMIN SYSTEM VERIFICATION
## StockSignal Administration System — Technical Audit
**Audit Date:** 2026-11-29  
**Auditor:** Antigravity AI — Inspection-Only, No Code Modified  
**Scope:** Backend API + Service Layer + Database Schema + Frontend UI  

---

## 1. Admin Dashboard

**Status: PARTIALLY WORKING**

### What Works
- `AdminWorkspace.jsx` renders three tabs: **Users**, **Subscription**, **Audit Logs**
- All three tabs make real API calls to the backend:
  - `GET /api/v1/auth/users?organization_id=...`
  - `GET /api/v1/auth/subscription?organization_id=...`
  - `GET /api/v1/auth/audit-logs?organization_id=...`
- Data loads from live PostgreSQL; no mock data present in these tabs
- Refresh button re-fetches all three data sources via `Promise.all`

### What Is Missing / Partially Working
| Feature | Status | Notes |
|---|---|---|
| Dashboard KPI summary panel | NOT IMPLEMENTED | No org-level metrics card; users see raw table only |
| Organization information display | PARTIALLY WORKING | `organization_id` is passed as a prop from App.jsx; no org profile panel |
| Store/branch management | NOT IMPLEMENTED in Admin UI | Stores are managed through `decision-support/stores` endpoint, not in AdminWorkspace |
| Invite by email (email delivery) | NOT IMPLEMENTED | User is created with password inline — no email invitation system |
| User activation/deactivation toggle | VERIFIED WORKING | PATCH `/auth/users/{user_id}` with `status=INACTIVE` works |
| Role assignment dropdown | VERIFIED WORKING | 4 roles supported: CASHIER, STORE_MANAGER, RETAILER_ADMIN, SUPER_ADMIN |
| Subscription quota display | VERIFIED WORKING | Plan name, max_stores, max_users shown in UI |
| Subscription editing modal | VERIFIED WORKING | PATCH `/auth/subscription` persists plan/quota changes |
| Security audit log table | VERIFIED WORKING | Sorted by `created_at DESC`, limited to 100, paged display |
| Error state handling | PARTIALLY WORKING | `try/catch` present but only logs to console; no user-visible error state displayed |
| Loading skeleton states | NOT IMPLEMENTED | Simple boolean `loading` flag; no skeleton UI |

---

## 2. Authentication & Session Security

**Status: VERIFIED WORKING (with one notable risk)**

### Password Hashing
- **Algorithm:** PBKDF2-HMAC-SHA256
- **Iterations:** 100,000 ✓ (meets NIST SP 800-132 minimum of 1,000, recommended 100,000+)
- **Salt:** 16-character hex from `uuid.uuid4().hex[:16]` — **8 bytes = 64-bit entropy**
- **Storage format:** `salt:dk_hex` as VARCHAR(255)
- **Timing-safe comparison:** `hmac.compare_digest()` ✓

> **Risk (MEDIUM):** Salt is 64-bit (8 bytes). NIST recommends ≥128 bits (16 bytes). Current implementation uses `uuid4().hex[:16]` which only provides 64 bits. Not exploitable in practice but technically below standard.

### Token Generation
- **Type:** Custom HMAC-SHA256, NOT JWT
- **Format:** `base64url(payload).hmac_hex`
- **Payload fields:** `uid` (user UUID), `oid` (org UUID), `rol` (role string), `exp` (Unix timestamp)
- **Secret:** `AUTH_SECRET = "stocksignal-secure-auth-secret-key-2026"` — **hardcoded plaintext**
- **Expiry:** 7 days from issuance
- **Token verification:** Available in `create_access_token()` / `auth_service`

> **Risk (CRITICAL):** `AUTH_SECRET` is hardcoded in `auth_service.py` line 35. If the source code is leaked (GitHub, etc.), all tokens can be forged. Must be loaded from environment variable.

### Login Validation
- Empty/wrong password: raises `ValueError("Invalid email or password")` → HTTP 401 ✓
- Inactive account: raises `ValueError(f"User account is {user.status}")` → HTTP 401 ✓
- Failed login logged to `platform_audit_logs` with action `AUTH_FAILED` ✓
- Successful login logged with action `AUTH_LOGIN` ✓

### Token Revocation / Logout
- **NOT IMPLEMENTED.** There is no `/auth/logout` endpoint.
- Tokens cannot be revoked server-side. A deactivated user's existing token remains valid until its 7-day expiry.
- No token blacklist / session store.

> **Risk (HIGH):** Deactivating a user does not invalidate their session token. A deactivated user can continue making API requests for up to 7 days using their token.

### Password Reset
- **NOT IMPLEMENTED.** No `/auth/reset-password` or `/auth/forgot-password` endpoint exists.

### API Token Verification Per Request
- **CRITICAL FINDING:** No `get_current_user` dependency is applied to any FastAPI router.
- All API endpoints accept `organization_id` from query parameters or request body, supplied by the **client**.
- The token from login is returned to the frontend but **is never verified on subsequent API calls** at the router level.
- The `Bearer` token is not read by any `Depends(...)` guard on any endpoint.

> **Risk (CRITICAL):** Any authenticated user can send requests to any endpoint using any `organization_id`. The API does not verify that the requesting user belongs to the organization they are querying. This is a **multi-tenant data isolation vulnerability**. See Section 4 for full analysis.

### Session Handling After Browser Refresh
- Frontend stores role in React `useState` only — not in `localStorage`/`sessionStorage`/cookies.
- After browser refresh, role reverts to default `STORE_MANAGER` (App.jsx line 38).
- Access token is not stored client-side either (no `localStorage` write found in source).
- **Practical effect:** The app is essentially stateless at the UI level; role-switching is a demo feature only.

---

## 3. Role-Based Access Control

**Status: PARTIALLY WORKING (service-layer only; NO server-side API enforcement)**

### Defined Roles
| Role | Description |
|---|---|
| `CASHIER` | POS operators, barcode scanning, checkout |
| `STORE_MANAGER` | Store-level operations, GRN, procurement approval |
| `RETAILER_ADMIN` | Organization-level admin, user management |
| `SUPER_ADMIN` | Platform-level (all organizations) |

### Permission Matrix (Intended)

| Operation | CASHIER | STORE_MANAGER | RETAILER_ADMIN | SUPER_ADMIN |
|---|---|---|---|---|
| POS checkout | ✓ | ✓ | ✓ | ✓ |
| View products | ✓ | ✓ | ✓ | ✓ |
| Create products | ✗ | ✓ | ✓ | ✓ |
| Manage inventory movements | ✗ | ✓ | ✓ | ✓ |
| Create purchase orders | ✗ | ✓ | ✓ | ✓ |
| Receive GRN | ✗ | ✓ | ✓ | ✓ |
| Manage users | ✗ | ✗ | ✓ | ✓ |
| Update subscription | ✗ | ✗ | ✓ | ✓ |
| View audit logs | ✗ | ✗ | ✓ | ✓ |
| Cross-org access | ✗ | ✗ | ✗ | ✓ |

### Actual Server-Side Enforcement

> **CRITICAL FINDING:** None of the API routers implement role-based access control middleware. No endpoint uses `Depends(get_current_user)` or any role-checking function.

A `CASHIER` can send an HTTP POST to `POST /api/v1/auth/users` and **create new users** if they know the endpoint. A `CASHIER` can PATCH subscriptions, delete movements (via reversal), and access audit logs. The role matrix above is **enforced only in the frontend UI** — not on the server.

**Frontend enforcement:** `App.jsx` uses `currentUserRole` state to show/hide tabs. This can be bypassed by:
1. Modifying React state in browser dev tools
2. Sending direct HTTP requests to the backend

---

## 4. Multi-Tenant Security

**Status: PARTIALLY WORKING**

### Organization Isolation — Data Layer
All queries scope by `organization_id`. Examples:
```python
# auth_service.py — list_users
stmt = select(User).where(User.organization_id == org_id)

# pos_service.py — validate_cart
product = select(Product).where(Product.organization_id == org_id, Product.id == item.product_id)

# ledger.py — get_stock_balance
.where(InventoryMovement.organization_id == organization_id, ...)
```

The **data layer is correctly scoped** — queries always filter by `organization_id`.

### Critical Gap: `organization_id` Trusted from Client

> **CRITICAL FINDING:** Every API endpoint receives `organization_id` from the HTTP request (query param or body) and uses it **without verifying that the authenticated user belongs to that organization**.

**Attack scenario:**
1. User from Organization A logs in → receives token with `oid = org_A_uuid`
2. User sends `GET /api/v1/auth/users?organization_id=org_B_uuid` (Org B's UUID)
3. Backend queries `User WHERE organization_id = org_B_uuid`
4. Response contains **Org B's user roster** — full data breach

This applies to **every endpoint in the system**: products, inventory, POS invoices, procurement, GRN, returns, audit logs, etc.

### Composite Foreign Keys & Indexes (Good)
- `users`: `uq_users_org_email(organization_id, email)` — prevents email collision across orgs ✓
- `users`: FK `(organization_id, store_id)` → `stores(organization_id, id)` — prevents cross-org store assignment ✓
- `saas_subscriptions`: `uq_saas_subscriptions_org_id(organization_id, id)` ✓
- `platform_audit_logs`: no UPDATE/DELETE endpoint exists — append-only by design ✓

### Store Isolation
- `Store` model scoped by `organization_id`
- `StoreProduct`, `Batch`, `InventoryMovement` all have `organization_id` column and are queried with it
- Cross-store data access requires knowing `store_id` + `organization_id` — both must match

### Audit Log Protection
- No `DELETE` or `UPDATE` endpoint exists for `platform_audit_logs`
- Only `GET /api/v1/auth/audit-logs` with org scoping
- **Effectively immutable** at API level ✓

---

## 5. Store and Employee Administration

**Status: PARTIALLY WORKING**

### What Works (Service Layer)
| Operation | Service | API | Frontend |
|---|---|---|---|
| Create user | ✓ | ✓ | ✓ |
| List users by org | ✓ | ✓ | ✓ |
| Update user role | ✓ | ✓ | ✓ |
| Activate/deactivate user | ✓ | ✓ | ✓ |
| Assign user to store | ✓ | ✓ | ✓ |
| Duplicate email prevention | ✓ | ✓ | N/A |
| Subscription user quota | ✓ | ✓ | N/A |

### What Is Missing
| Operation | Status |
|---|---|
| Create store via Admin UI | NOT IMPLEMENTED — no store creation in AdminWorkspace |
| Edit store details | NOT IMPLEMENTED in Admin UI |
| Deactivate store | NOT IMPLEMENTED |
| List stores for org | Available via `/decision-support/stores` only |
| Assign manager to store | Partial — user.store_id can be set via PATCH users endpoint |
| Prevent role escalation | NOT ENFORCED server-side |

---

## 6. Subscription and SaaS Quota Management

**Status: PARTIALLY WORKING**

### Plans in System
Default subscription is `GROWTH` with:
- `max_stores = 5`
- `max_users = 25`
- `valid_until = NOW() + 365 days`

**Note:** `STARTER` and `ENTERPRISE` are not enforced as separate plan templates. Plan name is a free string; quota limits are set manually.

### What Is Enforced
| Check | Location | Status |
|---|---|---|
| Max users per org | `auth_service.create_user()` | ✓ ENFORCED |
| Active-only user count | Counts only `status == 'ACTIVE'` users | ✓ Correct |
| Subscription expiry check | NOT checked | ✗ NOT ENFORCED |
| Max stores per org | NOT checked on store creation | ✗ NOT ENFORCED |
| AI forecasting entitlement | NOT checked | ✗ NOT ENFORCED |
| SKU count limit (`max_skus`) | Column does not exist in schema | ✗ NOT IMPLEMENTED |

> **Risk (HIGH):** `valid_until` date is stored but **never checked**. An expired subscription continues to work indefinitely. Store quota (`max_stores`) is stored but never enforced when creating stores.

---

## 7. Audit Logging

**Status: PARTIALLY WORKING**

### Logged Events
| Event | Action String | Logged |
|---|---|---|
| Login success | `AUTH_LOGIN` | ✓ |
| Login failure | `AUTH_FAILED` | ✓ |
| User created | `USER_CREATED` | ✓ |
| User updated | `USER_UPDATED` | ✓ |
| Subscription updated | `SUBSCRIPTION_UPDATED` | ✓ |

### Not Logged
| Event | Status |
|---|---|
| Product creation | ✗ NOT LOGGED |
| Inventory movements | ✗ NOT LOGGED (ledger records movements but not in `platform_audit_logs`) |
| Purchase order creation | ✗ NOT LOGGED |
| GRN received | ✗ NOT LOGGED |
| Returns processed | ✗ NOT LOGGED |
| Store creation | ✗ NOT LOGGED |
| Stock count adjustments | ✗ NOT LOGGED |

### Audit Record Fields
Each log contains: `organization_id`, `actor_id`, `actor_name`, `action`, `resource`, `details`, `ip_address`, `created_at`

### Audit Record Protection
- No `DELETE /auth/audit-logs` endpoint exists ✓
- No `UPDATE /auth/audit-logs` endpoint exists ✓
- Append-only by design ✓
- But: **any user knowing a valid `organization_id` can read audit logs** (no role check on `GET /auth/audit-logs`)
