# 100 Adversarial & Edge-Case Test Cases (System Stress Suite)

This suite enumerates 100 high-risk failure scenarios designed to break multi-tenant isolation, RBAC, authentication, ledger atomicity, stock math, API contracts, and frontend resilience. Every test case includes the attack/edge-case vector and the **required safe behavior**.

---

## 1. Multi-Tenant Isolation & IDOR Attacks (TC-001 to TC-020)

| ID | Test Case | Attack / Failure Vector | Expected Safe Behavior |
|---|---|---|---|
| **TC-001** | Cross-tenant product GET | User A requests `GET /api/v1/products/{tenant_b_product_id}/` | `404 Not Found` (queryset scoped before object lookup) |
| **TC-002** | Cross-tenant product PATCH/DELETE | User A sends `PATCH` or `DELETE` to Tenant B's product UUID | `404 Not Found`; Tenant B product unchanged |
| **TC-003** | Cross-tenant warehouse read | User A queries `GET /api/v1/warehouses/{tenant_b_wh_id}/` | `404 Not Found` |
| **TC-004** | Cross-tenant supplier read/edit | User A updates Tenant B's supplier | `404 Not Found` |
| **TC-005** | FK injection on movement (product) | Tenant A user creates `PURCHASE_IN` using `product=tenant_b_product` and `to_warehouse=tenant_a_wh` | `400 Bad Request` / `404` at serializer & service layer; no movement created |
| **TC-006** | FK injection on movement (warehouse) | Tenant A user creates `PURCHASE_IN` using `product=tenant_a_product` and `to_warehouse=tenant_b_wh` | `400 Bad Request` / `404`; Tenant B warehouse stock untouched |
| **TC-007** | FK injection on transfer (cross-tenant destination) | Tenant A user sends `TRANSFER` from `tenant_a_wh` to `tenant_b_wh` | `400 Bad Request` / `404`; atomic rejection |
| **TC-008** | FK injection on `PURCHASE_IN` (supplier) | Tenant A user links `supplier=tenant_b_supplier` | `400 Bad Request` / `404`; rejected by tenant-scoped queryset field |
| **TC-009** | Filter-based tenant leak | User A sends `GET /api/v1/products/?tenant={tenant_b_id}` | Ignored or `403`; only Tenant A products returned |
| **TC-010** | Nested filter leak on movements | User A sends `GET /api/v1/stock-movements/?to_warehouse={tenant_b_wh_id}` | Returns `0` results (or `400` invalid choice); never leaks Tenant B data |
| **TC-011** | Cross-tenant user management | Tenant A Admin calls `PATCH /api/v1/users/{tenant_b_user_id}/` | `404 Not Found` |
| **TC-012** | Cross-tenant user deactivation | Tenant A Admin tries to deactivate Tenant B's Admin | `404 Not Found`; Tenant B Admin remains active |
| **TC-013** | Cross-tenant report leakage | Tenant A Manager calls all 4 `/reports/*` endpoints while Tenant B has stock/movements | Reports reflect exclusively Tenant A numbers |
| **TC-014** | Cross-tenant audit log read | Tenant A Admin reads `/api/v1/audit-logs/` | Contains zero entries from Tenant B |
| **TC-015** | SKU uniqueness collision across tenants | Tenant A creates SKU `LAPTOP-01`; Tenant B also creates SKU `LAPTOP-01` | Both succeed (`201 Created`); unique constraint is `(tenant, sku)` |
| **TC-016** | SKU uniqueness collision within same tenant | Tenant A creates two products with SKU `LAPTOP-01` (or case variant `laptop-01`) | `400 Bad Request` with clear validation error |
| **TC-017** | Cross-tenant `tenant_id` override in POST body | Tenant A user submits `{"tenant": "<tenant_b_id>", ...}` on product creation | Payload `tenant` ignored/rejected; object always bound to `request.user.tenant` |
| **TC-018** | Invite token cross-tenant hijack | User already belonging to Tenant A attempts to accept invite token issued by Tenant B | Rejected or handled cleanly without switching Tenant A user's existing tenant silently |
| **TC-019** | Warehouse stock endpoint IDOR | Tenant A user requests `GET /api/v1/warehouses/{tenant_b_wh_id}/stock/` | `404 Not Found` |
| **TC-020** | Forged JWT `tenant_id` claim | Attacker modifies `tenant_id` in JWT payload and signs with wrong key / `alg=none` | `401 Unauthorized`; tenant always resolved from verified `user.tenant` in DB |

