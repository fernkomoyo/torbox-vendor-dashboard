import type { AuditAction, CustomerStatus, PaymentStatus } from '../lib/types';

const CUSTOMER_STATUS_STYLES: Record<CustomerStatus, string> = {
  active: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  expiring_soon: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  expired: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  removed: 'border-zinc-700 bg-zinc-800/80 text-zinc-400',
};

const CUSTOMER_STATUS_LABELS: Record<CustomerStatus, string> = {
  active: 'Active',
  expiring_soon: 'Expiring Soon',
  expired: 'Expired',
  removed: 'Removed',
};

const PAYMENT_STATUS_STYLES: Record<PaymentStatus, string> = {
  paid: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  pending: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  overdue: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  comped: 'border-violet-500/30 bg-violet-500/10 text-violet-300',
};

const PAYMENT_STATUS_LABELS: Record<PaymentStatus, string> = {
  paid: 'Paid',
  pending: 'Pending',
  overdue: 'Overdue',
  comped: 'Comped',
};

const AUDIT_ACTION_STYLES: Record<AuditAction, string> = {
  USER_REGISTERED: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  USER_REMOVED: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  TOKEN_FETCHED: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  ADDON_URL_GENERATED: 'border-violet-500/30 bg-violet-500/10 text-violet-300',
  SYNC_COMPLETED: 'border-sky-500/30 bg-sky-500/10 text-sky-300',
  CUSTOMER_UPDATED: 'border-zinc-600/60 bg-zinc-800 text-zinc-300',
  TEMPLATE_UPDATED: 'border-indigo-500/30 bg-indigo-500/10 text-indigo-300',
  AIOSTREAMS_PROVISIONED: 'border-fuchsia-500/30 bg-fuchsia-500/10 text-fuchsia-300',
  AIOSTREAMS_UPDATED: 'border-cyan-500/30 bg-cyan-500/10 text-cyan-300',
  AIOSTREAMS_DELETED: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  PAYMENT_RECORDED: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  PAYMENT_DELETED: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
  BILLING_SETTINGS_UPDATED: 'border-sky-500/30 bg-sky-500/10 text-sky-300',
  STREMIO_PASSWORD_REVEALED: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
  STREMIO_ACCOUNT_REGISTERED: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
  STREMIO_ADDONS_SYNCED: 'border-violet-500/30 bg-violet-500/10 text-violet-300',
  MESSAGE_SETTINGS_UPDATED: 'border-sky-500/30 bg-sky-500/10 text-sky-300',
};

export function CustomerStatusBadge({ status }: { status: CustomerStatus }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${CUSTOMER_STATUS_STYLES[status] ?? CUSTOMER_STATUS_STYLES.removed}`}
    >
      {CUSTOMER_STATUS_LABELS[status] ?? status}
    </span>
  );
}

export function PaymentStatusBadge({ status }: { status: PaymentStatus }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${PAYMENT_STATUS_STYLES[status] ?? PAYMENT_STATUS_STYLES.pending}`}
    >
      {PAYMENT_STATUS_LABELS[status] ?? status}
    </span>
  );
}

export function VendorStatusBadge({ status }: { status: string }) {
  const normalized = status.toLowerCase();
  let cls = 'border-zinc-700 bg-zinc-800 text-zinc-300';
  if (normalized === 'active' || normalized === 'approved') {
    cls = 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300';
  } else if (normalized === 'pending') {
    cls = 'border-amber-500/30 bg-amber-500/10 text-amber-300';
  } else if (normalized === 'suspended' || normalized === 'expired') {
    cls = 'border-rose-500/30 bg-rose-500/10 text-rose-300';
  }

  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${cls}`}>
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {status}
    </span>
  );
}

export function AuditActionBadge({ action }: { action: AuditAction }) {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 font-mono text-[11px] font-medium ${AUDIT_ACTION_STYLES[action] ?? 'border-zinc-700 bg-zinc-800 text-zinc-300'}`}
    >
      {action}
    </span>
  );
}
