export type CustomerStatus = 'active' | 'expiring_soon' | 'expired' | 'removed';
export type PaymentStatus = 'paid' | 'pending' | 'overdue' | 'comped';
export type TemplateType = 'url_template' | 'aiostreams_config';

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
  | 'AIOSTREAMS_DELETED';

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
  stremio_notes: string | null;
  aiostreams_uuid: string | null;
  aiostreams_instance_url: string | null;
  aiostreams_manifest_url: string | null;
  has_aiostreams_profile: boolean;
  plan_name: string;
  status: CustomerStatus;
  premium_expires_at: string | null;
  payment_status: PaymentStatus;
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
  stremio_notes?: string | null;
  payment_status: PaymentStatus;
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
  stremio_notes?: string | null;
  payment_status?: PaymentStatus;
  status?: CustomerStatus;
  notes?: string | null;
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