---

## 2. Authentication, JWT & Invite Token Security (TC-021 to TC-035)

| ID | Test Case | Attack / Failure Vector | Expected Safe Behavior |
|---|---|---|---|
| **TC-021** | Expired access token | Client sends request with expired JWT access token | `401 Unauthorized` with standard JSON error |
| **TC-022** | Tampered JWT signature | Client alters `role` or `user_id` in JWT payload | `401 Unauthorized` |
| **TC-023** | Refresh token replay after rotation | Client reuses an already-rotated refresh token | `401 Unauthorized` (token blacklisted/invalidated) |
| **TC-024** | Access token passed as refresh token | Client posts access token to `/api/v1/auth/token/refresh/` | `401 Unauthorized` |
| **TC-025** | Deactivated user with still-valid JWT | Admin deactivates Staff user; Staff immediately uses existing unexpired access token | `401 Unauthorized` / `403 Forbidden` (auth checks `user.is_active`) |
| **TC-026** | Deactivated tenant access | Tenant marked inactive; its Admin sends authenticated API request | `403 Forbidden` / `401 Unauthorized` |
| **TC-027** | Login brute-force rate limiting | Attacker sends rapid failed `POST /api/v1/auth/login/` requests | `429 Too Many Requests` triggered by DRF throttle |
| **TC-028** | Signup / invite endpoint throttling | Attacker floods `/api/v1/auth/signup/` or `/api/v1/auth/invites/accept/` | `429 Too Many Requests` |
| **TC-029** | Invite token reuse | Invited user accepts invite twice with the same token | Second attempt fails with `400`/`410` (single-use token) |
| **TC-030** | Expired invite token | User accepts invite after expiration timestamp | `400 Bad Request` ("Invite token has expired") |
| **TC-031** | Invalid / random invite token | Attacker guesses random invite token string | `400`/`404` generic invalid token error (no timing/existence leak) |
| **TC-032** | Case-insensitive duplicate email signup | Signup with `Admin@Acme.com` when `admin@acme.com` already exists | `400 Bad Request` (normalized lowercase email uniqueness) |
| **TC-033** | Rollback on failed company signup | Company signup fails user password validation after tenant row is prepared | `transaction.atomic()` rolls back Tenant row too—no orphan company |
| **TC-034** | Weak password on signup or invite accept | User submits `"1234"` as password | `400 Bad Request` via Django password validators |
| **TC-035** | Logout refresh token blacklisting | User logs out (submitting refresh token), then tries refreshing with it | `401 Unauthorized` |

---

## 3. RBAC & Privilege Escalation (TC-036 to TC-050)

