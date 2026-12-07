# StockFlow — Multi-Tenant Inventory & Stock Ledger System

A production-structured, multi-tenant inventory management system built with **Django 5 + Django REST Framework**, **PostgreSQL**, and **Next.js (TypeScript + Tailwind CSS)**.

---

## Quick Start (Docker Compose)

1. Copy the environment template:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL, Django backend, and Next.js frontend:
   ```bash
   docker compose up --build
   ```
   On startup, the backend automatically runs migrations and executes `python manage.py seed_demo`.
3. Access the services:
   - **Frontend App:** http://localhost:3000
   - **API Base (`/api/v1/`):** http://localhost:8000/api/v1/
   - **OpenAPI / Swagger Docs:** http://localhost:8000/api/docs/

### Demo Credentials (Seeded Tenant: `Acme Distribution Co.`)
| Role | Email | Password |
|---|---|---|
| Admin | `admin@acme.demo` | `DemoPassword123!` |
| Manager | `manager@acme.demo` | `DemoPassword123!` |
| Staff | `staff@acme.demo` | `DemoPassword123!` |

---

## Local Development Setup (Without Docker)

### Backend
```bash
cd backend
python -m venv .venv
# Activate venv, then:
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

### Run Backend Tests & Linters
```bash
cd backend
pytest
ruff check .
black --check .
```

### Frontend
```bash
cd frontend
npm install
npm run lint
npm run build
npm run dev
```

---

## Architecture Decisions & Trade-offs

### 1. Multi-Tenancy: Shared Schema with Defense-in-Depth Isolation
- **Choice:** Shared PostgreSQL database/schema with a mandatory `tenant` foreign key on all tenant-owned models (`TenantAwareModel`), enforced across **four layers**:
  1. **Authentication (`TenantAwareJWTAuthentication`):** Rejects deactivated users and inactive tenants on every request, even if the JWT has not yet expired.
  2. **Permissions (`IsSameTenantActiveUser` & role classes):** Checks live DB `user.role` and object `obj.tenant_id == user.tenant_id`.
  3. **Querysets (`TenantScopedViewSetMixin`):** Scopes `.get_queryset()` by `tenant_id=request.user.tenant_id` before object lookup (so cross-tenant access returns `404 Not Found`), and overrides `perform_create()` to bind `tenant=request.user.tenant`.
  4. **Serializers & Services (`TenantScopedPrimaryKeyRelatedField`):** Prevents foreign-key injection (e.g., referencing another tenant's `Product`, `Warehouse`, or `Supplier` inside a `StockMovement`).
- **Trade-off vs. Schema-per-tenant:** Schema-per-tenant (e.g., `django-tenants`) adds migration complexity and connection pooling overhead. Shared-schema with enforced queryset/serializer scoping is fast to operate, trivial to migrate, and simple to reason about.

### 2. Denormalized `StockLevel` + Immutable `StockMovement` Ledger
- **Choice:** Every stock change is recorded as an immutable `StockMovement` row (`PUT`/`PATCH`/`DELETE` blocked at both API `405` and Django model level), while current quantities and Weighted Average Cost (`average_cost`) are maintained in a denormalized `StockLevel` table `(tenant, product, warehouse)` updated **inside the same `@transaction.atomic` block**.
- **Concurrency & Deadlock Prevention:** `record_stock_movement()` acquires a row-level lock (`select_for_update()`) on the `Tenant` and `Product` rows first, then locks involved `StockLevel` rows in deterministic sorted `warehouse_id` order. This prevents race-condition overselling and eliminates bidirectional transfer deadlocks (`A→B` concurrent with `B→A`).
- **Trade-off vs. Pure Ledger Aggregation:** Computing stock by summing all historical `StockMovement` rows on every read avoids denormalization, but degrades as ledger volume grows and cannot easily lock a single balance row during concurrent `SALE_OUT`/`TRANSFER` checks without table-level locks. Maintaining `StockLevel` atomically keeps reads $O(1)$ and concurrency locks granular.

### 3. Weighted Average Cost (WAC) & Negative Stock Edge Cases
- Inbound movements (`PURCHASE_IN`, `RETURN`, positive `ADJUSTMENT`) update `average_cost` using `Decimal` arithmetic (`NUMERIC(14,4)`, `ROUND_HALF_UP`).
- Outbound movements (`SALE_OUT`, negative `ADJUSTMENT`) deduct quantity while preserving current `average_cost`.
- `TRANSFER` deducts from the source warehouse at its current `average_cost` and blends that cost into the destination warehouse's WAC.
- **Negative/Zero Balance Guard:** If a tenant enables `allow_negative_stock` and stock goes negative (e.g., `-5`), a subsequent `PURCHASE_IN` of `10 @ $20` results in `+5` units and safely sets WAC to `$20` without dividing by zero or a negative denominator.

### 4. API & Frontend Design
- Versioned under `/api/v1/` with unified JSON error envelope (`{"error": {"code", "message", "details"}}`), `django-filter` filtering/search/ordering, capped pagination (`max_page_size=100`), auth endpoint rate limiting (`ScopedRateThrottle`), and OpenAPI docs at `/api/docs/`.
- Next.js frontend uses a **single-flight JWT refresh queue** in `src/lib/api.ts` so parallel `401` responses trigger exactly one refresh request before replaying failed calls.

---

## Adversarial Stress Suite (`docs/100_adversarial_test_cases.md`)
A catalogue of 100 edge-case and security scenarios (tenant IDOR, FK injection, JWT replay, RBAC escalation, concurrent oversell, transfer rollback, WAC math, pagination DoS, and frontend refresh races) is documented in [`docs/100_adversarial_test_cases.md`](docs/100_adversarial_test_cases.md), with core automated coverage implemented in `backend/tests/`.

---

## What Was Skipped & What We Would Do With More Time
- **Skipped (by scope prioritization):** Bonus items in Section 07 (CSV import/export, SSE/Channels live notifications, barcode scanner integration, subscription tier enforcement, and Celery nightly valuation snapshots).
- **With More Time:**
  1. Add PostgreSQL Row-Level Security (RLS) policies as a database-level backstop beneath Django's ORM scoping.
  2. Add Playwright end-to-end tests covering all 7 frontend pages and concurrent multi-tab token refresh.
  3. Add Celery + Redis for asynchronous CSV bulk imports and nightly inventory valuation snapshots.
  4. Add an idempotency-key header (`Idempotency-Key`) on `POST /api/v1/stock-movements/` to guard against duplicate retries on flaky mobile/tablet networks.
