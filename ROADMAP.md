# TorBox Vendor & Stremio Dashboard — Product Roadmap

A clear, phased plan for turning this dashboard into a complete, low-maintenance operation for managing TorBox vendor seats, dual Stremio addons (Torrentio + AIOStreams), billing, and self-hosted deployment.

---

## Completed Foundation ✅

- [x] **FastAPI Backend & TorBox Vendors API Client** — `account`, `getaccounts`, `getaccount`, `registeruser`, and configurable remove/unlink endpoint
- [x] **Rate Limiting & DB Cache Layer** — In-process `1.1s` spacing + `15/hr` write quota + HTTP `429`/5xx backoff retries; explicit `POST /api/sync`
- [x] **Security & Encryption Vault** — Fernet AES encryption at rest for TorBox API tokens and AIOStreams passwords, JWT admin auth (+ optional Supabase JWT), protected one-time token reveal, and sanitized `audit_logs`
- [x] **Live TorBox Connection Verified** — Connected to live TorBox Partner account (`vendor_id: 273`)
- [x] **Dual-Addon Templates System** — Supports both:
  - **AIOStreams v2 Auto-Provisioner** (`POST / PUT / DELETE /api/v1/user`, bulk **Push Update to All Users**, imported Tamtaro SEL + Vidhin05 JSON config)
  - **URL Templates** (`{api_token}` substitution for standalone **Torrentio** and **TorBox Official Addon**)
- [x] **Dark-Mode React Admin UI** — Overview cards, Customers table, Add Customer modal, Customer Details modal, Addons & Templates page, Audit Logs page
- [x] **GitHub Repository Published** — `https://github.com/fernkomoyo/torbox-vendor-dashboard`

---

## External Prerequisites (TorBox Partner Account)

- [ ] Wait for TorBox Partner standing approval (`Pending` → `Active`)
- [ ] Activate vendor seat plan via **Pay Now** on `partners.torbox.app`
- [ ] Run one live **Add Customer** & **Remove** smoke test to verify `registeruser` and `TORBOX_REMOVE_USER_PATH` against your live vendor tier
- [x] Push latest local commits (AIOStreams v2 support + placeholder cleanup + `ROADMAP.md`) to GitHub

---

## Phase 1: Per-Customer Billing, Renewals & Profit Tracking ✅

Because TorBox Partner accounts bill for your exact active headcount **7 days before `paid_until`** (every 31 days) with automatic volume discounts (`0%` for 0–10, `10%` for 11–50, `20%` for 51–100, `30%` for 101+ seats), this tracks individual customer renewals, cash flow, and upcoming TorBox invoices cleanly.

- [x] **Per-customer billing fields** on `customers`:
  - `billing_cycle` (`monthly`, `quarterly`, `yearly`, `comped`)
  - `price_cents` (custom per person or default plan price)
  - `payment_method` (`zelle`, `venmo`, `cashapp`, `paypal`, `apple_pay`, `cash`, `other`)
  - `next_payment_due_at` (independent of TorBox `paid_until`)
- [x] **Payment Ledger (`payments` table):**
  - 1-click **"Record Payment"** action (amount, method, date, note)
  - Automatically advances `next_payment_due_at` by +1 / +3 / +12 months and marks customer `paid`
  - View & manage payment history inside Customer Details
- [x] **Auto-Overdue Detection:** Automatically flag active non-comped customers as `overdue` once `next_payment_due_at` (+ optional grace period) passes
- [x] **Revenue, TorBox Invoice & Net Profit Overview Cards:**
  - Monthly Recurring Revenue (MRR), collected this month, unpaid/overdue total
  - Auto-calculated **Estimated Next TorBox Invoice** using official TorBox Partner volume discount tiers (`0% / 10% / 20% / 30%`) and editable plan tier (Essential \$3 / Standard \$5 / Pro \$10 / Custom)
  - **7-Day Snapshot Countdown** (`paid_until - 7d`) flagging overdue seats to collect or remove before TorBox snapshots your headcount
  - Live **Net Profit** (`MRR - Est. TorBox Invoice`)

---

## Phase 2: Managed Stremio & 1-Click Customer Messaging ✅

