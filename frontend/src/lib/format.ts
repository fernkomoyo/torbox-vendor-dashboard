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
