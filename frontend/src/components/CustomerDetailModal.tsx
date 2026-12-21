import { useEffect, useState, type FormEvent } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BellRing,
  Check,
  Copy,
  DollarSign,
  ExternalLink,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Receipt,
  RefreshCw,
  Send,
  ShieldAlert,
  Trash2,
  Tv,
  Wand2,
} from 'lucide-react';
import { api } from '../lib/api';
import {
  formatBillingCycleShort,
  formatCurrency,
  formatDateTime,
  formatDueCountdown,
  formatPaymentMethodLabel,
  formatShortDate,
  fromDateInputValue,
  generateTvFriendlyPassword,
  toDateInputValue,
} from '../lib/format';
import type {
  AddonTemplate,
  AddonUrlResponse,
  BillingCycle,
  Customer,
  PaymentMethod,
  PaymentStatus,
  UpdateCustomerPayload,
} from '../lib/types';
import { ModalDialog } from './ModalDialog';
import { CustomerStatusBadge, PaymentStatusBadge } from './StatusBadge';
import { useToast } from './Toast';

interface CustomerDetailModalProps {
  customer: Customer | null;
  templates: AddonTemplate[];
  currency?: string;
  onClose: () => void;
  onUpdated: (customer: Customer) => void;
  onRecordPayment: (customer: Customer) => void;
  onSyncStremio: (customer: Customer) => void;
  onCopyWelcomeMessage: (customer: Customer) => void;
  onCopyRenewalMessage: (customer: Customer) => void;
}

