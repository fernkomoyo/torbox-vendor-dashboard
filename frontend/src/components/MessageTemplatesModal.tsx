import { useEffect, useState, type FormEvent } from 'react';
import { Loader2, MessageSquareText, RotateCcw } from 'lucide-react';
import type { MessageSettings, MessageSettingsUpdate } from '../lib/types';
import { ModalDialog } from './ModalDialog';

interface MessageTemplatesModalProps {
  open: boolean;
  settings: MessageSettings | null;
  isSaving: boolean;
  isResetting: boolean;
  onClose: () => void;
  onSave: (payload: MessageSettingsUpdate) => void;
  onResetTemplates: () => void;
}

const WELCOME_VARS = [
  '{first_name}',
  '{name}',
  '{service_name}',
  '{stremio_email}',
  '{stremio_password}',
  '{price}',
  '{cycle_short}',
  '{next_due_date}',
  '{payment_handle}',
];

const RENEWAL_VARS = [
  '{first_name}',
  '{service_name}',
  '{price}',
  '{cycle_short}',
  '{due_status}',
  '{next_due_date}',
  '{payment_handle}',
  '{payment_handles_block}',
];

export function MessageTemplatesModal({
  open,
  settings,
  isSaving,
  isResetting,
  onClose,
  onSave,
  onResetTemplates,
}: MessageTemplatesModalProps) {
  const [serviceName, setServiceName] = useState('Stremio');
  const [zelleHandle, setZelleHandle] = useState('');
  const [venmoHandle, setVenmoHandle] = useState('');
  const [cashappHandle, setCashappHandle] = useState('');
  const [paypalHandle, setPaypalHandle] = useState('');
  const [applePayHandle, setApplePayHandle] = useState('');
  const [welcomeTemplate, setWelcomeTemplate] = useState('');
  const [renewalTemplate, setRenewalTemplate] = useState('');

  useEffect(() => {
    if (!open || !settings) return;
    setServiceName(settings.service_name || 'Stremio');
    setZelleHandle(settings.zelle_handle ?? '');
    setVenmoHandle(settings.venmo_handle ?? '');
    setCashappHandle(settings.cashapp_handle ?? '');
    setPaypalHandle(settings.paypal_handle ?? '');
    setApplePayHandle(settings.apple_pay_handle ?? '');
    setWelcomeTemplate(settings.welcome_template);
    setRenewalTemplate(settings.renewal_template);
  }, [open, settings]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    onSave({
      service_name: serviceName.trim() || 'Stremio',
      zelle_handle: zelleHandle.trim() || null,
      venmo_handle: venmoHandle.trim() || null,
      cashapp_handle: cashappHandle.trim() || null,
      paypal_handle: paypalHandle.trim() || null,
      apple_pay_handle: applePayHandle.trim() || null,
      welcome_template: welcomeTemplate,
      renewal_template: renewalTemplate,
    });
  };

  return (
    <ModalDialog
      open={open}
      onClose={onClose}
      title="Message Templates & Payment Handles"
      subtitle="Customize your 1-click WhatsApp / iMessage welcome login messages, renewal reminders, and payment handles."
      wide
      lightDismiss={!isSaving && !isResetting}
    >
      <form onSubmit={handleSubmit} className="space-y-5">
        {/* Payment Handles */}
        <div className="rounded-xl border border-zinc-800 bg-zinc-950/70 p-4">
          <h3 className="text-xs font-semibold tracking-wide text-zinc-300 uppercase">
            Branding &amp; Payment Handles
          </h3>
          <p className="mt-0.5 text-xs text-zinc-500">
            Automatically inserted into renewal reminders based on each customer&rsquo;s preferred payment method.
          </p>

          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label htmlFor="ms-service" className="block text-xs font-medium text-zinc-300">
                Service Name
              </label>
              <input
                id="ms-service"
                type="text"
                value={serviceName}
                onChange={(e) => setServiceName(e.target.value)}
                placeholder="Stremio"
                className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="ms-zelle" className="block text-xs font-medium text-zinc-300">
                Zelle Handle
              </label>
              <input
                id="ms-zelle"
                type="text"
                value={zelleHandle}
                onChange={(e) => setZelleHandle(e.target.value)}
                placeholder="phone or email"
                className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="ms-venmo" className="block text-xs font-medium text-zinc-300">
                Venmo Handle
              </label>
              <input
                id="ms-venmo"
                type="text"
                value={venmoHandle}
                onChange={(e) => setVenmoHandle(e.target.value)}
                placeholder="@yourhandle"
                className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="ms-cashapp" className="block text-xs font-medium text-zinc-300">
                Cash App
              </label>
              <input
                id="ms-cashapp"
                type="text"
                value={cashappHandle}
                onChange={(e) => setCashappHandle(e.target.value)}
                placeholder="$cashtag"
                className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="ms-paypal" className="block text-xs font-medium text-zinc-300">
                PayPal
              </label>
              <input
                id="ms-paypal"
                type="text"
                value={paypalHandle}
                onChange={(e) => setPaypalHandle(e.target.value)}
                placeholder="paypal.me/you or email"
                className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="ms-applepay" className="block text-xs font-medium text-zinc-300">
                Apple Pay
              </label>
              <input
                id="ms-applepay"
                type="text"
                value={applePayHandle}
                onChange={(e) => setApplePayHandle(e.target.value)}
                placeholder="phone number"
                className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
            </div>
          </div>
        </div>

        {/* Welcome Message Template */}
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label
              htmlFor="ms-welcome"
              className="flex items-center gap-1.5 text-xs font-semibold text-zinc-200"
            >
              <MessageSquareText className="h-3.5 w-3.5 text-violet-400" />
              Welcome Login Message Template
            </label>
            <div className="flex flex-wrap gap-1">
              {WELCOME_VARS.map((v) => (
                <button
                  key={v}
                  type="button"
                  onClick={() => setWelcomeTemplate((prev) => `${prev}${v}`)}
                  className="rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[10px] text-zinc-300 hover:bg-zinc-700 hover:text-white"
                >
                  {v}
                </button>
              ))}
            </div>
          </div>
          <textarea
            id="ms-welcome"
            rows={6}
            required
            value={welcomeTemplate}
            onChange={(e) => setWelcomeTemplate(e.target.value)}
            className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-100 focus:border-violet-500 focus:outline-none"
          />
        </div>

        {/* Renewal Reminder Template */}
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label
              htmlFor="ms-renewal"
              className="flex items-center gap-1.5 text-xs font-semibold text-zinc-200"
            >
              <MessageSquareText className="h-3.5 w-3.5 text-amber-400" />
              Renewal Reminder Template
            </label>
            <div className="flex flex-wrap gap-1">
              {RENEWAL_VARS.map((v) => (
                <button
                  key={v}
                  type="button"
                  onClick={() => setRenewalTemplate((prev) => `${prev}${v}`)}
                  className="rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[10px] text-zinc-300 hover:bg-zinc-700 hover:text-white"
                >
                  {v}
                </button>
              ))}
            </div>
          </div>
          <textarea
            id="ms-renewal"
            rows={5}
            required
            value={renewalTemplate}
            onChange={(e) => setRenewalTemplate(e.target.value)}
            className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-100 focus:border-violet-500 focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2.5 border-t border-zinc-800 pt-4">
          <button
            type="button"
            onClick={onResetTemplates}
            disabled={isResetting || isSaving}
            className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs font-medium text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200 disabled:opacity-50"
          >
            {isResetting ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RotateCcw className="h-3.5 w-3.5" />
            )}
            Reset Default Text
          </button>

          <div className="flex items-center gap-2.5">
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
              Save Templates
            </button>
          </div>
        </div>
      </form>
    </ModalDialog>
  );
}