| ID | Test Case | Attack / Failure Vector | Expected Safe Behavior |
|---|---|---|---|
| **TC-036** | Staff creates a product | Staff sends `POST /api/v1/products/` | `403 Forbidden` |
| **TC-037** | Staff edits or deletes a product | Staff sends `PATCH`/`DELETE /api/v1/products/{id}/` | `403 Forbidden` |
| **TC-038** | Staff creates/edits a warehouse | Staff sends `POST`/`PATCH /api/v1/warehouses/` | `403 Forbidden` |
| **TC-039** | Staff creates/edits a supplier | Staff sends `POST`/`PATCH /api/v1/suppliers/` | `403 Forbidden` |
| **TC-040** | Staff views management reports | Staff calls `/api/v1/reports/valuation/` or `/reports/low-stock/` | `403 Forbidden` (Staff can only read products & record stock in/out) |
| **TC-041** | Staff performs `ADJUSTMENT` or `TRANSFER` | Staff attempts `ADJUSTMENT` or `TRANSFER` movement (if restricted to stock in/out) | `403 Forbidden` (Staff limited to `PURCHASE_IN`, `SALE_OUT`, `RETURN`, or `IN`/`OUT`) |
| **TC-042** | Staff invites a user or views user list | Staff calls `GET /api/v1/users/` or `POST /api/v1/users/invite/` | `403 Forbidden` |
| **TC-043** | Manager invites users or changes roles | Manager calls `POST /api/v1/users/invite/` or `PATCH /api/v1/users/{id}/` | `403 Forbidden` (Admin only) |
| **TC-044** | Manager deactivates an Admin | Manager sends `PATCH /api/v1/users/{admin_id}/` with `is_active: false` | `403 Forbidden` |
| **TC-045** | Manager modifies tenant settings | Manager toggles `allow_negative_stock` via `PATCH /api/v1/tenant/settings/` | `403 Forbidden` (Admin only) |
| **TC-046** | Self-role escalation via profile endpoint | Staff/Manager sends `{"role": "ADMIN"}` to `PATCH /api/v1/auth/me/` | Ignored or `400`/`403`; role remains unchanged |
| **TC-047** | Last Admin self-demotion / deactivation | Only active Admin in tenant tries to set own role to `STAFF` or `is_active=false` | `400 Bad Request` ("Cannot demote or deactivate the last active Admin") |
| **TC-048** | Admin reads audit logs vs Manager/Staff | Staff tries `GET /api/v1/audit-logs/` | `403 Forbidden` |
| **TC-049** | Role change takes effect immediately | Admin demotes Manager to Staff; demoted user immediately calls `POST /api/v1/products/` | `403 Forbidden` (permission checks live DB `user.role`, not stale JWT claim) |
| **TC-050** | Invite role injection | Manager/Staff sends `role=ADMIN` in an invite payload or invite acceptance payload | `403 Forbidden` on invite creation; `role` ignored on accept |

---

## 4. Stock Movement Ledger, Atomicity & Concurrency (TC-051 to TC-070)

| ID | Test Case | Attack / Failure Vector | Expected Safe Behavior |
|---|---|---|---|
| **TC-051** | Direct edit of `StockMovement` | User sends `PUT`/`PATCH /api/v1/stock-movements/{id}/` | `405 Method Not Allowed` (immutable ledger) |
| **TC-052** | Direct delete of `StockMovement` | User sends `DELETE /api/v1/stock-movements/{id}/` | `405 Method Not Allowed` |
| **TC-053** | Direct edit of `StockLevel` | User tries to mutate stock quantity directly via any API | No writable endpoint exists for `StockLevel` |
| **TC-054** | Concurrent `SALE_OUT` race condition | Stock = 10; 2 concurrent requests each sell 8 units | `select_for_update()` serializes rows: 1 succeeds (`201`), 1 fails (`400` insufficient stock); final stock = 2 |
| **TC-055** | Concurrent `TRANSFER` race condition | Stock = 10 in WH-A; 2 concurrent transfers of 7 units from WH-A to WH-B/WH-C | Only 1 succeeds; WH-A = 3; no negative stock |
| **TC-056** | Concurrent `TRANSFER` deadlock (A→B & B→A) | Thread 1 transfers A→B while Thread 2 simultaneously transfers B→A for same product | Deterministic lock ordering by `(product_id, warehouse_id)` prevents DB deadlock |
| **TC-057** | Transfer mid-flight failure rollback | Simulated DB/validation failure after source deduction and before destination credit | Entire transaction rolls back; source stock unchanged; zero partial movements |
| **TC-058** | Self-transfer (`from_warehouse == to_warehouse`) | User submits `TRANSFER` with identical `from_warehouse` and `to_warehouse` | `400 Bad Request` ("Source and destination warehouses must differ") |
| **TC-059** | Zero or negative quantity on `PURCHASE_IN`/`SALE_OUT`/`TRANSFER` | User sends `quantity: 0` or `quantity: -5` | `400 Bad Request` (quantities must be strictly positive; `ADJUSTMENT` uses explicit direction or signed delta) |
| **TC-060** | `PURCHASE_IN` missing `to_warehouse` | User sends `PURCHASE_IN` with `to_warehouse: null` | `400 Bad Request` |
| **TC-061** | `PURCHASE_IN` with `from_warehouse` populated | User sends `PURCHASE_IN` with both `from_warehouse` and `to_warehouse` | `400 Bad Request` (`from_warehouse` must be null for `PURCHASE_IN`) |
| **TC-062** | `SALE_OUT` missing `from_warehouse` or passing `to_warehouse` | User sends `SALE_OUT` with `from_warehouse: null` or `to_warehouse` set | `400 Bad Request` |
| **TC-063** | `TRANSFER` missing either warehouse | User sends `TRANSFER` with `from_warehouse` or `to_warehouse` null | `400 Bad Request` |
| **TC-064** | Negative stock rejection (default setting) | Warehouse has 5 units; `SALE_OUT` requests 6 units while `allow_negative_stock=False` | `400 Bad Request` with available vs requested stock details |
| **TC-065** | Negative stock allowed (tenant toggle) | Tenant Admin sets `allow_negative_stock=True`; `SALE_OUT` of 6 from 5 succeeds | `201 Created`; stock becomes `-1` |
| **TC-066** | Movement on inactive product | User records `PURCHASE_IN` or `SALE_OUT` for product with `is_active=False` | `400 Bad Request` ("Cannot record movement for inactive product") |
| **TC-067** | Movement on inactive warehouse | User records movement targeting an archived/inactive warehouse | `400 Bad Request` |
| **TC-068** | `ADJUSTMENT` taking stock negative | Tenant has `allow_negative_stock=False`; negative adjustment exceeds current stock | `400 Bad Request`; rejected |
| **TC-069** | `PURCHASE_IN` missing `unit_cost` or negative `unit_cost` | User sends `PURCHASE_IN` with `unit_cost: -10` or missing | `400 Bad Request` |
| **TC-070** | `ADJUSTMENT` with both `from_warehouse` and `to_warehouse` | Ambiguous adjustment payload specifying two warehouses | `400 Bad Request` (explicit single target warehouse required) |

