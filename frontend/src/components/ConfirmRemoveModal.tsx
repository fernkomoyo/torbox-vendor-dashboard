import { useState, type FormEvent } from 'react';
import { AlertTriangle, Loader2 } from 'lucide-react';
import type { Customer } from '../lib/types';
import { ModalDialog } from './ModalDialog';

interface ConfirmRemoveModalProps {
  customer: Customer | null;
  isRemoving: boolean;
  onClose: () => void;
  onConfirm: (
    customer: Customer,
    unlinkInTorBox: boolean,
    deleteAIOStreams: boolean,
    reason: string
  ) => void;
}

export function ConfirmRemoveModal({
  customer,
  isRemoving,
  onClose,
  onConfirm,
}: ConfirmRemoveModalProps) {
  const [unlinkInTorBox, setUnlinkInTorBox] = useState(true);
  const [deleteAIOStreams, setDeleteAIOStreams] = useState(true);
  const [reason, setReason] = useState('');

  if (!customer) return null;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    onConfirm(customer, unlinkInTorBox, deleteAIOStreams, reason.trim());
  };

  return (
    <ModalDialog
      open={Boolean(customer)}
      onClose={onClose}
      title="Remove Customer"
      subtitle={`Revoke access for ${customer.full_name} (${customer.email})`}
      lightDismiss={!isRemoving}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="flex items-start gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3.5 text-sm text-rose-200">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
          <p>
            This marks the customer as <strong>removed</strong>, wipes their cached encrypted API
            token, and logs a <code>USER_REMOVED</code> audit event.
          </p>
        </div>

        <label className="flex items-start gap-2.5 rounded-xl border border-zinc-800 bg-zinc-950 p-3 text-sm text-zinc-200">
          <input
            type="checkbox"
            checked={unlinkInTorBox}
            onChange={(e) => setUnlinkInTorBox(e.target.checked)}
            disabled={!customer.torbox_auth_id}
            className="mt-1 h-4 w-4 rounded border-zinc-700 bg-zinc-900"
          />
          <span>
            <span className="font-medium">Also unlink in TorBox Vendor Pool</span>
            <span className="block text-xs text-zinc-500">
              {customer.torbox_auth_id
                ? `Calls configured TorBox remove endpoint for auth ID ${customer.torbox_auth_id}.`
                : 'No TorBox auth ID linked on this customer record.'}
            </span>
          </span>
        </label>

        {customer.has_aiostreams_profile && (
          <label className="flex items-start gap-2.5 rounded-xl border border-zinc-800 bg-zinc-950 p-3 text-sm text-zinc-200">
            <input
              type="checkbox"
              checked={deleteAIOStreams}
              onChange={(e) => setDeleteAIOStreams(e.target.checked)}
              className="mt-1 h-4 w-4 rounded border-zinc-700 bg-zinc-900"
            />
            <span>
              <span className="font-medium">Also delete AIOStreams profile</span>
              <span className="block text-xs text-zinc-500">
                Calls DELETE /api/v1/user for UUID {customer.aiostreams_uuid}.
              </span>
            </span>
          </label>
        )}

        <div>
          <label htmlFor="remove-reason" className="block text-xs font-medium text-zinc-300">
            Reason <span className="text-zinc-500">(optional, stored in audit log)</span>
          </label>
          <input
            id="remove-reason"
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="e.g. Subscription expired / non-payment"
            className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:border-rose-500 focus:outline-none"
          />
        </div>

        <div className="flex items-center justify-end gap-2.5 border-t border-zinc-800 pt-4">
          <button
            type="button"
            autoFocus
            onClick={onClose}
            disabled={isRemoving}
            className="rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-2 text-sm font-medium text-zinc-200 hover:bg-zinc-800"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={isRemoving}
            className="inline-flex items-center gap-2 rounded-xl bg-rose-600 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-500 disabled:opacity-60"
          >
            {isRemoving && <Loader2 className="h-4 w-4 animate-spin" />}
            <span>{isRemoving ? 'Removing…' : 'Confirm Remove'}</span>
          </button>
        </div>
      </form>
    </ModalDialog>
  );
}
