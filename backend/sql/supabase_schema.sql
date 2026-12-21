-- =============================================================================
-- TorBox Vendor & Stremio Management Dashboard - Supabase / PostgreSQL Schema
-- Run this directly in the Supabase SQL Editor or via psql.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Cached TorBox vendor snapshot
CREATE TABLE IF NOT EXISTS public.vendor_snapshot (
    id SERIAL PRIMARY KEY,
    vendor_id VARCHAR(128),
    vendor_email VARCHAR(255),
    vendor_status VARCHAR(64) NOT NULL DEFAULT 'unknown',
    plan_name VARCHAR(128) NOT NULL DEFAULT 'Unknown',
    users_allowed INTEGER NOT NULL DEFAULT 0,
    current_users INTEGER NOT NULL DEFAULT 0,
    can_register_new BOOLEAN NOT NULL DEFAULT FALSE,
    can_generate_vouchers BOOLEAN NOT NULL DEFAULT FALSE,
    paid_until TIMESTAMPTZ,
    raw_metadata JSONB,
    last_synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Managed customer & Stremio accounts
CREATE TABLE IF NOT EXISTS public.customers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    torbox_auth_id VARCHAR(255) UNIQUE,
    encrypted_torbox_api_token TEXT,
    stremio_email VARCHAR(255),
    encrypted_stremio_password TEXT,
    stremio_addons_synced_at TIMESTAMPTZ,
    stremio_synced_addons JSONB,
    stremio_notes TEXT,
    aiostreams_uuid VARCHAR(128),
    aiostreams_instance_url VARCHAR(512),
    encrypted_aiostreams_password TEXT,
    aiostreams_manifest_url TEXT,
    plan_name VARCHAR(128) NOT NULL DEFAULT 'Vendor Pool',
    status VARCHAR(32) NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'expiring_soon', 'expired', 'removed')),
    premium_expires_at TIMESTAMPTZ,
    payment_status VARCHAR(32) NOT NULL DEFAULT 'pending'
        CHECK (payment_status IN ('paid', 'pending', 'overdue', 'comped')),
    billing_cycle VARCHAR(32) NOT NULL DEFAULT 'monthly'
        CHECK (billing_cycle IN ('monthly', 'quarterly', 'yearly', 'comped')),
    price_cents INTEGER,
    payment_method VARCHAR(32)
        CHECK (payment_method IS NULL OR payment_method IN ('zelle', 'venmo', 'cashapp', 'paypal', 'apple_pay', 'cash', 'other')),
    next_payment_due_at TIMESTAMPTZ,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_customers_status ON public.customers (status);
CREATE INDEX IF NOT EXISTS ix_customers_payment_status ON public.customers (payment_status);
CREATE INDEX IF NOT EXISTS ix_customers_premium_expires_at ON public.customers (premium_expires_at);
CREATE INDEX IF NOT EXISTS ix_customers_next_payment_due_at ON public.customers (next_payment_due_at);

-- 2b. Per-customer payment ledger
CREATE TABLE IF NOT EXISTS public.payments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES public.customers(id) ON DELETE CASCADE,
    amount_cents INTEGER NOT NULL,
    payment_method VARCHAR(32) NOT NULL DEFAULT 'zelle'
        CHECK (payment_method IN ('zelle', 'venmo', 'cashapp', 'paypal', 'apple_pay', 'cash', 'other')),
    paid_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    period_months INTEGER,
    notes TEXT,
    recorded_by VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_payments_customer_id ON public.payments (customer_id);
CREATE INDEX IF NOT EXISTS ix_payments_paid_at ON public.payments (paid_at DESC);

-- 2c. Operator billing settings & TorBox Partner cost tier
CREATE TABLE IF NOT EXISTS public.billing_settings (
    id SERIAL PRIMARY KEY,
    torbox_plan_tier VARCHAR(32) NOT NULL DEFAULT 'essential'
        CHECK (torbox_plan_tier IN ('essential', 'standard', 'pro', 'custom')),
    torbox_seat_msrp_cents INTEGER NOT NULL DEFAULT 300,
    default_customer_price_cents INTEGER NOT NULL DEFAULT 500,
    currency VARCHAR(8) NOT NULL DEFAULT 'USD',
    snapshot_lead_days INTEGER NOT NULL DEFAULT 7,
    grace_period_days INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2d. Customizable welcome/renewal message templates & payment handles
CREATE TABLE IF NOT EXISTS public.message_settings (
    id SERIAL PRIMARY KEY,
    service_name VARCHAR(128) NOT NULL DEFAULT 'Stremio',
    zelle_handle VARCHAR(255),
    venmo_handle VARCHAR(255),
    cashapp_handle VARCHAR(255),
    paypal_handle VARCHAR(255),
    apple_pay_handle VARCHAR(255),
    welcome_template TEXT NOT NULL,
    renewal_template TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Configurable Stremio addon templates (URL templates or AIOStreams v2 JSON configs)
CREATE TABLE IF NOT EXISTS public.addon_templates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(160) NOT NULL UNIQUE,
    description TEXT,
    template_type VARCHAR(32) NOT NULL DEFAULT 'url_template'
        CHECK (template_type IN ('url_template', 'aiostreams_config', 'static_url')),
    url_template TEXT NOT NULL,
    config_json JSONB,
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Security & operations audit log
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    action VARCHAR(64) NOT NULL
        CHECK (action IN (
            'USER_REGISTERED',
            'USER_REMOVED',
            'TOKEN_FETCHED',
            'ADDON_URL_GENERATED',
            'SYNC_COMPLETED',
            'CUSTOMER_UPDATED',
            'TEMPLATE_UPDATED',
            'AIOSTREAMS_PROVISIONED',
            'AIOSTREAMS_UPDATED',
            'AIOSTREAMS_DELETED',
            'PAYMENT_RECORDED',
            'PAYMENT_DELETED',
            'BILLING_SETTINGS_UPDATED',
            'STREMIO_PASSWORD_REVEALED',
            'STREMIO_ACCOUNT_REGISTERED',
            'STREMIO_ADDONS_SYNCED',
            'MESSAGE_SETTINGS_UPDATED'
        )),
    actor VARCHAR(255) NOT NULL,
    target_customer_id UUID REFERENCES public.customers(id) ON DELETE SET NULL,
    target_email VARCHAR(255),
    details JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_audit_logs_action ON public.audit_logs (action);
CREATE INDEX IF NOT EXISTS ix_audit_logs_created_at ON public.audit_logs (created_at DESC);

-- Auto-update updated_at trigger
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_vendor_snapshot_updated_at ON public.vendor_snapshot;
CREATE TRIGGER trg_vendor_snapshot_updated_at
    BEFORE UPDATE ON public.vendor_snapshot
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_customers_updated_at ON public.customers;
CREATE TRIGGER trg_customers_updated_at
    BEFORE UPDATE ON public.customers
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_addon_templates_updated_at ON public.addon_templates;
CREATE TRIGGER trg_addon_templates_updated_at
    BEFORE UPDATE ON public.addon_templates
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_billing_settings_updated_at ON public.billing_settings;
CREATE TRIGGER trg_billing_settings_updated_at
    BEFORE UPDATE ON public.billing_settings
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_message_settings_updated_at ON public.message_settings;
CREATE TRIGGER trg_message_settings_updated_at
    BEFORE UPDATE ON public.message_settings
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Enable RLS on Supabase tables (backend connects via Postgres/service role; blocks direct anon access)
ALTER TABLE public.vendor_snapshot ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.billing_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.message_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.addon_templates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