---

## 5. Weighted Average Cost (WAC), Valuation & Low-Stock Math (TC-071 to TC-085)

| ID | Test Case | Attack / Failure Vector | Expected Safe Behavior |
|---|---|---|---|
| **TC-071** | Basic WAC across two purchases | Buy 10 @ \$10.00, then buy 10 @ \$20.00 | Stock = 20, WAC = \$15.00, Total Value = \$300.00 |
| **TC-072** | `SALE_OUT` preserves WAC | From TC-071 (20 @ \$15.00), sell 5 units | Stock = 15, WAC remains \$15.00, Total Value = \$225.00 |
| **TC-073** | Purchase after partial sale | 15 @ \$15.00, then buy 15 @ \$25.00 | Stock = 30, WAC = `(15*15 + 15*25)/30 = \$20.00`, Value = \$600.00 |
| **TC-074** | Purchase after stock hits zero | Stock = 0 (prior WAC \$15.00), buy 10 @ \$30.00 | Stock = 10, WAC resets cleanly to \$30.00 (not dragged by old cost) |
| **TC-075** | Purchase while stock is negative (`allow_negative_stock=True`) | Stock = `-5` (WAC \$10.00), buy 10 @ \$20.00 | Net stock = `+5`; WAC safely becomes \$20.00 (never divides by zero or negative denominator!) |
| **TC-076** | Purchase that brings negative stock to exact zero | Stock = `-10`, buy 10 @ \$20.00 | Net stock = 0; no `ZeroDivisionError`; value = \$0.00 |
| **TC-077** | `TRANSFER` preserves valuation | Transfer 5 units (WAC \$15.00) from WH-A to WH-B (which had 0 stock) | WH-A drops by 5 @ \$15.00; WH-B gains 5 @ \$15.00; total tenant valuation unchanged |
| **TC-078** | `TRANSFER` into warehouse with existing stock at different cost | WH-A has 5 @ \$10.00; WH-B has 5 @ \$20.00; transfer 5 from A to B | WH-B becomes 10 @ \$15.00; total tenant value remains \$150.00 |
| **TC-079** | Zero-cost `PURCHASE_IN` (free promo stock) | 10 @ \$10.00, then `PURCHASE_IN` 10 @ \$0.00 | Stock = 20, WAC = \$5.00, Total Value = \$100.00 |
| **TC-080** | Decimal precision & rounding drift | Buy 3 @ \$10.00, sell 1, buy 3 @ \$10.00, etc. | `Decimal` arithmetic (`NUMERIC(14,4)` / `NUMERIC(14,2)`) used—no IEEE-754 float errors (`0.30000000000000004`) |
| **TC-081** | Low-stock exact boundary (`==`) | `reorder_level = 10`; total stock across warehouses = `10` | Included in `/reports/low-stock/` (`total <= reorder_level`) |
| **TC-082** | Low-stock just above boundary (`+1`) | `reorder_level = 10`; total stock across warehouses = `11` | NOT included in `/reports/low-stock/` |
| **TC-083** | Multi-warehouse aggregation for low-stock | `reorder_level = 10`; WH-A = 0, WH-B = 12 -> total = 12 | NOT low-stock (PDF specifies *product total across warehouses* `<= reorder_level`) |
| **TC-084** | Product with zero movements ever | Product created with `reorder_level = 5` and 0 movements | Total = `0 <= 5` -> MUST appear in low-stock report (coalesce `NULL` to `0`) |
| **TC-085** | Inactive product excluded from low-stock & valuation | Product with `is_active=False` and 0 stock | Excluded from active low-stock alerts (or explicitly filtered) |

