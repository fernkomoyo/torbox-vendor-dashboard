import { useEffect, useState, type FormEvent } from 'react';
import { CalendarCheck, DollarSign, Loader2 } from 'lucide-react';
import type { Customer, PaymentMethod, RecordPaymentPayload } from '../lib/types';
import { formatShortDate, toDateInputValue } from '../lib/format';
import { ModalDialog } from './ModalDialog';

interface RecordPaymentModalProps {
  customer: Customer | null;
  currency?: string;
  isSubmitting: boolean;
  onClose: () => void;
  onSubmit: (customer: Customer, payload: RecordPaymentPayload) => void;
}

const CYCLE_DEFAULT_MONTHS: Record<string, number> = {
  monthly: 1,
  quarterly: 3,
  yearly: 12,
  comped: 0,
};

function previewNextDueDate(
  currentDueIso: string | null,
  paidDateStr: string,
  months: number
): string | null {
  if (months <= 0) return null;
  const paidDate = paidDateStr ? new Date(`${paidDateStr}T12:00:00Z`) : new Date();
  const currentDue = currentDueIso ? new Date(currentDueIso) : null;
  const anchor =
    currentDue && !Number.isNaN(currentDue.getTime()) && currentDue > paidDate
      ? currentDue
      : paidDate;
  const target = new Date(anchor.getTime());
  const day = target.getUTCDate();
  target.setUTCDate(1);
  target.setUTCMonth(target.getUTCMonth() + months);
  const maxDay = new Date(
    Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)
  ).getUTCDate();
  target.setUTCDate(Math.min(day, maxDay));
  return target.toISOString();
}

export function RecordPaymentModal({
  customer,
  isSubmitting,
  onClose,
  onSubmit,
}: RecordPaymentModalProps) {
  const [amountDollars, setAmountDollars] = useState('5.00');
  const [method, setMethod] = useState<PaymentMethod>('zelle');
  const [paidDate, setPaidDate] = useState('');
  const [periodMonths, setPeriodMonths] = useState('1');
  const [advanceDue, setAdvanceDue] = useState(true);
  const [notes, setNotes] = useState('');

  useEffect(() => {
    if (!customer) return;
    setAmountDollars((customer.effective_price_cents / 100).toFixed(2));
    setMethod(customer.payment_method ?? 'zelle');
    setPaidDate(toDateInputValue(new Date().toISOString()));
    const defaultMonths = CYCLE_DEFAULT_MONTHS[customer.billing_cycle] ?? 1;
    setPeriodMonths(String(defaultMonths || 1));
    setAdvanceDue(customer.billing_cycle !== 'comped');
    setNotes('');
  }, [customer]);

  if (!customer) return null;

  const monthsNum = Math.max(0, parseInt(periodMonths, 10) || 0);
  const previewDue = advanceDue
    ? previewNextDueDate(customer.next_payment_due_at, paidDate, monthsNum)
    : null;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const amountCents = Math.max(0, Math.round((parseFloat(amountDollars) || 0) * 100));
    const paidAtIso = paidDate
      ? new Date(`${paidDate}T12:00:00Z`).toISOString()
      : new Date().toISOString();

    onSubmit(customer, {
      amount_cents: amountCents,
      payment_method: method,
      paid_at: paidAtIso,
      period_months: monthsNum,
      advance_due_date: advanceDue,
      notes: notes.trim() || null,
    });
  };

  return (
    <ModalDialog
      open={Boolean(customer)}
      onClose={onClose}
      title={`Record Payment — ${customer.full_name}`}
      subtitle={`${customer.email} · Logs payment to ledger, marks Paid, and advances their renewal date.`}
      lightDismiss={!isSubmitting}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="rp-amount" className="block text-xs font-medium text-zinc-300">
              Amount Received ($) *
            </label>
            <div className="relative mt-1.5">
              <DollarSign className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-500" />
              <input
                id="rp-amount"
                type="number"
                step="0.01"
                min="0"
                required
                autoFocus
                value={amountDollars}
                onChange={(e) => setAmountDollars(e.target.value)}
                className="w-full rounded-xl border border-zinc-800 bg-zinc-950 py-2 pr-3 pl-8 text-sm text-zinc-100 tabular-nums focus:border-emerald-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label htmlFor="rp-method" className="block text-xs font-medium text-zinc-300">
              Payment Method
            </label>
            <select
              id="rp-method"
              value={method}
              onChange={(e) => setMethod(e.target.value as PaymentMethod)}
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
            >
              <option value="zelle">Zelle</option>
              <option value="venmo">Venmo</option>
              <option value="cashapp">Cash App</option>
              <option value="paypal">PayPal</option>
              <option value="apple_pay">Apple Pay</option>
              <option value="cash">Cash</option>
              <option value="other">Other</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="rp-date" className="block text-xs font-medium text-zinc-300">
              Payment Date
            </label>
            <input
              id="rp-date"
              type="date"
              required
              value={paidDate}
              onChange={(e) => setPaidDate(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 tabular-nums focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="rp-months" className="block text-xs font-medium text-zinc-300">
              Covers Period
            </label>
            <select
              id="rp-months"
              value={periodMonths}
              onChange={(e) => setPeriodMonths(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
            >
              <option value="1">1 Month (Monthly)</option>
              <option value="3">3 Months (Quarterly)</option>
              <option value="6">6 Months (Semi-Annual)</option>
              <option value="12">12 Months (Yearly)</option>
            </select>
          </div>
        </div>

        <label className="flex items-start gap-2.5 rounded-xl border border-zinc-800 bg-zinc-950/70 p-3 text-xs text-zinc-300">
          <input
            type="checkbox"
            checked={advanceDue}
            onChange={(e) => setAdvanceDue(e.target.checked)}
            className="mt-0.5 rounded border-zinc-700 bg-zinc-900 text-emerald-500 focus:ring-emerald-500"
          />
          <span>
            <strong className="text-zinc-100">
              Advance next payment due date (+{monthsNum} {monthsNum === 1 ? 'month' : 'months'})
            </strong>
            {previewDue && (
              <span className="mt-0.5 flex items-center gap-1 text-emerald-300">
                <CalendarCheck className="h-3.5 w-3.5" />
                New renewal date: {formatShortDate(previewDue)}
              </span>
            )}
          </span>
        </label>

        <div>
          <label htmlFor="rp-notes" className="block text-xs font-medium text-zinc-300">
            Note <span className="text-zinc-500">(optional)</span>
          </label>
          <input
            id="rp-notes"
            type="text"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="e.g. Zelle ref #4821, paid 2 days early"
            className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500 focus:outline-none"
          />
        </div>

        <div className="flex items-center justify-end gap-2.5 border-t border-zinc-800 pt-4">
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            className="rounded-xl border border-zinc-800 bg-zinc-900 px-4 py-2 text-sm font-medium text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={isSubmitting}
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-emerald-500 disabled:opacity-60"
          >
            {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
            Record Payment
          </button>
        </div>
      </form>
    </ModalDialog>
  );
}
