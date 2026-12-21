import { useEffect, useState, type FormEvent } from 'react';
import {
  Check,
  CheckCircle2,
  Copy,
  KeyRound,
  Loader2,
  Send,
  Sparkles,
  Tv,
  Wand2,
} from 'lucide-react';
import type {
  AddonTemplate,
  Customer,
  StremioSyncAddonsPayload,
  StremioSyncAddonsResponse,
} from '../lib/types';
import { generateTvFriendlyPassword } from '../lib/format';
import { ModalDialog } from './ModalDialog';

interface StremioSyncModalProps {
  customer: Customer | null;
  templates: AddonTemplate[];
  isSubmitting: boolean;
  result: StremioSyncAddonsResponse | null;
  errorMessage: string | null;
  onClose: () => void;
  onSubmit: (customer: Customer, payload: StremioSyncAddonsPayload) => void;
  onCopyWelcomeMessage: (customer: Customer) => void;
}

export function StremioSyncModal({
  customer,
  templates,
  isSubmitting,
  result,
  errorMessage,
  onClose,
  onSubmit,
  onCopyWelcomeMessage,
}: StremioSyncModalProps) {
  const [stremioEmail, setStremioEmail] = useState('');
  const [stremioPassword, setStremioPassword] = useState('');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [autoRegister, setAutoRegister] = useState(true);
  const [removeWatchhub, setRemoveWatchhub] = useState(true);
  const [patchCinemeta, setPatchCinemeta] = useState(false);
  const [forceUpdateAio, setForceUpdateAio] = useState(false);
  const [copiedPw, setCopiedPw] = useState(false);

  useEffect(() => {
    if (!customer) return;
    setStremioEmail(customer.stremio_email || customer.email);
    setStremioPassword('');
    setAutoRegister(true);
    setRemoveWatchhub(true);
    setForceUpdateAio(false);
    setCopiedPw(false);

    // Pre-select shared catalog addons (AIOMetadata), default template, Torrentio, and AIOStreams
    const defaults = new Set<string>();
    let hasStatic = false;
    const def = templates.find((t) => t.is_default);
    if (def) defaults.add(def.id);
    for (const tpl of templates) {
      if (tpl.template_type === 'static_url') {
        defaults.add(tpl.id);
        hasStatic = true;
      } else if (
        tpl.template_type === 'aiostreams_config' ||
        tpl.name.toLowerCase().includes('torrentio')
      ) {
        defaults.add(tpl.id);
      }
    }
    if (defaults.size === 0 && templates[0]) {
      defaults.add(templates[0].id);
    }
    setSelectedIds(Array.from(defaults));
    setPatchCinemeta(hasStatic);
  }, [customer, templates]);

  if (!customer) return null;

  const toggleTemplate = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (selectedIds.length === 0) return;
    onSubmit(customer, {
      template_ids: selectedIds,
      stremio_email: stremioEmail.trim() || null,
      stremio_password: stremioPassword.trim() || null,
      auto_register_if_missing: autoRegister,
      remove_watchhub: removeWatchhub,
      patch_cinemeta: patchCinemeta,
      force_update_aiostreams: forceUpdateAio,
    });
  };

  const copyPassword = async (pw: string) => {
    await navigator.clipboard.writeText(pw);
    setCopiedPw(true);
    window.setTimeout(() => setCopiedPw(false), 2000);
  };

  return (
    <ModalDialog
      open={Boolean(customer)}
      onClose={onClose}
      title={result ? 'Stremio Account Ready!' : `Push Addons to Stremio — ${customer.full_name}`}
      subtitle={
        result
          ? 'Addons are synced directly to their Stremio cloud profile. Just send them the login message!'
          : 'Logs into (or auto-creates) their Stremio account via api.strem.io and installs selected addons for them.'
      }
      lightDismiss={!isSubmitting && !result}
    >
      {result ? (
        <div className="space-y-4">
          <div className="flex items-start gap-2.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-sm text-emerald-200">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
            <div>
              <p className="font-medium">{result.detail}</p>
              <p className="mt-1 text-xs text-emerald-300/80">
                Total addons on account: {result.total_addons_on_account} (Cinemeta preserved)
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 font-semibold tracking-wide text-zinc-400 uppercase">
                <KeyRound className="h-3.5 w-3.5 text-violet-400" />
                Stremio Login Credentials
              </span>
              {result.generated_stremio_password && (
                <button
                  type="button"
                  onClick={() => copyPassword(result.generated_stremio_password!)}
                  className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs text-zinc-200 hover:bg-zinc-800"
                >
                  {copiedPw ? (
                    <Check className="h-3.5 w-3.5 text-emerald-400" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                  {copiedPw ? 'Copied' : 'Copy Password'}
                </button>
              )}
            </div>
            <div className="mt-2 space-y-1.5 font-mono text-zinc-200">
              <div>
                <span className="text-zinc-500">Email: </span>
                <span className="select-all">{result.stremio_email}</span>
              </div>
              <div>
                <span className="text-zinc-500">Password: </span>
                <span className="select-all text-amber-200">
                  {result.generated_stremio_password ?? '(Saved encrypted in vault)'}
                </span>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-zinc-800 pt-4">
            <button
              type="button"
              onClick={() => onCopyWelcomeMessage(result.customer)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-violet-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-violet-500"
            >
              <Send className="h-4 w-4" />
              Copy Welcome Login Message
            </button>
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-zinc-800 bg-zinc-900 px-4 py-2 text-sm font-medium text-zinc-300 hover:bg-zinc-800"
            >
              Done
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          {errorMessage && (
            <div
              role="alert"
              className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200"
            >
              {errorMessage}
            </div>
          )}

          {/* Stremio Account Credentials */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="ss-email" className="block text-xs font-medium text-zinc-300">
                Stremio Account Email *
              </label>
              <input
                id="ss-email"
                type="email"
                required
                value={stremioEmail}
                onChange={(e) => setStremioEmail(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
              />
            </div>

            <div>
              <div className="flex items-center justify-between">
                <label htmlFor="ss-pw" className="block text-xs font-medium text-zinc-300">
                  Stremio Password
                </label>
                <button
                  type="button"
                  onClick={() => setStremioPassword(generateTvFriendlyPassword())}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-violet-400 hover:text-violet-300"
                >
                  <Wand2 className="h-3 w-3" />
                  Generate TV-friendly
                </button>
              </div>
              <input
                id="ss-pw"
                type="text"
                value={stremioPassword}
                onChange={(e) => setStremioPassword(e.target.value)}
                placeholder={
                  customer.has_stremio_password
                    ? 'Leave blank to use saved password'
                    : 'Auto-generated if blank'
                }
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-sm text-zinc-100 placeholder:font-sans placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>
          </div>

          {/* Addon Templates Selection */}
          <div>
            <span className="block text-xs font-medium text-zinc-300">
              Select Addons to Install on Their Stremio Account *
            </span>
            <div className="mt-2 space-y-2">
              {templates.map((tpl) => {
                const checked = selectedIds.includes(tpl.id);
                return (
                  <label
                    key={tpl.id}
                    className={`flex cursor-pointer items-start gap-2.5 rounded-xl border p-3 text-xs transition ${
                      checked
                        ? 'border-violet-500/50 bg-violet-500/10'
                        : 'border-zinc-800 bg-zinc-950/60 hover:border-zinc-700'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleTemplate(tpl.id)}
                      className="mt-0.5 rounded border-zinc-700 bg-zinc-900 text-violet-500 focus:ring-violet-500"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5 font-medium text-zinc-100">
                        <span>{tpl.name}</span>
                        {tpl.template_type === 'aiostreams_config' && (
                          <span className="inline-flex items-center gap-0.5 rounded-full border border-fuchsia-500/30 bg-fuchsia-500/10 px-1.5 py-0.5 text-[10px] text-fuchsia-300">
                            <Sparkles className="h-2.5 w-2.5" />
                            AIOStreams v2
                          </span>
                        )}
                        {tpl.template_type === 'static_url' && (
                          <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-1.5 py-0.5 text-[10px] text-emerald-300">
                            Shared Catalog / Top
                          </span>
                        )}
                        {tpl.is_default && (
                          <span className="rounded-full bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-400">
                            Default
                          </span>
                        )}
                      </div>
                      {tpl.description && (
                        <p className="mt-0.5 text-[11px] text-zinc-400">{tpl.description}</p>
                      )}
                    </div>
                  </label>
                );
              })}
            </div>
          </div>

          {/* Options */}
          <div className="space-y-2 rounded-xl border border-zinc-800 bg-zinc-950/60 p-3 text-xs text-zinc-300">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={autoRegister}
                onChange={(e) => setAutoRegister(e.target.checked)}
                className="rounded border-zinc-700 bg-zinc-900 text-violet-500 focus:ring-violet-500"
              />
              <span>Auto-create Stremio account if it doesn&rsquo;t exist yet</span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={removeWatchhub}
                onChange={(e) => setRemoveWatchhub(e.target.checked)}
                className="rounded border-zinc-700 bg-zinc-900 text-violet-500 focus:ring-violet-500"
              />
              <span>
                Remove default clutter — WatchHub, YouTube &amp; Public Domain Movies (keeps
                Cinemeta &amp; OpenSubtitles)
              </span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={patchCinemeta}
                onChange={(e) => setPatchCinemeta(e.target.checked)}
                className="rounded border-zinc-700 bg-zinc-900 text-emerald-500 focus:ring-emerald-500"
              />
              <span>
                Hide duplicate Cinemeta catalogs (built-in Cinebye patch — recommended with
                AIOMetadata)
              </span>
            </label>
            {customer.has_aiostreams_profile && (
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={forceUpdateAio}
                  onChange={(e) => setForceUpdateAio(e.target.checked)}
                  className="rounded border-zinc-700 bg-zinc-900 text-violet-500 focus:ring-violet-500"
                />
                <span>Also push latest master JSON config to their AIOStreams UUID</span>
              </label>
            )}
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
              disabled={isSubmitting || selectedIds.length === 0}
              className="inline-flex items-center gap-2 rounded-xl bg-violet-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-violet-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmitting ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Tv className="h-4 w-4" />
              )}
              <span>
                {isSubmitting
                  ? 'Syncing to Stremio…'
                  : `Push ${selectedIds.length} Addon${selectedIds.length === 1 ? '' : 's'} to Stremio`}
              </span>
            </button>
          </div>
        </form>
      )}
    </ModalDialog>
  );
}
