# TorBox Vendor & Stremio Management Dashboard

A production-ready admin dashboard for managing customer/friend TorBox seats via the official **TorBox Vendors API** (`https://api.torbox.app/v1/api/vendors/*`) and generating personalized **Stremio** addon setup links (e.g., AIOStreams / TorBox Addon) without ever exposing raw API keys in list views.

## Features

- **TorBox Vendors API Client (`backend/app/services/torbox_vendor.py`)**
  - `GET /v1/api/vendors/account` — vendor status (`pending`/`active`), `users_allowed`, `current_users`, plan tier, `paid_until`, `can_register_new`, `can_generate_vouchers`.
  - `GET /v1/api/vendors/getaccounts` — list all managed customer accounts.
  - `GET /v1/api/vendors/getaccount?user_auth_id=...` — fetch a single customer's details & `api_token`.
  - `POST /v1/api/vendors/registeruser` — register new customer or attach an existing TorBox email.
  - Configurable remove/unlink endpoint (`TORBOX_REMOVE_USER_PATH`, `TORBOX_REMOVE_USER_METHOD`, `TORBOX_REMOVE_USER_ID_FIELD`).
- **Strict Rate Limiting & DB Cache Layer**
  - In-process async rate limiter enforcing `>= 1.1s` spacing across all TorBox requests (1 req/sec cap) and a rolling `15/hour` cap on `registeruser`/mutation calls, plus retry/backoff on HTTP `429` (`Retry-After`) and transient `5xx` errors.
  - Frontend always reads from PostgreSQL/Supabase (`vendor_snapshot` & `customers`). Explicit **Sync Now** (`POST /api/sync`) updates local records safely within rate limits.
- **Security & Encryption at Rest**
  - Customer `api_token` values are encrypted with **Fernet (AES-128-CBC + HMAC-SHA256)** via `FERNET_ENCRYPTION_KEY`.
  - Neither `TORBOX_VENDOR_API_KEY` nor customer `api_token` values are ever returned in customer list responses or audit logs.
  - Explicit protected one-time reveal endpoint (`POST /api/customers/{id}/reveal-token`) logs `TOKEN_FETCHED` in `audit_logs`.
  - Admin JWT authentication (`POST /api/auth/login`) with optional Supabase Auth JWT validation (`SUPABASE_JWT_SECRET`).
- **Dark-Mode-First React Admin UI**
  - Overview cards (pool capacity bar, vendor status badge, `paid_until` countdown, expiring-soon counter, last sync + **Sync Now** button, remaining hourly write quota).
  - Searchable & filterable Customers table with one-click **Copy Addon URL**, **View Details**, **Mark Paid**, and **Remove**.
  - One-click **Add Customer** provisioning modal showing the one-time TorBox generated password and ready-to-use Stremio setup link.
  - **Addons & Templates** settings page for managing `{api_token}` manifest URL templates.
  - Paginated & filterable **Audit Logs** view.

---

## Quick Start (Docker Compose)

1. **Create `.env` from `.env.example`:**
   ```bash
   cp .env.example .env
   ```

2. **Generate required secrets and update `.env`:**
   ```bash
   # Fernet encryption key (required for encrypting customer api_tokens)
   python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

   # JWT signing secret
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
   Set `TORBOX_VENDOR_API_KEY`, `FERNET_ENCRYPTION_KEY`, `JWT_SECRET_KEY`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD` in `.env`.

   *(Tip: To preview the UI locally before adding a live vendor key, you can temporarily set `TORBOX_MOCK_MODE=true`.)*

3. **Start the full stack (PostgreSQL + FastAPI + React/Nginx):**
   ```bash
   docker compose up --build
   ```
   - Dashboard UI: `http://localhost:3000`
   - Backend API / OpenAPI docs: `http://localhost:8000/docs`

---

## Using Supabase PostgreSQL

1. Run `backend/sql/supabase_schema.sql` in the **Supabase SQL Editor** (or point `DATABASE_URL` at Supabase and run `alembic upgrade head`).
2. Set `DATABASE_URL` in `.env` to your Supabase PostgreSQL URI using the `postgresql+asyncpg://` driver:
   ```env
   DATABASE_URL=postgresql+asyncpg://postgres.<project-ref>:<db-password>@aws-0-<region>.pooler.supabase.com:5432/postgres
   ```
3. *(Optional)* Set `SUPABASE_JWT_SECRET` if you want to authenticate API calls using Supabase Auth Bearer tokens in addition to the built-in admin JWT login.

---

## Local Development (without Docker)

### Backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` (Vite proxies `/api/*` to `http://localhost:8000`).

---

## Running Backend Tests

```bash
cd backend
pytest -v
```

---

## TorBox Vendor-Specific Verification Notes

Before using in production against your live TorBox Vendor account, verify these optional/tier-dependent fields (clearly commented in `backend/app/config.py` and `backend/app/services/torbox_vendor.py`):
- **Remove/Unlink endpoint:** Defaults to `POST /v1/api/vendors/removeaccount` with JSON body `{"user_auth_id": "<auth_id>"}`. Override via `TORBOX_REMOVE_USER_PATH`, `TORBOX_REMOVE_USER_METHOD` (`POST` or `DELETE`), and `TORBOX_REMOVE_USER_ID_FIELD`.
- **`registeruser` optional fields:** Defaults to `{"email": "..."}` (inheriting your vendor pool's plan & `paid_until`). Commented placeholders in `register_vendor_user()` show where to pass optional per-tier fields if your vendor tier supports them.
- **Plan ID mapping:** `TORBOX_PLAN_MAP` in `torbox_vendor.py` maps TorBox integer plan codes (`0: Free, 1: Essential, 2: Pro, 3: Standard`) to display names.
