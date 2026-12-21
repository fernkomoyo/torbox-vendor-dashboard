import type {
  AddonTemplate,
  AddonTemplatePayload,
  AddonUrlResponse,
  AdminUser,
  AuditAction,
  AuditLogPage,
  BillingSettings,
  BillingSettingsUpdate,
  Customer,
  CustomerListResponse,
  CustomerPaymentsResponse,
  CustomerStatus,
  DashboardOverview,
  MessageSettings,
  MessageSettingsUpdate,
  PaymentStatus,
  ProvisionCustomerPayload,
  ProvisionCustomerResponse,
  PushAIOStreamsResult,
  RecordPaymentPayload,
  RecordPaymentResponse,
  RemoveCustomerResponse,
  RenderedMessageResponse,
  RevealStremioPasswordResponse,
  RevealTokenResponse,
  StremioSyncAddonsPayload,
  StremioSyncAddonsResponse,
  SyncResult,
  TokenResponse,
  UpdateCustomerPayload,
} from './types';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');
const TOKEN_STORAGE_KEY = 'torbox_vendor_admin_token';

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  if (!headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json');
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!response.ok) {
    const detail =
      (typeof data === 'object' &&
        data !== null &&
        'detail' in data &&
        typeof (data as { detail: unknown }).detail === 'string' &&
        (data as { detail: string }).detail) ||
      `Request failed (${response.status})`;
    if (response.status === 401) {
      setStoredToken(null);
    }
    throw new ApiError(detail, response.status);
  }

  return data as T;
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    request<TokenResponse>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  me: () => request<AdminUser>('/api/auth/me'),

  // Dashboard & Sync
  getOverview: () => request<DashboardOverview>('/api/dashboard/overview'),
  syncWithTorBox: (backfillTokens = false) =>
    request<SyncResult>(`/api/sync?backfill_tokens=${backfillTokens ? 'true' : 'false'}`, {
      method: 'POST',
    }),

  // Billing Settings
  getBillingSettings: () => request<BillingSettings>('/api/billing/settings'),
  updateBillingSettings: (payload: BillingSettingsUpdate) =>
    request<BillingSettings>('/api/billing/settings', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  // Messaging Settings
  getMessageSettings: () => request<MessageSettings>('/api/messaging/settings'),
  updateMessageSettings: (payload: MessageSettingsUpdate) =>
    request<MessageSettings>('/api/messaging/settings', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  resetMessageTemplates: () =>
    request<MessageSettings>('/api/messaging/settings/reset-templates', {
      method: 'POST',
    }),

  // Customers
  listCustomers: (params?: {
    search?: string;
    status?: CustomerStatus | '';
    payment_status?: PaymentStatus | '';
  }) => {
    const qs = new URLSearchParams();
    if (params?.search?.trim()) qs.set('search', params.search.trim());
    if (params?.status) qs.set('status', params.status);
    if (params?.payment_status) qs.set('payment_status', params.payment_status);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<CustomerListResponse>(`/api/customers${suffix}`);
  },
  provisionCustomer: (payload: ProvisionCustomerPayload) =>
    request<ProvisionCustomerResponse>('/api/customers/provision', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateCustomer: (id: string, payload: UpdateCustomerPayload) =>
    request<Customer>(`/api/customers/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  markCustomerPaid: (id: string) =>
    request<Customer>(`/api/customers/${id}/mark-paid`, { method: 'POST' }),
  listCustomerPayments: (id: string) =>
    request<CustomerPaymentsResponse>(`/api/customers/${id}/payments`),
  recordCustomerPayment: (id: string, payload: RecordPaymentPayload) =>
    request<RecordPaymentResponse>(`/api/customers/${id}/payments`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteCustomerPayment: (customerId: string, paymentId: string) =>
    request<void>(`/api/customers/${customerId}/payments/${paymentId}`, {
      method: 'DELETE',
    }),
  refreshCustomerToken: (id: string) =>
    request<Customer>(`/api/customers/${id}/refresh-token`, { method: 'POST' }),
  generateAddonUrl: (id: string, templateId?: string | null, forceUpdate = false) =>
    request<AddonUrlResponse>(`/api/customers/${id}/addon-url`, {
      method: 'POST',
      body: JSON.stringify({ template_id: templateId ?? null, force_update: forceUpdate }),
    }),
  revealCustomerToken: (id: string) =>
    request<RevealTokenResponse>(`/api/customers/${id}/reveal-token`, {
      method: 'POST',
    }),
  revealStremioPassword: (id: string) =>
    request<RevealStremioPasswordResponse>(`/api/customers/${id}/stremio/reveal-password`, {
      method: 'POST',
    }),
  syncStremioAddons: (id: string, payload: StremioSyncAddonsPayload) =>
    request<StremioSyncAddonsResponse>(`/api/customers/${id}/stremio/sync-addons`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  generateWelcomeMessage: (id: string) =>
    request<RenderedMessageResponse>(`/api/customers/${id}/messages/welcome`, {
      method: 'POST',
    }),
  generateRenewalMessage: (id: string) =>
    request<RenderedMessageResponse>(`/api/customers/${id}/messages/renewal`, {
      method: 'POST',
    }),
  removeCustomer: (
    id: string,
    payload: { unlink_in_torbox: boolean; delete_aiostreams?: boolean; reason?: string }
  ) =>
    request<RemoveCustomerResponse>(`/api/customers/${id}/remove`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Addon Templates
  listTemplates: () => request<AddonTemplate[]>('/api/templates'),
  createTemplate: (payload: AddonTemplatePayload) =>
    request<AddonTemplate>('/api/templates', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateTemplate: (id: string, payload: Partial<AddonTemplatePayload>) =>
    request<AddonTemplate>(`/api/templates/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  pushAIOStreamsTemplate: (id: string) =>
    request<PushAIOStreamsResult>(`/api/templates/${id}/push-all`, {
      method: 'POST',
    }),
  deleteTemplate: (id: string) =>
    request<void>(`/api/templates/${id}`, { method: 'DELETE' }),

  // Audit Logs
  listAuditLogs: (params: {
    page: number;
    page_size: number;
    action?: AuditAction | '';
    search?: string;
  }) => {
    const qs = new URLSearchParams({
      page: String(params.page),
      page_size: String(params.page_size),
    });
    if (params.action) qs.set('action', params.action);
    if (params.search?.trim()) qs.set('search', params.search.trim());
    return request<AuditLogPage>(`/api/audit-logs?${qs.toString()}`);
  },
};
