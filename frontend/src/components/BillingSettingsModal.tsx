import { useEffect, useState, type FormEvent } from 'react';
import { Loader2, Receipt } from 'lucide-react';
import type { BillingSettings, BillingSettingsUpdate, TorBoxPlanTier } from '../lib/types';
import { formatCurrency } from '../lib/format';
import { ModalDialog } from './ModalDialog';

interface BillingSettingsModalProps {
  open: boolean;
  settings: BillingSettings | null;
  activeSeats: number;
  isSaving: boolean;
  onClose: () => void;
  onSave: (payload: BillingSettingsUpdate) => void;
}

const TIER_PRICES: Record<Exclude<TorBoxPlanTier, 'custom'>, number> = {
  essential: 300,
  standard: 500,
  pro: 1000,
};

const VOLUME_TIERS = [
  { range: '0 – 10 seats', discount: '0% off', pct: 0 },
  { range: '11 – 50 seats', discount: '10% off', pct: 10 },
  { range: '51 – 100 seats', discount: '20% off', pct: 20 },
  { range: '101+ seats', discount: '30% off', pct: 30 },
];

export function BillingSettingsModal({
  open,
  settings,
  activeSeats,
  isSaving,
  onClose,
  onSave,
}: BillingSettingsModalProps) {
  const [tier, setTier] = useState<TorBoxPlanTier>('essential');
  const [seatMsrpDollars, setSeatMsrpDollars] = useState('3.00');
  const [defaultCustomerDollars, setDefaultCustomerDollars] = useState('5.00');
  const [snapshotLeadDays, setSnapshotLeadDays] = useState('7');
  const [gracePeriodDays, setGracePeriodDays] = useState('0');

  useEffect(() => {
    if (!open || !settings) return;
    setTier(settings.torbox_plan_tier);
    setSeatMsrpDollars((settings.torbox_seat_msrp_cents / 100).toFixed(2));
    setDefaultCustomerDollars((settings.default_customer_price_cents / 100).toFixed(2));
    setSnapshotLeadDays(String(settings.snapshot_lead_days));
    setGracePeriodDays(String(settings.grace_period_days));
  }, [open, settings]);

  const handleTierChange = (nextTier: TorBoxPlanTier) => {
    setTier(nextTier);
    if (nextTier !== 'custom') {
      setSeatMsrpDollars((TIER_PRICES[nextTier] / 100).toFixed(2));
    }
  };

  const parsedMsrpCents = Math.max(0, Math.round((parseFloat(seatMsrpDollars) || 0) * 100));
  const parsedCustomerCents = Math.max(
    0,
    Math.round((parseFloat(defaultCustomerDollars) || 0) * 100)
  );

  const activeTierIndex =
    activeSeats <= 10 ? 0 : activeSeats <= 50 ? 1 : activeSeats <= 100 ? 2 : 3;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    onSave({
      torbox_plan_tier: tier,
      torbox_seat_msrp_cents: parsedMsrpCents,
      default_customer_price_cents: parsedCustomerCents,
      snapshot_lead_days: Math.max(0, Math.min(30, parseInt(snapshotLeadDays, 10) || 0)),
      grace_period_days: Math.max(0, Math.min(30, parseInt(gracePeriodDays, 10) || 0)),
    });
  };

  return (
    <ModalDialog
      open={open}
      onClose={onClose}
      title="Billing & TorBox Partner Cost Settings"
      subtitle="Configure your TorBox Partner plan tier, default customer seat price, and auto-overdue grace period."
      lightDismiss={!isSaving}
    >
      <form onSubmit={handleSubmit} className="space-y-5">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="bs-tier" className="block text-xs font-medium text-zinc-300">
              TorBox Partner Plan Tier
            </label>
            <select
              id="bs-tier"
              value={tier}
              onChange={(e) => handleTierChange(e.target.value as TorBoxPlanTier)}
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
            >
              <option value="essential">Essential ($3.00 / seat MSRP)</option>
              <option value="standard">Standard ($5.00 / seat MSRP)</option>
              <option value="pro">Pro ($10.00 / seat MSRP)</option>
              <option value="custom">Custom MSRP</option>
            </select>
          </div>

          <div>
            <label htmlFor="bs-msrp" className="block text-xs font-medium text-zinc-300">
              TorBox Seat MSRP ($/mo)
            </label>
            <input
              id="bs-msrp"
              type="number"
              step="0.01"
              min="0"
              required
              disabled={tier !== 'custom'}
              value={seatMsrpDollars}
              onChange={(e) => setSeatMsrpDollars(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 tabular-nums focus:border-violet-500 focus:outline-none disabled:opacity-60"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="bs-default-price" className="block text-xs font-medium text-zinc-300">
              Default Seat Price ($)
            </label>
            <input
              id="bs-default-price"
              type="number"
              step="0.01"
              min="0"
              required
              value={defaultCustomerDollars}
              onChange={(e) => setDefaultCustomerDollars(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 tabular-nums focus:border-violet-500 focus:outline-none"
            />
            <p className="mt-1 text-[11px] text-zinc-500">Pre-filled for new customers</p>
          </div>

          <div>
            <label htmlFor="bs-snapshot-days" className="block text-xs font-medium text-zinc-300">
              Snapshot Lead Days
            </label>
            <input
              id="bs-snapshot-days"
              type="number"
              min="0"
              max="30"
              required
              value={snapshotLeadDays}
              onChange={(e) => setSnapshotLeadDays(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 tabular-nums focus:border-violet-500 focus:outline-none"
            />
            <p className="mt-1 text-[11px] text-zinc-500">TorBox bills 7d before expiry</p>
          </div>

          <div>
            <label htmlFor="bs-grace-days" className="block text-xs font-medium text-zinc-300">
              Overdue Grace Days
            </label>
            <input
              id="bs-grace-days"
              type="number"
              min="0"
              max="30"
              required
              value={gracePeriodDays}
              onChange={(e) => setGracePeriodDays(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 tabular-nums focus:border-violet-500 focus:outline-none"
            />
            <p className="mt-1 text-[11px] text-zinc-500">Days after due date before overdue</p>
          </div>
        </div>

        {/* Official TorBox Partner Volume Discount Reference */}
        <div className="rounded-xl border border-zinc-800 bg-zinc-950/80 p-3.5">
          <div className="flex items-center justify-between text-xs font-medium text-zinc-300">
            <span className="flex items-center gap-1.5">
              <Receipt className="h-3.5 w-3.5 text-violet-400" />
              TorBox Partner Volume Discount Tiers
            </span>
            <span className="text-[11px] text-zinc-500 tabular-nums">
              Current seats: {activeSeats}
            </span>
          </div>
          <div className="mt-2.5 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {VOLUME_TIERS.map((vt, idx) => {
              const effSeat = Math.round((parsedMsrpCents * (100 - vt.pct)) / 100);
              const isCurrent = idx === activeTierIndex;
              return (
                <div
                  key={vt.range}
                  className={`rounded-lg border px-2.5 py-2 text-xs ${
                    isCurrent
                      ? 'border-violet-500/50 bg-violet-500/10 text-violet-200'
                      : 'border-zinc-800 bg-zinc-900/60 text-zinc-400'
                  }`}
                >
                  <div className="font-medium">{vt.range}</div>
                  <div className="mt-0.5 text-[11px] opacity-85">{vt.discount}</div>
                  <div className="mt-1 font-mono text-[11px] tabular-nums">
                    {formatCurrency(effSeat)}/seat
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="flex items-center justify-end gap-2.5 border-t border-zinc-800 pt-4">
          <button
            type="button"
            onClick={onClose}
            disabled={isSaving}
            className="rounded-xl border border-zinc-800 bg-zinc-900 px-4 py-2 text-sm font-medium text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={isSaving}
            className="inline-flex items-center gap-2 rounded-xl bg-violet-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-violet-500 disabled:opacity-60"
          >
            {isSaving && <Loader2 className="h-4 w-4 animate-spin" />}
            Save Settings
          </button>
        </div>
      </form>
    </ModalDialog>
  );
}