White-glove setup where you create/manage each customer's Stremio account and push their addons for them, so they only have to download Stremio and sign in.

- [x] **Encrypted Stremio Credentials Vault:** Store Fernet-encrypted Stremio passwords per customer with a TV-remote-friendly password generator and audit-logged reveal/copy
- [x] **Direct Stremio API Addon Sync (`api.strem.io`):** Auto-register or log into a customer's Stremio account and push their personalized addons (e.g., Torrentio + AIOStreams) straight into their Stremio cloud collection (optionally removing WatchHub, YouTube & Public Domain Movies clutter)
- [x] **1-Click "Copy Welcome Message" (Login Credentials Only):** Copies a clean WhatsApp / iMessage ready welcome text with Stremio download steps, their Stremio Email + Password, and renewal info (no manifest URLs)
- [x] **1-Click "Copy Renewal Reminder" & Message Settings:** Pre-filled reminder text for due-soon / overdue customers with editable Welcome & Renewal templates and saved Zelle / Venmo / Cash App / PayPal / Apple Pay handles

---

## Phase 3: Organization, Power Table & TorBox Usage Stats *(Next Up)*

Keep the dashboard effortless to scan once you manage 15–100+ seats.

- [ ] **Quick-Filter Tabs** above the Customers table:
  - `All` · `Needs Attention (Overdue / Due ≤ 7d)` · `Unpaid` · `Active` · `Removed`
- [ ] **Tags / Groups:** Assign tags (`Family`, `Friends`, `VIP`, `Spanish/Latino`, etc.) and filter by tag
- [ ] **Sortable Columns:** Sort by renewal date, payment status, TorBox usage, or date added
- [ ] **TorBox Bandwidth & Download Stats:** Sync and display `total_downloaded`, `total_bytes_downloaded`, and `total_bytes_uploaded` per customer (matching `partners.torbox.app`) to spot inactive seats or unusual usage
- [ ] **CSV Export / Import:** Export customer roster & payment history for backups; optional CSV import for migrating spreadsheets

---

## Phase 4: Automation, Alerts & TorBox Vouchers

Let the dashboard watch renewals and quotas for you.

- [ ] **Scheduled Background Sync:** Optional daily TorBox sync (strictly rate-limited) so cached data never goes stale
- [ ] **Discord / Telegram Admin Alerts:** Webhook notifications when:
  - Your TorBox vendor `paid_until` is under 7 days
  - Customer payments are due within 3 days or newly overdue
  - Pool seat capacity reaches ≥ 90%
- [ ] **TorBox Vouchers Page:** Generate, track, and assign TorBox vouchers once `can_generate_vouchers` is enabled on your partner tier

---

## Phase 5: AIOStreams Speed Tuning & Cheap VPS Deployment

Move off local dev onto a single cheap VPS (\$4–\$6/mo or free-tier VM) with automatic HTTPS.

- [ ] **Optimize Master AIOStreams Config (~10s → ~2–3s):**
  - Disable duplicate **Torrentio** inside AIOStreams (keep standalone Torrentio for <1s instant playback and to avoid VPS IP blocks)
  - Enable **Groups**: fast scrapers (**Comet**, **Meteor**, **Library**) in Group 1 (~3s timeout), fallback scrapers (**Sootio**, **Knaben**, **STorz**) in Group 2 only if Group 1 returns too few cached streams
  - Push the optimized config to all existing users in 1 click via **Push Update to All Users**
- [ ] **Production `docker-compose.prod.yml`:**
  - FastAPI backend + React frontend + PostgreSQL (or Supabase)
  - **Self-hosted AIOStreams** container running on the same server
  - **Caddy** reverse proxy with automatic free Let's Encrypt HTTPS:
    - `admin.<yourdomain>` → TorBox Vendor Dashboard
    - `aio.<yourdomain>` → Private AIOStreams instance
- [ ] **Security Hardening for Public Hosting:**
  - Switch `ADMIN_PASSWORD` to Argon2 `ADMIN_PASSWORD_HASH`
  - Add login rate limiting & automated PostgreSQL backup script
  - Update TorBox Partner `vendor_url` from GitHub to `https://admin.<yourdomain>`
