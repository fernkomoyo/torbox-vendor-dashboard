import {
  Users,
  Shield,
  CalendarClock,
  AlertTriangle,
  RefreshCw,
  Gauge,
} from 'lucide-react';
import type { DashboardOverview } from '../lib/types';
import { formatCountdown, formatDateTime, formatRelativeTime } from '../lib/format';
import { VendorStatusBadge } from './StatusBadge';

interface OverviewCardsProps {
  overview: DashboardOverview | undefined;
  isLoading: boolean;
  isSyncing: boolean;
  onSync: (backfillTokens: boolean) => void;
}

export function OverviewCards({ overview, isLoading, isSyncing, onSync }: OverviewCardsProps) {
  const vendor = overview?.vendor;
  const currentUsers = vendor?.current_users ?? overview?.active_customers ?? 0;
  const usersAllowed = vendor?.users_allowed ?? 0;
  const capacityPct = usersAllowed > 0 ? Math.min(100, Math.round((currentUsers / usersAllowed) * 100)) : 0;
  const countdown = formatCountdown(vendor?.paid_until);
  const writesRemaining = overview?.rate_limiter?.writes_remaining_this_hour ?? 15;
  const writeLimit = overview?.rate_limiter?.write_limit_per_hour ?? 15;

  return (
    <section aria-label="Vendor overview" className="space-y-4">
      {overview?.mock_mode && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
          <span>
            <strong>Mock Mode Enabled:</strong> Responses are simulated locally (`TORBOX_MOCK_MODE=true`).
            Disable it and configure `TORBOX_VENDOR_API_KEY` for live TorBox syncing.
          </span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {/* 1. Active Users Capacity */}
        <div className="rounded-2xl border border-zinc-800/90 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-zinc-400">
            <span>Active Pool Users</span>
            <Users className="h-4 w-4 text-violet-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-1.5 tabular-nums">
            <span className="text-2xl font-semibold text-zinc-100">
              {isLoading ? '—' : currentUsers}
            </span>
            <span className="text-sm text-zinc-500">/ {usersAllowed || '—'}</span>
          </div>
          <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-zinc-800">
            <div
              className={`h-full rounded-full transition-all ${
                capacityPct >= 90 ? 'bg-rose-500' : capacityPct >= 75 ? 'bg-amber-400' : 'bg-violet-500'
              }`}
              style={{ width: `${capacityPct}%` }}
            />
          </div>
          <p className="mt-2 text-xs text-zinc-500">
            {vendor
              ? vendor.can_register_new
                ? 'New registrations enabled'
                : 'Registrations currently disabled'
              : 'Run sync to load vendor quota'}
          </p>
        </div>

        {/* 2. Vendor Plan & Status */}
        <div className="rounded-2xl border border-zinc-800/90 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-zinc-400">
            <span>Vendor Plan Status</span>
            <Shield className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <span className="text-xl font-semibold text-zinc-100">
              {vendor?.plan_name ?? 'Not Synced'}
            </span>
            <VendorStatusBadge status={vendor?.vendor_status ?? 'unknown'} />
          </div>
          <p className="mt-3 text-xs text-zinc-500">
            Vouchers: {vendor?.can_generate_vouchers ? 'Enabled' : 'Disabled'}
          </p>
        </div>

        {/* 3. Paid Until Countdown */}
        <div className="rounded-2xl border border-zinc-800/90 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-zinc-400">
            <span>Vendor Paid Until</span>
            <CalendarClock className="h-4 w-4 text-sky-400" />
          </div>
          <div
            className={`mt-2 text-2xl font-semibold tabular-nums ${
              countdown.expired
                ? 'text-rose-400'
                : countdown.daysRemaining !== null && countdown.daysRemaining <= 7
                  ? 'text-amber-300'
                  : 'text-zinc-100'
            }`}
          >
            {isLoading ? '—' : countdown.label}
          </div>
          <p className="mt-3 text-xs text-zinc-500">
            {vendor?.paid_until ? formatDateTime(vendor.paid_until) : 'Sync to fetch renewal date'}
          </p>
        </div>

        {/* 4. Expiring Soon (next 7 days) */}
        <div className="rounded-2xl border border-zinc-800/90 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-zinc-400">
            <span>Expiring ({overview?.expiring_soon_days ?? 7}d)</span>
            <AlertTriangle className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2 tabular-nums">
            <span className="text-2xl font-semibold text-zinc-100">
              {isLoading ? '—' : overview?.expiring_soon_count ?? 0}
            </span>
            {(overview?.unpaid_count ?? 0) > 0 && (
              <span className="text-xs font-medium text-amber-300">
                · {overview?.unpaid_count} unpaid
              </span>
            )}
          </div>
          <p className="mt-3 text-xs text-zinc-500">
            {overview?.expired_count ?? 0} expired · {overview?.removed_count ?? 0} removed
          </p>
        </div>

        {/* 5. Sync Control & Rate Limiter */}
        <div className="flex flex-col justify-between rounded-2xl border border-zinc-800/90 bg-zinc-900/60 p-4">
          <div>
            <div className="flex items-center justify-between text-xs font-medium text-zinc-400">
              <span>TorBox Sync Cache</span>
              <Gauge className="h-4 w-4 text-zinc-400" />
            </div>
            <p className="mt-1.5 text-sm font-medium text-zinc-200">
              {formatRelativeTime(vendor?.last_synced_at)}
            </p>
            <p className="mt-0.5 text-[11px] text-zinc-500 tabular-nums">
              Write quota: {writesRemaining}/{writeLimit} left this hour
            </p>
          </div>
          <div className="mt-3 flex items-center gap-2">
            <button
              type="button"
              onClick={() => onSync(false)}
              disabled={isSyncing}
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-violet-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-violet-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isSyncing ? 'animate-spin' : ''}`} />
              <span>{isSyncing ? 'Syncing…' : 'Sync Now'}</span>
            </button>
            <button
              type="button"
              onClick={() => onSync(true)}
              disabled={isSyncing}
              title="Sync accounts and backfill missing encrypted customer API tokens (1.1s/req)"
              className="rounded-lg border border-zinc-700 bg-zinc-800/80 px-2.5 py-1.5 text-[11px] font-medium text-zinc-300 transition hover:bg-zinc-800 hover:text-white disabled:cursor-not-allowed disabled:opacity-60"
            >
              +Keys
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
