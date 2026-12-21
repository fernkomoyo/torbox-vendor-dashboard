import { useEffect, useState, type FormEvent } from 'react';
import {
  Check,
  Copy,
  ExternalLink,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { api } from '../lib/api';
import { formatDateTime } from '../lib/format';
import type {
  AddonTemplate,
  AddonUrlResponse,
  Customer,
  PaymentStatus,
  UpdateCustomerPayload,
} from '../lib/types';
import { ModalDialog } from './ModalDialog';
import { CustomerStatusBadge, PaymentStatusBadge } from './StatusBadge';
import { useToast } from './Toast';

interface CustomerDetailModalProps {
  customer: Customer | null;
  templates: AddonTemplate[];
  onClose: () => void;
  onUpdated: (customer: Customer) => void;
}

export function CustomerDetailModal({
  customer,
  templates,
  onClose,
  onUpdated,
}: CustomerDetailModalProps) {
  const { notify } = useToast();
  const [fullName, setFullName] = useState('');
  const [stremioEmail, setStremioEmail] = useState('');
  const [stremioNotes, setStremioNotes] = useState('');
  const [paymentStatus, setPaymentStatus] = useState<PaymentStatus>('paid');
  const [notes, setNotes] = useState('');
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>('');

  const [saving, setSaving] = useState(false);
  const [generatingUrl, setGeneratingUrl] = useState(false);
  const [generatedAddon, setGeneratedAddon] = useState<AddonUrlResponse | null>(null);
  const [revealingToken, setRevealingToken] = useState(false);
  const [revealedToken, setRevealedToken] = useState<string | null>(null);
  const [refreshingToken, setRefreshingToken] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  useEffect(() => {
    if (!customer) return;
    setFullName(customer.full_name);
    setStremioEmail(customer.stremio_email ?? '');
    setStremioNotes(customer.stremio_notes ?? '');
    setPaymentStatus(customer.payment_status);
    setNotes(customer.notes ?? '');
    const def = templates.find((t) => t.is_default) ?? templates[0];
    setSelectedTemplateId(def?.id ?? '');
    setGeneratedAddon(null);
    setRevealedToken(null);
    setCopiedKey(null);
  }, [customer, templates]);

  if (!customer) return null;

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
      const payload: UpdateCustomerPayload = {
        full_name: fullName.trim(),
        stremio_email: stremioEmail.trim() || null,
        stremio_notes: stremioNotes.trim() || null,
        payment_status: paymentStatus,
        notes: notes.trim() || null,
      };
      const updated = await api.updateCustomer(customer.id, payload);
      onUpdated(updated);
      notify('Customer details saved', 'success');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to save changes', 'error');
    } finally {
      setSaving(false);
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
            <div className="mt-1">
              <PaymentStatusBadge status={customer.payment_status} />
            </div>
          </div>
          <div>
            <span className="text-zinc-500">TorBox Auth ID</span>
            <div className="mt-1 truncate font-mono text-zinc-200" title={customer.torbox_auth_id ?? ''}>
              {customer.torbox_auth_id || '—'}
            </div>
          </div>
          <div>
            <span className="text-zinc-500">Premium Expires</span>
            <div className="mt-1 text-zinc-200">{formatDateTime(customer.premium_expires_at)}</div>
          </div>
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
                onChange={(e) => setPaymentStatus(e.target.value as PaymentStatus)}
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
              >
                <option value="paid">Paid</option>
                <option value="pending">Pending</option>
                <option value="overdue">Overdue</option>
                <option value="comped">Comped</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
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