export function CustomerDetailModal({
  customer,
  templates,
  currency = 'USD',
  onClose,
  onUpdated,
  onRecordPayment,
  onSyncStremio,
  onCopyWelcomeMessage,
  onCopyRenewalMessage,
}: CustomerDetailModalProps) {
  const { notify } = useToast();
  const queryClient = useQueryClient();
  const [fullName, setFullName] = useState('');
  const [stremioEmail, setStremioEmail] = useState('');
  const [stremioPasswordInput, setStremioPasswordInput] = useState('');
  const [stremioNotes, setStremioNotes] = useState('');
  const [paymentStatus, setPaymentStatus] = useState<PaymentStatus>('paid');
  const [billingCycle, setBillingCycle] = useState<BillingCycle>('monthly');
  const [priceDollars, setPriceDollars] = useState('');
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod | ''>('');
  const [nextDueDate, setNextDueDate] = useState('');
  const [notes, setNotes] = useState('');
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>('');

  const [saving, setSaving] = useState(false);
  const [deletingPaymentId, setDeletingPaymentId] = useState<string | null>(null);
  const [generatingUrl, setGeneratingUrl] = useState(false);
  const [generatedAddon, setGeneratedAddon] = useState<AddonUrlResponse | null>(null);
  const [revealingToken, setRevealingToken] = useState(false);
  const [revealedToken, setRevealedToken] = useState<string | null>(null);
  const [revealingStremioPw, setRevealingStremioPw] = useState(false);
  const [revealedStremioPw, setRevealedStremioPw] = useState<string | null>(null);
  const [refreshingToken, setRefreshingToken] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const paymentsQuery = useQuery({
    queryKey: ['customer-payments', customer?.id],
    queryFn: () => api.listCustomerPayments(customer!.id),
    enabled: Boolean(customer?.id),
  });

  useEffect(() => {
    if (!customer) return;
    setFullName(customer.full_name);
    setStremioEmail(customer.stremio_email ?? '');
    setStremioPasswordInput('');
    setStremioNotes(customer.stremio_notes ?? '');
    setPaymentStatus(customer.payment_status);
    setBillingCycle(customer.billing_cycle);
    setPriceDollars(
      customer.price_cents !== null ? (customer.price_cents / 100).toFixed(2) : ''
    );
    setPaymentMethod(customer.payment_method ?? '');
    setNextDueDate(toDateInputValue(customer.next_payment_due_at));
    setNotes(customer.notes ?? '');
    const def = templates.find((t) => t.is_default) ?? templates[0];
    setSelectedTemplateId(def?.id ?? '');
    setGeneratedAddon(null);
    setRevealedToken(null);
    setRevealedStremioPw(null);
    setCopiedKey(null);
  }, [customer, templates]);

  if (!customer) return null;

  const isComped = billingCycle === 'comped' || paymentStatus === 'comped';
  const dueInfo = formatDueCountdown(customer.next_payment_due_at);

  const copyText = async (key: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedKey(key);
    notify('Copied to clipboard', 'success');
    window.setTimeout(() => setCopiedKey(null), 2000);
  };

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const parsedPriceCents =
        billingCycle === 'comped'
          ? 0
          : priceDollars.trim() === ''
            ? null
            : Math.max(0, Math.round((parseFloat(priceDollars) || 0) * 100));

      const payload: UpdateCustomerPayload = {
        full_name: fullName.trim(),
        stremio_email: stremioEmail.trim() || null,
        ...(stremioPasswordInput.trim() ? { stremio_password: stremioPasswordInput.trim() } : {}),
        stremio_notes: stremioNotes.trim() || null,
        payment_status: paymentStatus,
        billing_cycle: billingCycle,
        price_cents: parsedPriceCents,
        payment_method: billingCycle === 'comped' ? null : paymentMethod || null,
        next_payment_due_at: billingCycle === 'comped' ? null : fromDateInputValue(nextDueDate),
        notes: notes.trim() || null,
      };
      const updated = await api.updateCustomer(customer.id, payload);
      setStremioPasswordInput('');
      onUpdated(updated);
      notify('Customer details saved', 'success');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to save changes', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleDeletePayment = async (paymentId: string) => {
    setDeletingPaymentId(paymentId);
    try {
      await api.deleteCustomerPayment(customer.id, paymentId);
      queryClient.invalidateQueries({ queryKey: ['customer-payments', customer.id] });
      queryClient.invalidateQueries({ queryKey: ['overview'] });
      queryClient.invalidateQueries({ queryKey: ['audit-logs'] });
      notify('Payment entry removed from ledger', 'info');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not delete payment', 'error');
    } finally {
      setDeletingPaymentId(null);
    }
  };

  const selectedTemplate = templates.find((t) => t.id === selectedTemplateId);

  const handleGenerateUrl = async (forceUpdate = false) => {
    setGeneratingUrl(true);
    try {
      const res = await api.generateAddonUrl(customer.id, selectedTemplateId || null, forceUpdate);
      setGeneratedAddon(res);
      if (res.template_type === 'aiostreams_config') {
        const verb =
          res.aiostreams_action === 'created'
            ? 'Provisioned new AIOStreams profile'
            : res.aiostreams_action === 'updated'
              ? 'Pushed updated AIOStreams config'
              : 'Loaded saved AIOStreams manifest URL';
        notify(verb, 'success');
      } else {
        notify(`Generated ${res.template_name} URL`, 'success');
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not generate addon URL', 'error');
    } finally {
      setGeneratingUrl(false);
    }
  };

  const handleRevealStremioPassword = async () => {
    setRevealingStremioPw(true);
    try {
      const res = await api.revealStremioPassword(customer.id);
      setRevealedStremioPw(res.stremio_password);
      notify('Stremio password reveal logged to audit trail', 'info');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to reveal Stremio password', 'error');
    } finally {
      setRevealingStremioPw(false);
    }
  };

  const handleRevealToken = async () => {
    setRevealingToken(true);
    try {
      const res = await api.revealCustomerToken(customer.id);
      setRevealedToken(res.api_token);
      notify('One-time token reveal recorded in audit log', 'info');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to reveal API token', 'error');
    } finally {
      setRevealingToken(false);
    }
  };

  const handleRefreshToken = async () => {
    setRefreshingToken(true);
    try {
      const updated = await api.refreshCustomerToken(customer.id);
      onUpdated(updated);
      notify('Fetched and encrypted latest TorBox API token', 'success');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to refresh token from TorBox', 'error');
    } finally {
      setRefreshingToken(false);
    }
  };

  return (
    <ModalDialog
      open={Boolean(customer)}
      onClose={onClose}
      title={customer.full_name}
      subtitle={customer.email}
      wide
    >
      <div className="space-y-6">
        {/* Top Metadata Strip */}
        <div className="grid grid-cols-2 gap-3 rounded-xl border border-zinc-800 bg-zinc-950 p-3.5 text-xs sm:grid-cols-4">
          <div>
            <span className="text-zinc-500">Status</span>
            <div className="mt-1">
              <CustomerStatusBadge status={customer.status} />
            </div>
          </div>
          <div>
            <span className="text-zinc-500">Payment</span>
            <div className="mt-1 flex flex-wrap items-center gap-1.5">
              <PaymentStatusBadge status={customer.payment_status} />
              {customer.billing_cycle !== 'comped' && (
                <span className="font-medium text-zinc-200 tabular-nums">
                  {formatCurrency(customer.effective_price_cents, currency)}/
                  {formatBillingCycleShort(customer.billing_cycle)}
                </span>
              )}
            </div>
          </div>
          <div>
            <span className="text-zinc-500">Next Payment Due</span>
            <div
              className={`mt-1 tabular-nums ${
                dueInfo.overdue
                  ? 'font-medium text-rose-400'
                  : dueInfo.dueSoon
                    ? 'font-medium text-amber-300'
                    : 'text-zinc-200'
              }`}
            >
              {customer.billing_cycle === 'comped'
                ? 'Comped'
                : customer.next_payment_due_at
                  ? `${formatShortDate(customer.next_payment_due_at)} (${dueInfo.label})`
                  : 'Not set'}
            </div>
          </div>
          <div>
            <span className="text-zinc-500">TorBox Pool Expires</span>
            <div className="mt-1 text-zinc-200">{formatDateTime(customer.premium_expires_at)}</div>
          </div>
        </div>

        {/* Managed Stremio Account & 1-Click Customer Messaging */}
        <div className="rounded-xl border border-violet-500/25 bg-violet-500/5 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-1.5 text-sm font-semibold text-violet-200">
                <Tv className="h-4 w-4" />
                Managed Stremio Account &amp; Customer Messages
              </h2>
              <p className="text-xs text-zinc-400">
                {customer.stremio_synced_addons.length > 0
                  ? `Synced addons: ${customer.stremio_synced_addons.join(', ')} (${formatShortDate(customer.stremio_addons_synced_at)})`
                  : 'Push Torrentio + AIOStreams straight into their Stremio account, then copy their login message.'}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => onSyncStremio(customer)}
                disabled={customer.status === 'removed'}
                className="inline-flex items-center gap-1.5 rounded-lg bg-violet-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-violet-500 disabled:opacity-50"
              >
                <Tv className="h-3.5 w-3.5" />
                {customer.stremio_synced_addons.length > 0 ? 'Re-Sync Stremio' : 'Push to Stremio'}
              </button>
              <button
                type="button"
                onClick={() => onCopyWelcomeMessage(customer)}
                disabled={customer.status === 'removed'}
                className="inline-flex items-center gap-1.5 rounded-lg border border-violet-500/40 bg-violet-500/15 px-2.5 py-1.5 text-xs font-semibold text-violet-200 transition hover:bg-violet-500/25 disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
                Copy Welcome
              </button>
              {!isComped && customer.status !== 'removed' && (
                <button
                  type="button"
                  onClick={() => onCopyRenewalMessage(customer)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-2.5 py-1.5 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/25"
                >
                  <BellRing className="h-3.5 w-3.5" />
                  Copy Reminder
                </button>
              )}
            </div>
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zinc-800 bg-zinc-950/80 px-3 py-2 text-xs">
            <div className="min-w-0">
              <span className="text-zinc-500">Stremio Login: </span>
              <code className="font-mono text-zinc-200">
                {customer.stremio_email || customer.email}
              </code>
              {customer.has_stremio_password ? (
                <span className="ml-2 text-emerald-400">· Password vaulted</span>
              ) : (
                <span className="ml-2 text-zinc-500">· No password saved yet</span>
              )}
            </div>
            {customer.has_stremio_password && (
              <div className="flex items-center gap-2">
                {revealedStremioPw ? (
                  <>
                    <code className="rounded bg-zinc-900 px-2 py-0.5 font-mono text-amber-200 select-all">
                      {revealedStremioPw}
                    </code>
                    <button
                      type="button"
                      onClick={() => copyText('stremio-pw', revealedStremioPw)}
                      className="rounded border border-zinc-700 bg-zinc-900 px-2 py-0.5 text-[11px] text-zinc-200 hover:bg-zinc-800"
                    >
                      {copiedKey === 'stremio-pw' ? 'Copied' : 'Copy'}
                    </button>
                    <button
                      type="button"
                      onClick={() => setRevealedStremioPw(null)}
                      className="rounded border border-zinc-700 bg-zinc-900 p-1 text-zinc-300 hover:bg-zinc-800"
                      title="Hide password"
                    >
                      <EyeOff className="h-3 w-3" />
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    onClick={handleRevealStremioPassword}
                    disabled={revealingStremioPw}
                    className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-900 px-2 py-1 text-[11px] font-medium text-zinc-200 hover:bg-zinc-800"
                  >
                    {revealingStremioPw ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <Eye className="h-3 w-3" />
                    )}
                    Reveal Password
                  </button>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Payment Ledger & 1-Click Record Payment */}
        <div className="rounded-xl border border-zinc-800 bg-zinc-950/70 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-1.5 text-sm font-semibold text-zinc-100">
                <Receipt className="h-4 w-4 text-emerald-400" />
                Payment History
              </h2>
              <p className="text-xs text-zinc-400 tabular-nums">
                {paymentsQuery.data
                  ? `${paymentsQuery.data.total_count} logged · ${formatCurrency(paymentsQuery.data.total_paid_cents, currency)} lifetime collected`
                  : 'Loading ledger…'}
              </p>
            </div>
            {customer.status !== 'removed' && customer.billing_cycle !== 'comped' && (
              <button
                type="button"
                onClick={() => onRecordPayment(customer)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-500"
              >
                <DollarSign className="h-3.5 w-3.5" />
                Record Payment
              </button>
            )}
          </div>

          {paymentsQuery.isLoading ? (
            <p className="mt-3 text-xs text-zinc-500">Loading payment history…</p>
          ) : (paymentsQuery.data?.items.length ?? 0) === 0 ? (
            <p className="mt-3 text-xs text-zinc-500">
              No payments logged yet. Click &ldquo;Record Payment&rdquo; when they send Zelle/Venmo to track cash flow and auto-advance their due date.
            </p>
          ) : (
            <div className="mt-3 max-h-40 divide-y divide-zinc-800/80 overflow-y-auto rounded-lg border border-zinc-800 bg-zinc-900/50">
              {paymentsQuery.data?.items.map((p) => (
                <div
                  key={p.id}
                  className="flex items-center justify-between gap-3 px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-emerald-300 tabular-nums">
                        {formatCurrency(p.amount_cents, currency)}
                      </span>
                      <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-[11px] text-zinc-300">
                        {formatPaymentMethodLabel(p.payment_method)}
                      </span>
                      {p.period_months && (
                        <span className="text-[11px] text-zinc-500">
                          {p.period_months}mo
                        </span>
                      )}
                      <span className="text-zinc-400 tabular-nums">
                        {formatShortDate(p.paid_at)}
                      </span>
                    </div>
                    {p.notes && (
                      <p className="mt-0.5 truncate text-[11px] text-zinc-500">{p.notes}</p>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDeletePayment(p.id)}
                    disabled={deletingPaymentId === p.id}
                    title="Delete mistaken payment entry"
                    className="shrink-0 rounded p-1 text-zinc-500 transition hover:bg-rose-500/15 hover:text-rose-300 disabled:opacity-40"
                  >
                    {deletingPaymentId === p.id ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Trash2 className="h-3.5 w-3.5" />
                    )}
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Stremio Addon URL Generator */}
        <div className="rounded-xl border border-zinc-800 bg-zinc-950/70 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-zinc-100">Stremio Addon Setup URL</h2>
              <p className="text-xs text-zinc-400">
                Decrypts the stored customer token server-side and renders your manifest template.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={selectedTemplateId}
                onChange={(e) => setSelectedTemplateId(e.target.value)}
                aria-label="Select addon template"
                className="rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs text-zinc-200 focus:border-violet-500 focus:outline-none"
              >
                {templates.map((tpl) => (
                  <option key={tpl.id} value={tpl.id}>
                    {tpl.name}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => handleGenerateUrl(false)}
                disabled={generatingUrl || customer.status === 'removed'}
                className="inline-flex items-center gap-1.5 rounded-lg bg-violet-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
              >
                {generatingUrl && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                <span>
                  {selectedTemplate?.template_type === 'aiostreams_config'
                    ? customer.has_aiostreams_profile
                      ? 'Get AIOStreams URL'
                      : 'Provision AIOStreams'
                    : 'Generate URL'}
                </span>
              </button>
              {selectedTemplate?.template_type === 'aiostreams_config' &&
                customer.has_aiostreams_profile &&
                customer.status !== 'removed' && (
                  <button
                    type="button"
                    onClick={() => handleGenerateUrl(true)}
                    disabled={generatingUrl}
                    title="Push the latest master JSON config to this customer's existing AIOStreams UUID"
                    className="inline-flex items-center gap-1 rounded-lg border border-fuchsia-500/30 bg-fuchsia-500/10 px-2.5 py-1.5 text-xs font-medium text-fuchsia-200 hover:bg-fuchsia-500/20 disabled:opacity-50"
                  >
                    Push Update
                  </button>
                )}
            </div>
          </div>

          {customer.has_aiostreams_profile && !generatedAddon && (
            <div className="mt-3 rounded-lg border border-zinc-800 bg-zinc-900/70 p-2.5 text-xs text-zinc-400">
              Saved AIOStreams UUID:{' '}
              <code className="font-mono text-zinc-200">{customer.aiostreams_uuid}</code>
            </div>
          )}

          {generatedAddon && (
            <div className="mt-3 space-y-2">
              <div className="break-all rounded-lg border border-violet-500/30 bg-zinc-900 px-3 py-2 font-mono text-xs text-violet-200 select-all">
                {generatedAddon.manifest_url}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => copyText('manifest', generatedAddon.manifest_url)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-2.5 py-1 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
                >
                  {copiedKey === 'manifest' ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                  Copy Manifest URL
                </button>
                <a
                  href={generatedAddon.stremio_deep_link}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-2.5 py-1 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  Open in Stremio
                </a>
              </div>
            </div>
          )}
        </div>

        {/* Protected One-Time API Token Vault */}
        <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-1.5 text-sm font-semibold text-amber-200">
                <KeyRound className="h-4 w-4" />
                Encrypted TorBox API Token
              </h2>
              <p className="text-xs text-zinc-400">
                {customer.has_api_token
                  ? 'Stored encrypted at rest. Revealing logs a TOKEN_FETCHED audit event.'
                  : 'Token not cached locally yet. Fetch it from TorBox /getaccount.'}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {customer.torbox_auth_id && customer.status !== 'removed' && (
                <button
                  type="button"
                  onClick={handleRefreshToken}
                  disabled={refreshingToken}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800 disabled:opacity-50"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${refreshingToken ? 'animate-spin' : ''}`} />
                  Refresh from TorBox
                </button>
              )}
              {revealedToken ? (
                <button
                  type="button"
                  onClick={() => setRevealedToken(null)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-2.5 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
                >
                  <EyeOff className="h-3.5 w-3.5" />
                  Hide Token
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleRevealToken}
                  disabled={revealingToken || customer.status === 'removed'}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-2.5 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/25 disabled:opacity-50"
                >
                  {revealingToken ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Eye className="h-3.5 w-3.5" />}
                  One-Time Reveal
                </button>
              )}
            </div>
          </div>

          {revealedToken && (
            <div className="mt-3 space-y-2">
              <div className="flex items-center justify-between gap-2 rounded-lg border border-amber-500/30 bg-zinc-950 px-3 py-2">
                <code className="break-all font-mono text-xs text-amber-200 select-all">
                  {revealedToken}
                </code>
                <button
                  type="button"
                  onClick={() => copyText('token', revealedToken)}
                  className="shrink-0 rounded-md border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs text-zinc-200 hover:bg-zinc-800"
                >
                  {copiedKey === 'token' ? 'Copied' : 'Copy'}
                </button>
              </div>
              <p className="flex items-center gap-1 text-[11px] text-amber-300/80">
                <ShieldAlert className="h-3.5 w-3.5" />
                This reveal has been recorded in the Audit Log.
              </p>
            </div>
          )}
        </div>

        {/* Editable Customer Details Form */}
        <form onSubmit={handleSave} className="space-y-4 border-t border-zinc-800 pt-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="edit-name" className="block text-xs font-medium text-zinc-300">
                Full Name
              </label>
              <input
                id="edit-name"
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="edit-payment" className="block text-xs font-medium text-zinc-300">
                Payment Status
              </label>
              <select
                id="edit-payment"
                value={paymentStatus}
                onChange={(e) => {
                  const next = e.target.value as PaymentStatus;
                  setPaymentStatus(next);
                  if (next === 'comped') {
                    setBillingCycle('comped');
                    setPriceDollars('0.00');
                  } else if (billingCycle === 'comped') {
                    setBillingCycle('monthly');
                  }
                }}
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
              >
                <option value="paid">Paid</option>
                <option value="pending">Pending</option>
                <option value="overdue">Overdue</option>
                <option value="comped">Comped</option>
              </select>
            </div>
          </div>

          {/* Per-Customer Billing Fields */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
            <div>
              <label htmlFor="edit-cycle" className="block text-xs font-medium text-zinc-300">
                Billing Cycle
              </label>
              <select
                id="edit-cycle"
                value={billingCycle}
                onChange={(e) => {
                  const next = e.target.value as BillingCycle;
                  setBillingCycle(next);
                  if (next === 'comped') {
                    setPaymentStatus('comped');
                    setPriceDollars('0.00');
                  } else if (paymentStatus === 'comped') {
                    setPaymentStatus('pending');
                  }
                }}
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
              >
                <option value="monthly">Monthly</option>
                <option value="quarterly">Quarterly</option>
                <option value="yearly">Yearly</option>
                <option value="comped">Comped</option>
              </select>
            </div>

            <div>
              <label htmlFor="edit-price" className="block text-xs font-medium text-zinc-300">
                Price ($)
              </label>
              <input
                id="edit-price"
                type="number"
                step="0.01"
                min="0"
                disabled={isComped}
                value={priceDollars}
                onChange={(e) => setPriceDollars(e.target.value)}
                placeholder="Default"
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 tabular-nums placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none disabled:opacity-50"
              />
            </div>

            <div>
              <label htmlFor="edit-method" className="block text-xs font-medium text-zinc-300">
                Payment Method
              </label>
              <select
                id="edit-method"
                disabled={isComped}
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

            <div>
              <label htmlFor="edit-next-due" className="block text-xs font-medium text-zinc-300">
                Next Due Date
              </label>
              <input
                id="edit-next-due"
                type="date"
                disabled={isComped}
                value={nextDueDate}
                onChange={(e) => setNextDueDate(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 tabular-nums focus:border-violet-500 focus:outline-none disabled:opacity-50"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="edit-stremio-email" className="block text-xs font-medium text-zinc-300">
                Stremio Email
              </label>
              <input
                id="edit-stremio-email"
                type="email"
                value={stremioEmail}
                onChange={(e) => setStremioEmail(e.target.value)}
                placeholder="Same as TorBox email if blank"
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>
            <div>
              <div className="flex items-center justify-between">
                <label htmlFor="edit-stremio-pw" className="block text-xs font-medium text-zinc-300">
                  Update Stremio Password
                </label>
                <button
                  type="button"
                  onClick={() => setStremioPasswordInput(generateTvFriendlyPassword())}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-violet-400 hover:text-violet-300"
                >
                  <Wand2 className="h-3 w-3" />
                  Generate
                </button>
              </div>
              <input
                id="edit-stremio-pw"
                type="text"
                value={stremioPasswordInput}
                onChange={(e) => setStremioPasswordInput(e.target.value)}
                placeholder={customer.has_stremio_password ? 'Leave blank to keep saved' : 'Set Stremio password'}
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-sm text-zinc-100 placeholder:font-sans placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="edit-stremio-notes" className="block text-xs font-medium text-zinc-300">
                Stremio Setup Notes
              </label>
              <input
                id="edit-stremio-notes"
                type="text"
                value={stremioNotes}
                onChange={(e) => setStremioNotes(e.target.value)}
                placeholder="Devices, addon config, profile notes"
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label htmlFor="edit-notes" className="block text-xs font-medium text-zinc-300">
              Admin Notes
            </label>
            <textarea
              id="edit-notes"
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
            />
          </div>

          <div className="flex items-center justify-end gap-2.5 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-zinc-800 bg-zinc-900 px-4 py-2 text-sm font-medium text-zinc-300 hover:bg-zinc-800"
            >
              Close
            </button>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-2 rounded-xl bg-violet-600 px-4 py-2 text-sm font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
            >
              {saving && <Loader2 className="h-4 w-4 animate-spin" />}
              Save Changes
            </button>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}
