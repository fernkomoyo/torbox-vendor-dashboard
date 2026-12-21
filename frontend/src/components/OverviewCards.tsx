import {
  Users,
  Shield,
  CalendarClock,
  AlertTriangle,
  RefreshCw,
  Gauge,
  DollarSign,
  Wallet,
  Receipt,
  TrendingUp,
  SlidersHorizontal,
} from 'lucide-react';
import type { DashboardOverview } from '../lib/types';
import {
  formatCountdown,
  formatCurrency,
  formatDateTime,
  formatRelativeTime,
  formatShortDate,
} from '../lib/format';
import { VendorStatusBadge } from './StatusBadge';

interface OverviewCardsProps {
  overview: DashboardOverview | undefined;
  isLoading: boolean;
  isSyncing: boolean;
  onSync: (backfillTokens: boolean) => void;
  onOpenBillingSettings: () => void;
  onFilterOverdue?: () => void;
}

export function OverviewCards({
  overview,
  isLoading,
  isSyncing,
  onSync,
  onOpenBillingSettings,
  onFilterOverdue,
}: OverviewCardsProps) {
  const vendor = overview?.vendor;
  const billing = overview?.billing;
  const currency = billing?.currency ?? 'USD';

  const currentUsers = vendor?.current_users ?? overview?.active_customers ?? 0;
  const usersAllowed = vendor?.users_allowed ?? 0;
  const capacityPct =
    usersAllowed > 0 ? Math.min(100, Math.round((currentUsers / usersAllowed) * 100)) : 0;
  const countdown = formatCountdown(vendor?.paid_until);
  const snapshotCountdown = formatCountdown(billing?.next_snapshot_at);
  const writesRemaining = overview?.rate_limiter?.writes_remaining_this_hour ?? 15;
  const writeLimit = overview?.rate_limiter?.write_limit_per_hour ?? 15;

  const showSnapshotPruneAlert =
    billing &&
    billing.overdue_count > 0 &&
    billing.next_snapshot_at &&
    (snapshotCountdown.expired ||
      (snapshotCountdown.daysRemaining !== null && snapshotCountdown.daysRemaining <= 10));

  return (
    <section aria-label="Vendor overview" className="space-y-4">
      {overview?.mock_mode && (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
          <span>
            <strong>Mock Mode Enabled:</strong> Responses are simulated locally
            (`TORBOX_MOCK_MODE=true`). Disable it and configure `TORBOX_VENDOR_API_KEY` for live
            TorBox syncing.
          </span>
        </div>
      )}

      {showSnapshotPruneAlert && billing && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-500/35 bg-rose-500/10 px-4 py-3 text-xs text-rose-100">
          <div className="flex items-center gap-2.5">
            <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
            <span>
              <strong>TorBox Billing Snapshot {snapshotCountdown.expired ? 'Reached' : `in ${snapshotCountdown.label}`}:</strong>{' '}
              You have <strong>{billing.overdue_count} overdue</strong>{' '}
              {billing.overdue_count === 1 ? 'customer' : 'customers'} ({formatCurrency(billing.unpaid_overdue_cents, currency)} owed).
              {billing.potential_snapshot_savings_cents > 0 && (
                <>
                  {' '}
                  Removing unpaid seats before {formatShortDate(billing.next_snapshot_at)} saves{' '}
                  <strong>{formatCurrency(billing.potential_snapshot_savings_cents, currency)}</strong> on your next TorBox invoice.
                </>
              )}
            </span>
          </div>
          {onFilterOverdue && (
            <button
              type="button"
              onClick={onFilterOverdue}
              className="shrink-0 rounded-lg border border-rose-400/40 bg-rose-500/20 px-3 py-1 text-xs font-semibold text-rose-100 transition hover:bg-rose-500/30"
            >
              View Overdue
            </button>
          )}
        </div>
      )}

      {/* Row 1: TorBox Pool & Sync Status */}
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
                capacityPct >= 90
                  ? 'bg-rose-500'
                  : capacityPct >= 75
                    ? 'bg-amber-400'
                    : 'bg-violet-500'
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

        {/* 3. Paid Until & 7-Day Snapshot Countdown */}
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
          <p className="mt-2 text-xs text-zinc-500">
            {billing?.next_snapshot_at ? (
              <>
                Snapshot: <span className="text-zinc-300">{formatShortDate(billing.next_snapshot_at)}</span>{' '}
                ({billing.settings.snapshot_lead_days}d prior)
              </>
            ) : vendor?.paid_until ? (
              formatDateTime(vendor.paid_until)
            ) : (
              'Sync to fetch renewal date'
            )}
          </p>
        </div>

        {/* 4. Renewals & Overdue */}
        <div className="rounded-2xl border border-zinc-800/90 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-zinc-400">
            <span>Renewals &amp; Attention</span>
            <AlertTriangle className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2 tabular-nums">
            <span
              className={`text-2xl font-semibold ${
                (billing?.overdue_count ?? 0) > 0 ? 'text-rose-400' : 'text-zinc-100'
              }`}
            >
              {isLoading ? '—' : billing?.overdue_count ?? 0}
            </span>
            <span className="text-xs text-zinc-400">overdue</span>
            {(billing?.due_soon_count ?? 0) > 0 && (
              <span className="text-xs font-medium text-amber-300">
                · {billing?.due_soon_count} due ≤7d
              </span>
            )}
          </div>
          <p className="mt-3 text-xs text-zinc-500">
            {overview?.unpaid_count ?? 0} unpaid total · {overview?.removed_count ?? 0} removed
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

      {/* Row 2: Revenue, TorBox Partner Invoice & Net Profit */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {/* 1. Monthly Recurring Revenue (MRR) */}
        <div className="rounded-2xl border border-zinc-800/90 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-zinc-400">
            <span>Monthly Recurring (MRR)</span>
            <DollarSign className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-zinc-100 tabular-nums">
            {isLoading || !billing ? '—' : formatCurrency(billing.mrr_cents, currency)}
          </div>
          <p className="mt-2 text-xs text-zinc-500 tabular-nums">
            {billing
              ? `${billing.paying_customers_count} paying · ${billing.comped_customers_count} comped`
              : 'Loading billing summary…'}
          </p>
        </div>

        {/* 2. Collected This Month & Unpaid */}
        <div className="rounded-2xl border border-zinc-800/90 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-zinc-400">
            <span>Collected This Month</span>
            <Wallet className="h-4 w-4 text-sky-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2 tabular-nums">
            <span className="text-2xl font-semibold text-zinc-100">
              {isLoading || !billing
                ? '—'
                : formatCurrency(billing.collected_this_month_cents, currency)}
            </span>
            {billing && billing.unpaid_overdue_cents > 0 && (
              <span className="text-xs font-medium text-rose-300">
                · {formatCurrency(billing.unpaid_overdue_cents, currency)} unpaid
              </span>
            )}
          </div>
          <p className="mt-2 text-xs text-zinc-500 tabular-nums">
            {billing
              ? `All-time logged: ${formatCurrency(billing.collected_total_cents, currency)}`
              : '—'}
          </p>
        </div>

        {/* 3. Est. Next TorBox Invoice (with Volume Discount Tiers) */}
        <div className="rounded-2xl border border-zinc-800/90 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-zinc-400">
            <span className="flex items-center gap-1.5">
              <span>Est. Next TorBox Invoice</span>
              {billing && billing.torbox_invoice.discount_percent > 0 && (
                <span className="rounded-full border border-violet-500/30 bg-violet-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-violet-300">
                  -{billing.torbox_invoice.discount_percent}%
                </span>
              )}
            </span>
            <button
              type="button"
              onClick={onOpenBillingSettings}
              title="Configure TorBox Partner tier & default pricing"
              className="rounded-md p-1 text-zinc-400 transition hover:bg-zinc-800 hover:text-zinc-100"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="mt-2 flex items-baseline gap-2 tabular-nums">
            <span className="text-2xl font-semibold text-zinc-100">
              {isLoading || !billing
                ? '—'
                : formatCurrency(billing.torbox_invoice.estimated_invoice_cents, currency)}
            </span>
            {billing && (
              <span className="text-xs text-zinc-400">
                ({billing.torbox_invoice.billable_seats} ×{' '}
                {formatCurrency(billing.torbox_invoice.effective_seat_cost_cents, currency)})
              </span>
            )}
          </div>
          <p className="mt-2 flex items-center gap-1 text-xs text-zinc-500">
            <Receipt className="h-3 w-3 shrink-0" />
            {billing ? (
              billing.torbox_invoice.next_tier_seats_needed !== null ? (
                <span>
                  +{billing.torbox_invoice.next_tier_seats_needed} seats for{' '}
                  {billing.torbox_invoice.next_tier_discount_percent}% tier
                </span>
              ) : (
                <span>Max 30% partner discount active</span>
              )
            ) : (
              <span>—</span>
            )}
          </p>
        </div>

        {/* 4. Estimated Net Profit / mo */}
        <div className="rounded-2xl border border-zinc-800/90 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-xs font-medium text-zinc-400">
            <span>Est. Net Profit / mo</span>
            <TrendingUp
              className={`h-4 w-4 ${
                (billing?.net_profit_mrr_cents ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
              }`}
            />
          </div>
          <div
            className={`mt-2 text-2xl font-semibold tabular-nums ${
              !billing
                ? 'text-zinc-100'
                : billing.net_profit_mrr_cents >= 0
                  ? 'text-emerald-400'
                  : 'text-rose-400'
            }`}
          >
            {isLoading || !billing
              ? '—'
              : `${billing.net_profit_mrr_cents >= 0 ? '+' : ''}${formatCurrency(billing.net_profit_mrr_cents, currency)}`}
          </div>
          <p className="mt-2 text-xs text-zinc-500 tabular-nums">
            {billing
              ? `Cash net this month: ${billing.net_profit_collected_cents >= 0 ? '+' : ''}${formatCurrency(billing.net_profit_collected_cents, currency)}`
              : 'MRR minus estimated TorBox invoice'}
          </p>
        </div>
      </div>
    </section>
  );
}
