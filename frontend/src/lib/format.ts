export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

export function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  }).format(date);
}

export function formatCountdown(iso: string | null | undefined): {
  label: string;
  daysRemaining: number | null;
  expired: boolean;
} {
  if (!iso) return { label: 'Not set', daysRemaining: null, expired: false };
  const target = new Date(iso).getTime();
  if (Number.isNaN(target)) return { label: 'Invalid date', daysRemaining: null, expired: false };

  const diffMs = target - Date.now();
  if (diffMs <= 0) {
    const daysAgo = Math.abs(Math.floor(diffMs / 86_400_000));
    return {
      label: daysAgo === 0 ? 'Expired today' : `Expired ${daysAgo}d ago`,
      daysRemaining: -daysAgo,
      expired: true,
    };
  }

  const totalHours = Math.floor(diffMs / 3_600_000);
  const days = Math.floor(totalHours / 24);
  const hours = totalHours % 24;

  if (days >= 1) {
    return {
      label: `${days}d ${hours}h left`,
      daysRemaining: days,
      expired: false,
    };
  }
  const minutes = Math.max(1, Math.floor((diffMs % 3_600_000) / 60_000));
  return {
    label: `${hours}h ${minutes}m left`,
    daysRemaining: 0,
    expired: false,
  };
}

export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return 'Never synced';
  const ts = new Date(iso).getTime();
  if (Number.isNaN(ts)) return 'Never synced';
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDays = Math.floor(diffHr / 24);
  return `${diffDays}d ago`;
}

export function formatCurrency(cents: number | null | undefined, currency = 'USD'): string {
  const safeCents = typeof cents === 'number' && Number.isFinite(cents) ? cents : 0;
  try {
    return new Intl.NumberFormat(undefined, {
      style: 'currency',
      currency: currency || 'USD',
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(safeCents / 100);
  } catch {
    return `$${(safeCents / 100).toFixed(2)}`;
  }
}

export function formatBillingCycleShort(cycle: string | null | undefined): string {
  switch (cycle) {
    case 'monthly':
      return 'mo';
    case 'quarterly':
      return 'qtr';
    case 'yearly':
      return 'yr';
    case 'comped':
      return 'comped';
    default:
      return cycle || 'mo';
  }
}

export function formatPaymentMethodLabel(method: string | null | undefined): string {
  switch (method) {
    case 'zelle':
      return 'Zelle';
    case 'venmo':
      return 'Venmo';
    case 'cashapp':
      return 'Cash App';
    case 'paypal':
      return 'PayPal';
    case 'apple_pay':
      return 'Apple Pay';
    case 'cash':
      return 'Cash';
    case 'other':
      return 'Other';
    default:
      return '—';
  }
}

export function formatDueCountdown(iso: string | null | undefined): {
  label: string;
  daysRemaining: number | null;
  overdue: boolean;
  dueSoon: boolean;
} {
  if (!iso) return { label: 'No due date', daysRemaining: null, overdue: false, dueSoon: false };
  const target = new Date(iso).getTime();
  if (Number.isNaN(target)) {
    return { label: 'Invalid date', daysRemaining: null, overdue: false, dueSoon: false };
  }
  const diffMs = target - Date.now();
  if (diffMs < 0) {
    const daysPast = Math.max(1, Math.ceil(Math.abs(diffMs) / 86_400_000));
    return {
      label: `${daysPast}d overdue`,
      daysRemaining: -daysPast,
      overdue: true,
      dueSoon: false,
    };
  }
  const days = Math.floor(diffMs / 86_400_000);
  if (days === 0) {
    return { label: 'Due today', daysRemaining: 0, overdue: false, dueSoon: true };
  }
  return {
    label: `Due in ${days}d`,
    daysRemaining: days,
    overdue: false,
    dueSoon: days <= 7,
  };
}

export function toDateInputValue(iso: string | null | undefined): string {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function fromDateInputValue(value: string): string | null {
  if (!value.trim()) return null;
  // Store at 23:59:59 UTC on the selected calendar day so it doesn't flip overdue prematurely
  return new Date(`${value.trim()}T23:59:59Z`).toISOString();
}

export function generateTvFriendlyPassword(): string {
  const upper = 'ABCDEFGHJKLMNPQRSTUVWXYZ';
  const lower = 'abcdefghjkmnpqrstuvwxyz';
  const digits = '23456789';
  const rand = (charset: string) => {
    const arr = new Uint32Array(1);
    crypto.getRandomValues(arr);
    return charset[arr[0] % charset.length];
  };
  return [0, 1, 2]
    .map(() => `${rand(upper)}${rand(digits)}${rand(lower)}${rand(digits)}`)
    .join('-');
}
