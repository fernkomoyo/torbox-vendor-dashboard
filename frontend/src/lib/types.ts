export type CustomerStatus = 'active' | 'expiring_soon' | 'expired' | 'removed';
export type PaymentStatus = 'paid' | 'pending' | 'overdue' | 'comped';
export type BillingCycle = 'monthly' | 'quarterly' | 'yearly' | 'comped';
export type PaymentMethod =
  | 'zelle'
  | 'venmo'
  | 'cashapp'
  | 'paypal'
  | 'apple_pay'
  | 'cash'
  | 'other';
export type TorBoxPlanTier = 'essential' | 'standard' | 'pro' | 'custom';
export type TemplateType = 'url_template' | 'aiostreams_config' | 'static_url';

export type AuditAction =
  | 'USER_REGISTERED'
  | 'USER_REMOVED'
  | 'TOKEN_FETCHED'
  | 'ADDON_URL_GENERATED'
  | 'SYNC_COMPLETED'
  | 'CUSTOMER_UPDATED'
  | 'TEMPLATE_UPDATED'
  | 'AIOSTREAMS_PROVISIONED'
  | 'AIOSTREAMS_UPDATED'
  | 'AIOSTREAMS_DELETED'
  | 'PAYMENT_RECORDED'
  | 'PAYMENT_DELETED'
  | 'BILLING_SETTINGS_UPDATED'
  | 'STREMIO_PASSWORD_REVEALED'
  | 'STREMIO_ACCOUNT_REGISTERED'
  | 'STREMIO_ADDONS_SYNCED'
  | 'MESSAGE_SETTINGS_UPDATED';

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  admin_email: string;
}

export interface AdminUser {
  email: string;
  auth_provider: string;
}

export interface VendorSnapshot {
  vendor_id: string | null;
  vendor_email: string | null;
  vendor_status: string;
  plan_name: string;
  users_allowed: number;
  current_users: number;
  can_register_new: boolean;
  can_generate_vouchers: boolean;
  paid_until: string | null;
  last_synced_at: string | null;
}

export interface RateLimiterStatus {
  min_interval_seconds: number;
  write_limit_per_hour: number;
  writes_used_last_hour: number;
  writes_remaining_this_hour: number;
  next_write_available_in_seconds: number;
}

export interface BillingSettings {
  torbox_plan_tier: TorBoxPlanTier;
  torbox_seat_msrp_cents: number;
  default_customer_price_cents: number;
  currency: string;
  snapshot_lead_days: number;
  grace_period_days: number;
  updated_at: string | null;
}

export interface BillingSettingsUpdate {
  torbox_plan_tier?: TorBoxPlanTier;
  torbox_seat_msrp_cents?: number;
  default_customer_price_cents?: number;
  currency?: string;
  snapshot_lead_days?: number;
  grace_period_days?: number;
}

export interface TorBoxInvoiceEstimate {
  billable_seats: number;
  seat_msrp_cents: number;
  discount_percent: number;
  effective_seat_cost_cents: number;
  gross_cost_cents: number;
  discount_cents: number;
  estimated_invoice_cents: number;
  next_tier_seats_needed: number | null;
  next_tier_discount_percent: number | null;
}

export interface BillingOverview {
  currency: string;
  mrr_cents: number;
  collected_this_month_cents: number;
  collected_total_cents: number;
  unpaid_overdue_cents: number;
  paying_customers_count: number;
  comped_customers_count: number;
  overdue_count: number;
  pending_count: number;
  due_soon_count: number;
  torbox_invoice: TorBoxInvoiceEstimate;
  net_profit_mrr_cents: number;
  net_profit_collected_cents: number;
  next_snapshot_at: string | null;
  potential_snapshot_savings_cents: number;
  settings: BillingSettings;
}

export interface DashboardOverview {
  vendor: VendorSnapshot | null;
  total_customers: number;
  active_customers: number;
  expiring_soon_count: number;
  expired_count: number;
  removed_count: number;
  unpaid_count: number;
  expiring_soon_days: number;
  rate_limiter: RateLimiterStatus;
  mock_mode: boolean;
  billing: BillingOverview | null;
}

export interface SyncResult {
  vendor: VendorSnapshot;
  synced_accounts: number;
  created_customers: number;
  updated_customers: number;
  marked_removed: number;
  tokens_backfilled: number;
  synced_at: string;
}

