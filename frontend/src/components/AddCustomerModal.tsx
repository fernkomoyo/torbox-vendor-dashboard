import { useEffect, useState, type FormEvent } from 'react';
import {
  Check,
  Copy,
  ExternalLink,
  KeyRound,
  Loader2,
  Send,
  ShieldAlert,
  Sparkles,
  Tv,
  Wand2,
} from 'lucide-react';
import type {
  AddonTemplate,
  BillingCycle,
  Customer,
  PaymentMethod,
  PaymentStatus,
  ProvisionCustomerPayload,
  ProvisionCustomerResponse,
} from '../lib/types';
import { generateTvFriendlyPassword } from '../lib/format';
import { ModalDialog } from './ModalDialog';

interface AddCustomerModalProps {
  open: boolean;
  templates: AddonTemplate[];
  defaultPriceCents?: number;
  isSubmitting: boolean;
  result: ProvisionCustomerResponse | null;
  errorMessage: string | null;
  onClose: () => void;
  onSubmit: (payload: ProvisionCustomerPayload) => void;
  onLaunchStremioSync?: (customer: Customer) => void;
  onCopyWelcomeMessage?: (customer: Customer) => void;
}

export function AddCustomerModal({
  open,
  templates,
  defaultPriceCents = 500,
  isSubmitting,
  result,
  errorMessage,
  onClose,
  onSubmit,
  onLaunchStremioSync,
  onCopyWelcomeMessage,
}: AddCustomerModalProps) {
  const defaultTemplate = templates.find((t) => t.is_default) ?? templates[0];

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [stremioEmail, setStremioEmail] = useState('');
  const [stremioPassword, setStremioPassword] = useState('');
  const [paymentStatus, setPaymentStatus] = useState<PaymentStatus>('paid');
  const [billingCycle, setBillingCycle] = useState<BillingCycle>('monthly');
  const [priceDollars, setPriceDollars] = useState((defaultPriceCents / 100).toFixed(2));
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod | ''>('zelle');
  const [recordInitialPayment, setRecordInitialPayment] = useState(true);
  const [templateId, setTemplateId] = useState<string>('');
  const [notes, setNotes] = useState('');
  const [copiedField, setCopiedField] = useState<string | null>(null);

  useEffect(() => {
    if (open && !result) {
      setPriceDollars((defaultPriceCents / 100).toFixed(2));
    }
  }, [open, result, defaultPriceCents]);

  const resetAndClose = () => {
    setFullName('');
    setEmail('');
    setStremioEmail('');
    setStremioPassword('');
    setPaymentStatus('paid');
    setBillingCycle('monthly');
    setPriceDollars((defaultPriceCents / 100).toFixed(2));
    setPaymentMethod('zelle');
    setRecordInitialPayment(true);
    setTemplateId('');
    setNotes('');
    setCopiedField(null);
    onClose();
  };

  const handleCycleChange = (next: BillingCycle) => {
    setBillingCycle(next);
    if (next === 'comped') {
      setPaymentStatus('comped');
      setPriceDollars('0.00');
    } else if (paymentStatus === 'comped') {
      setPaymentStatus('paid');
      setPriceDollars((defaultPriceCents / 100).toFixed(2));
    }
  };

  const handlePaymentStatusChange = (next: PaymentStatus) => {
    setPaymentStatus(next);
    if (next === 'comped') {
      setBillingCycle('comped');
      setPriceDollars('0.00');
    } else if (billingCycle === 'comped') {
      setBillingCycle('monthly');
      setPriceDollars((defaultPriceCents / 100).toFixed(2));
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const isComped = billingCycle === 'comped' || paymentStatus === 'comped';
    const parsedPriceCents = isComped
      ? 0
      : Math.max(0, Math.round((parseFloat(priceDollars) || 0) * 100));

    onSubmit({
      full_name: fullName.trim(),
      email: email.trim(),
      stremio_email: stremioEmail.trim() || null,
      stremio_password: stremioPassword.trim() || null,
      payment_status: paymentStatus,
      billing_cycle: billingCycle,
      price_cents: parsedPriceCents,
      payment_method: isComped ? null : paymentMethod || null,
      record_initial_payment: !isComped && paymentStatus === 'paid' && recordInitialPayment,
      template_id: templateId || defaultTemplate?.id || null,
      notes: notes.trim() || null,
    });
  };

  const copyValue = async (key: string, value: string) => {
    await navigator.clipboard.writeText(value);
    setCopiedField(key);
    window.setTimeout(() => setCopiedField(null), 2000);
  };

  return (
    <ModalDialog
      open={open}
      onClose={resetAndClose}
      title={result ? 'Customer Provisioned' : 'Add & Provision Customer'}
      subtitle={
        result
          ? 'Save these one-time setup details now. The generated password will not be shown again.'
          : 'Registers the user in TorBox, encrypts their API token, and builds their Stremio addon link.'
      }
      lightDismiss={!isSubmitting && !result}
    >
      {result ? (
        <div className="space-y-4">
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-sm text-emerald-200">
            <strong>{result.customer.full_name}</strong> ({result.customer.email}) is now active in
            your vendor pool.
          </div>

          {result.warnings.length > 0 && (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
              <ul className="list-disc space-y-1 pl-4">
                {result.warnings.map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          {/* One-time generated password */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-4">
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-zinc-400 uppercase">
                <KeyRound className="h-3.5 w-3.5 text-amber-400" />
                TorBox Password (One-Time View)
              </span>
              {result.generated_password && (
                <button
                  type="button"
                  onClick={() => copyValue('password', result.generated_password!)}
                  className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs text-zinc-200 hover:bg-zinc-800"
                >
                  {copiedField === 'password' ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                  {copiedField === 'password' ? 'Copied' : 'Copy'}
                </button>
              )}
            </div>
            {result.generated_password ? (
              <div className="mt-2 rounded-lg bg-zinc-900 px-3 py-2 font-mono text-sm text-amber-200 select-all">
                {result.generated_password}
              </div>
            ) : (
              <p className="mt-2 text-xs text-zinc-400">
                {result.account_existed
                  ? 'Account already existed on TorBox (ALREADY_SET). Their existing password remains unchanged.'
                  : 'TorBox did not return a plaintext password for this account.'}
              </p>
            )}
          </div>

          {/* Ready-to-use Stremio Addon Setup URL */}
          {result.addon_setup_url && (
            <div className="rounded-xl border border-violet-500/30 bg-violet-500/5 p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-violet-300 uppercase">
                  <Sparkles className="h-3.5 w-3.5" />
                  Stremio Addon Setup URL ({result.template_name || 'Default'})
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => copyValue('addon', result.addon_setup_url!)}
                    className="inline-flex items-center gap-1 rounded-md bg-violet-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-violet-500"
                  >
                    {copiedField === 'addon' ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                    {copiedField === 'addon' ? 'Copied!' : 'Copy URL'}
                  </button>
                  {result.stremio_deep_link && (
                    <a
                      href={result.stremio_deep_link}
                      className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-900 px-2.5 py-1 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                      Stremio
                    </a>
                  )}
                </div>
              </div>
              <div className="mt-2 break-all rounded-lg bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-200 select-all">
                {result.addon_setup_url}
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
            <p className="flex items-center gap-1.5 text-xs text-zinc-500">
              <ShieldAlert className="h-3.5 w-3.5 text-zinc-400" />
              API token is stored encrypted with Fernet AES.
            </p>
            <div className="flex flex-wrap items-center gap-2">
              {onLaunchStremioSync && (
                <button
                  type="button"
                  onClick={() => {
                    const cust = result.customer;
                    resetAndClose();
                    onLaunchStremioSync(cust);
                  }}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-violet-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-violet-500"
                >
                  <Tv className="h-3.5 w-3.5" />
                  Setup Stremio &amp; Push Addons
                </button>
              )}
              {onCopyWelcomeMessage && result.customer.has_stremio_password && (
                <button
                  type="button"
                  onClick={() => onCopyWelcomeMessage(result.customer)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-violet-500/40 bg-violet-500/15 px-3 py-2 text-xs font-semibold text-violet-200 transition hover:bg-violet-500/25"
                >
                  <Send className="h-3.5 w-3.5" />
                  Copy Welcome
                </button>
              )}
              <button
                type="button"
                onClick={resetAndClose}
                className="rounded-xl bg-zinc-100 px-4 py-2 text-sm font-semibold text-zinc-950 transition hover:bg-white"
              >
                Done
              </button>
            </div>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          {errorMessage && (
            <div role="alert" className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-200">
              {errorMessage}
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="prov-name" className="block text-xs font-medium text-zinc-300">
                Customer Name *
              </label>
              <input
                id="prov-name"
                type="text"
                required
                autoFocus
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Customer full name"
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="prov-email" className="block text-xs font-medium text-zinc-300">
                TorBox Email *
              </label>
              <input
                id="prov-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="customer@domain.com"
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="prov-stremio" className="block text-xs font-medium text-zinc-300">
                Stremio Email <span className="text-zinc-500">(optional)</span>
              </label>
              <input
                id="prov-stremio"
                type="email"
                value={stremioEmail}
                onChange={(e) => setStremioEmail(e.target.value)}
                placeholder="Same as TorBox email"
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>

            <div>
              <div className="flex items-center justify-between">
                <label htmlFor="prov-stremio-pw" className="block text-xs font-medium text-zinc-300">
                  Stremio Password
                </label>
                <button
                  type="button"
                  onClick={() => setStremioPassword(generateTvFriendlyPassword())}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-violet-400 hover:text-violet-300"
                >
                  <Wand2 className="h-3 w-3" />
                  Generate
                </button>
              </div>
              <input
                id="prov-stremio-pw"
                type="text"
                value={stremioPassword}
                onChange={(e) => setStremioPassword(e.target.value)}
                placeholder="Encrypted in vault"
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-sm text-zinc-100 placeholder:font-sans placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="prov-payment" className="block text-xs font-medium text-zinc-300">
                Payment Status
              </label>
              <select
                id="prov-payment"
                value={paymentStatus}
                onChange={(e) => handlePaymentStatusChange(e.target.value as PaymentStatus)}
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
              >
                <option value="paid">Paid</option>
                <option value="pending">Pending</option>
                <option value="overdue">Overdue</option>
                <option value="comped">Comped (Friend/Free)</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="prov-cycle" className="block text-xs font-medium text-zinc-300">
                Billing Cycle
              </label>
              <select
                id="prov-cycle"
                value={billingCycle}
                onChange={(e) => handleCycleChange(e.target.value as BillingCycle)}
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
              >
                <option value="monthly">Monthly</option>
                <option value="quarterly">Quarterly (3 mo)</option>
                <option value="yearly">Yearly (12 mo)</option>
                <option value="comped">Comped (Free)</option>
              </select>
            </div>

            <div>
              <label htmlFor="prov-price" className="block text-xs font-medium text-zinc-300">
                Price ($)
              </label>
              <input
                id="prov-price"
                type="number"
                step="0.01"
                min="0"
                disabled={billingCycle === 'comped'}
                value={priceDollars}
                onChange={(e) => setPriceDollars(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 tabular-nums focus:border-violet-500 focus:outline-none disabled:opacity-50"
              />
            </div>

            <div>
              <label htmlFor="prov-method" className="block text-xs font-medium text-zinc-300">
                Payment Method
              </label>
              <select
                id="prov-method"
                disabled={billingCycle === 'comped'}
                value={paymentMethod}
                onChange={(e) => setPaymentMethod(e.target.value as PaymentMethod | '')}
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none disabled:opacity-50"
              >
                <option value="">Not set</option>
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

          {paymentStatus === 'paid' && billingCycle !== 'comped' && (
            <label className="flex items-center gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/5 px-3 py-2 text-xs text-emerald-200">
              <input
                type="checkbox"
                checked={recordInitialPayment}
                onChange={(e) => setRecordInitialPayment(e.target.checked)}
                className="rounded border-zinc-700 bg-zinc-900 text-emerald-500 focus:ring-emerald-500"
              />
              <span>Log initial payment in ledger &amp; automatically set next renewal due date</span>
            </label>
          )}

          {templates.length > 0 && (
            <div>
              <label htmlFor="prov-template" className="block text-xs font-medium text-zinc-300">
                Stremio Addon URL Template
              </label>
              <select
                id="prov-template"
                value={templateId || defaultTemplate?.id || ''}
                onChange={(e) => setTemplateId(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
              >
                {templates.map((tpl) => (
                  <option key={tpl.id} value={tpl.id}>
                    {tpl.name} {tpl.is_default ? '(Default)' : ''}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div>
            <label htmlFor="prov-notes" className="block text-xs font-medium text-zinc-300">
              Notes <span className="text-zinc-500">(optional)</span>
            </label>
            <textarea
              id="prov-notes"
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g. Apple TV + Firestick setup, Venmo monthly"
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
            />
          </div>

          <div className="flex items-center justify-end gap-2.5 border-t border-zinc-800 pt-4">
            <button
              type="button"
              onClick={resetAndClose}
              disabled={isSubmitting}
              className="rounded-xl border border-zinc-800 bg-zinc-900 px-4 py-2 text-sm font-medium text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="inline-flex items-center gap-2 rounded-xl bg-violet-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-violet-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>{isSubmitting ? 'Provisioning (rate-limited)…' : 'Provision Customer'}</span>
            </button>
          </div>
        </form>
      )}
    </ModalDialog>
  );
}