---

## 6. API Design, Validation, Audit Log & Frontend Integration (TC-086 to TC-100)

| ID | Test Case | Attack / Failure Vector | Expected Safe Behavior |
|---|---|---|---|
| **TC-086** | Huge `page_size` DoS | Client requests `/api/v1/stock-movements/?page_size=1000000` | Capped at `max_page_size` (e.g., 100) |
| **TC-087** | Invalid `ordering` parameter | Client sends `?ordering=nonexistent_field` or SQL fragment | Safely ignored / `400` without `500` DB error |
| **TC-088** | Malformed UUID in path | Client requests `GET /api/v1/products/not-a-uuid/` | Clean `404` or `400` JSON error (never `500` crash) |
| **TC-089** | Inverted date range on movement report | Client sends `?start_date=2026-12-10&end_date=2026-12-01` | `400 Bad Request` ("start_date cannot be after end_date") |
| **TC-090** | Consistent error format on 400/401/403/404/429 | Trigger each error type across endpoints | All return unified JSON envelope (`{"error": {"code", "message", "details"}}`) |
| **TC-091** | OpenAPI schema validity | Request `/api/docs/` and `/api/schema/` | Renders valid OpenAPI 3.0 schema without DRF-spectacular warnings/errors |
| **TC-092** | Audit log coverage — movement | Record any stock movement | `AuditLog` entry created with `actor`, `action`, `target_type`, `target_id`, `metadata`, `timestamp` |
| **TC-093** | Audit log coverage — role change & deactivation | Admin changes user role from Staff to Manager, then deactivates | Two `AuditLog` entries capturing before/after state |
| **TC-094** | Audit log immutability | Attempt `PATCH`/`DELETE` on `/api/v1/audit-logs/{id}/` | `405 Method Not Allowed` |
| **TC-095** | Very long / Unicode inputs | Product name with emojis/RTL/255+ chars, or negative prices | `400` on exceeding max length or negative price; UTF-8 stored cleanly within limits |
| **TC-096** | Frontend concurrent 401 refresh stampede | Dashboard fires 5 API calls simultaneously with expired access token | Frontend queues behind a single refresh call, retries all 5 requests once, no forced logout |
| **TC-097** | Frontend refresh failure fallback | Both access and refresh tokens expire while user is on `/products` | Clears auth state cleanly and redirects to `/login` without infinite loop |
| **TC-098** | Frontend type-aware movement form validation | Switching from `TRANSFER` to `PURCHASE_IN` clears stale `from_warehouse` | Form state resets irrelevant warehouse fields so valid payload is sent |
| **TC-099** | Frontend role-based UI + backend parity | Staff logs in: Admin Users link hidden; even if navigated manually to `/users`, graceful handling + backend `403` | No crash; unauthorized view blocked gracefully |
| **TC-100** | Tablet viewport responsiveness (768px) | Render Dashboard, Products, Movements, and Reports at `768×1024` | Navigation collapses cleanly; tables scroll horizontally without overlapping/clipped controls |