export interface Customer {
  id: string;
  full_name: string;
  email: string;
  torbox_auth_id: string | null;
  has_api_token: boolean;
  stremio_email: string | null;
  has_stremio_password: boolean;
  stremio_addons_synced_at: string | null;
  stremio_synced_addons: string[];
  stremio_notes: string | null;
  aiostreams_uuid: string | null;
  aiostreams_instance_url: string | null;
  aiostreams_manifest_url: string | null;
  has_aiostreams_profile: boolean;
  plan_name: string;
  status: CustomerStatus;
  premium_expires_at: string | null;
  payment_status: PaymentStatus;
  billing_cycle: BillingCycle;
  price_cents: number | null;
  effective_price_cents: number;
  payment_method: PaymentMethod | null;
  next_payment_due_at: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface CustomerListResponse {
  items: Customer[];
  total: number;
}

export interface ProvisionCustomerPayload {
  full_name: string;
  email: string;
  stremio_email?: string | null;
  stremio_password?: string | null;
  stremio_notes?: string | null;
  payment_status: PaymentStatus;
  billing_cycle?: BillingCycle;
  price_cents?: number | null;
  payment_method?: PaymentMethod | null;
  next_payment_due_at?: string | null;
  record_initial_payment?: boolean;
  notes?: string | null;
  template_id?: string | null;
}

export interface ProvisionCustomerResponse {
  customer: Customer;
  generated_password: string | null;
  account_existed: boolean;
  addon_setup_url: string | null;
  stremio_deep_link: string | null;
  template_name: string | null;
  warnings: string[];
}

export interface UpdateCustomerPayload {
  full_name?: string;
  stremio_email?: string | null;
  stremio_password?: string | null;
  stremio_notes?: string | null;
  payment_status?: PaymentStatus;
  billing_cycle?: BillingCycle;
  price_cents?: number | null;
  payment_method?: PaymentMethod | null;
  next_payment_due_at?: string | null;
  status?: CustomerStatus;
  notes?: string | null;
}

export interface RevealStremioPasswordResponse {
  customer_id: string;
  stremio_email: string;
  stremio_password: string;
  warning: string;
}

export interface StremioSyncAddonsPayload {
  template_ids: string[];
  stremio_email?: string | null;
  stremio_password?: string | null;
  auto_register_if_missing?: boolean;
  remove_watchhub?: boolean;
  patch_cinemeta?: boolean;
  force_update_aiostreams?: boolean;
}

export interface StremioSyncAddonsResponse {
  customer: Customer;
  stremio_email: string;
  account_registered: boolean;
  generated_stremio_password: string | null;
  synced_addons: string[];
  total_addons_on_account: number;
  detail: string;
}

export interface MessageSettings {
  service_name: string;
  zelle_handle: string | null;
  venmo_handle: string | null;
  cashapp_handle: string | null;
  paypal_handle: string | null;
  apple_pay_handle: string | null;
  welcome_template: string;
  renewal_template: string;
  updated_at: string | null;
}

export interface MessageSettingsUpdate {
  service_name?: string;
  zelle_handle?: string | null;
  venmo_handle?: string | null;
  cashapp_handle?: string | null;
  paypal_handle?: string | null;
  apple_pay_handle?: string | null;
  welcome_template?: string;
  renewal_template?: string;
}

export interface RenderedMessageResponse {
  customer_id: string;
  message_type: 'welcome' | 'renewal';
  message: string;
  has_stremio_password: boolean;
  missing_fields: string[];
}

export interface PaymentRecord {
  id: string;
  customer_id: string;
  amount_cents: number;
  payment_method: PaymentMethod;
  paid_at: string;
  period_months: number | null;
  notes: string | null;
  recorded_by: string;
  created_at: string;
}

export interface RecordPaymentPayload {
  amount_cents?: number | null;
  payment_method?: PaymentMethod | null;
  paid_at?: string | null;
  period_months?: number | null;
  advance_due_date?: boolean;
  notes?: string | null;
}

export interface RecordPaymentResponse {
  payment: PaymentRecord;
  customer: Customer;
}

export interface CustomerPaymentsResponse {
  items: PaymentRecord[];
  total_count: number;
  total_paid_cents: number;
}

export interface AddonUrlResponse {
  customer_id: string;
  template_id: string | null;
  template_name: string;
  template_type: TemplateType;
  manifest_url: string;
  stremio_deep_link: string;
  aiostreams_uuid: string | null;
  aiostreams_action: 'cached' | 'created' | 'updated' | null;
}

export interface RevealTokenResponse {
  customer_id: string;
  torbox_auth_id: string | null;
  api_token: string;
  warning: string;
}

export interface RemoveCustomerResponse {
  customer: Customer;
  unlinked_in_torbox: boolean;
  aiostreams_deleted: boolean;
  detail: string;
}

export interface AIOStreamsConfigSummary {
  addon_name: string;
  enabled_addon_count: number;
  enabled_addons: string[];
  has_torbox_service: boolean;
}

export interface AddonTemplate {
  id: string;
  name: string;
  description: string | null;
  template_type: TemplateType;
  url_template: string;
  config_json: Record<string, unknown> | null;
  config_summary: AIOStreamsConfigSummary | null;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface AddonTemplatePayload {
  name: string;
  description?: string | null;
  template_type: TemplateType;
  url_template: string;
  config_json?: Record<string, unknown> | null;
  is_default: boolean;
}

export interface PushAIOStreamsResult {
  template_id: string;
  template_name: string;
  updated_count: number;
  failed_count: number;
  errors: string[];
}

export interface AuditLog {
  id: string;
  action: AuditAction;
  actor: string;
  target_customer_id: string | null;
  target_email: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
}

export interface AuditLogPage {
  items: AuditLog[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  available_actions: AuditAction[];
}
