import { useId, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight, Search } from 'lucide-react';
import { api } from '../lib/api';
import { formatDateTime } from '../lib/format';
import type { AuditAction } from '../lib/types';
import { AuditActionBadge } from '../components/StatusBadge';

const ACTION_OPTIONS: AuditAction[] = [
  'USER_REGISTERED',
  'USER_REMOVED',
  'TOKEN_FETCHED',
  'ADDON_URL_GENERATED',
  'AIOSTREAMS_PROVISIONED',
  'AIOSTREAMS_UPDATED',
  'AIOSTREAMS_DELETED',
  'PAYMENT_RECORDED',
  'PAYMENT_DELETED',
  'BILLING_SETTINGS_UPDATED',
  'STREMIO_ACCOUNT_REGISTERED',
  'STREMIO_ADDONS_SYNCED',
  'STREMIO_PASSWORD_REVEALED',
  'MESSAGE_SETTINGS_UPDATED',
  'SYNC_COMPLETED',
  'CUSTOMER_UPDATED',
  'TEMPLATE_UPDATED',
];

export function AuditLogsPage() {
  const captionId = useId();
  const [page, setPage] = useState(1);
  const [action, setAction] = useState<AuditAction | ''>('');
  const [search, setSearch] = useState('');
  const pageSize = 20;

  const auditQuery = useQuery({
    queryKey: ['audit-logs', page, action, search],
    queryFn: () => api.listAuditLogs({ page, page_size: pageSize, action, search }),
  });

  const data = auditQuery.data;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-zinc-100">Audit Logs</h1>
        <p className="mt-1 text-sm text-zinc-400">
          Immutable log of provisioning, syncs, addon URL generations, removals, and one-time API token reveals.
        </p>
      </div>

      <section className="rounded-2xl border border-zinc-800/90 bg-zinc-900/50">
        <div className="flex flex-wrap items-center gap-3 border-b border-zinc-800/80 p-4">
          <div className="relative min-w-[220px] flex-1 sm:max-w-sm">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-500" />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Filter by target email or actor…"
              aria-label="Search audit logs"
              className="w-full rounded-xl border border-zinc-800 bg-zinc-950 py-2 pr-3 pl-9 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-violet-500 focus:outline-none"
            />
          </div>

          <select
            value={action}
            onChange={(e) => {
              setAction(e.target.value as AuditAction | '');
              setPage(1);
            }}
            aria-label="Filter by audit action"
            className="rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200 focus:border-violet-500 focus:outline-none"
          >
            <option value="">All Actions</option>
            {ACTION_OPTIONS.map((act) => (
              <option key={act} value={act}>
                {act}
              </option>
            ))}
          </select>

          <div className="ml-auto text-xs text-zinc-500 tabular-nums">
            {data ? `${data.total} total events` : ''}
          </div>
        </div>

        <div
          tabIndex={0}
          role="region"
          aria-labelledby={captionId}
          className="table-wrapper max-h-[62vh]"
        >
          <table className="responsive-table text-left text-sm">
            <caption id={captionId} className="sr-only">
              Security and operational audit events
            </caption>
            <thead className="bg-zinc-900/95 text-xs font-medium tracking-wide text-zinc-400 uppercase backdrop-blur">
              <tr>
                <th scope="col" className="border-b border-zinc-800 px-4 py-3">
                  Timestamp
                </th>
                <th scope="col" className="border-b border-zinc-800 px-4 py-3">
                  Action
                </th>
                <th scope="col" className="border-b border-zinc-800 px-4 py-3">
                  Actor
                </th>
                <th scope="col" className="border-b border-zinc-800 px-4 py-3">
                  Target
                </th>
                <th scope="col" className="border-b border-zinc-800 px-4 py-3">
                  Details
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/70">
              {auditQuery.isLoading ? (
                <tr>
                  <td colSpan={5} className="px-4 py-12 text-center text-zinc-500">
                    Loading audit trail…
                  </td>
                </tr>
              ) : (data?.items.length ?? 0) === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-12 text-center text-zinc-500">
                    No audit events recorded yet.
                  </td>
                </tr>
              ) : (
                data?.items.map((log) => (
                  <tr key={log.id} className="hover:bg-zinc-800/30">
                    <th scope="row" data-label="Timestamp" className="whitespace-nowrap px-4 py-3 font-normal text-zinc-300 tabular-nums">
                      {formatDateTime(log.created_at)}
                    </th>
                    <td data-label="Action" className="px-4 py-3">
                      <AuditActionBadge action={log.action} />
                    </td>
                    <td data-label="Actor" className="px-4 py-3 text-zinc-300">
                      {log.actor}
                    </td>
                    <td data-label="Target" className="px-4 py-3 text-zinc-300">
                      {log.target_email || <span className="text-zinc-600">—</span>}
                    </td>
                    <td data-label="Details" className="px-4 py-3">
                      {log.details ? (
                        <code className="block max-w-md truncate rounded bg-zinc-950 px-2 py-1 font-mono text-xs text-zinc-400" title={JSON.stringify(log.details)}>
                          {JSON.stringify(log.details)}
                        </code>
                      ) : (
                        <span className="text-zinc-600">—</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="flex items-center justify-between border-t border-zinc-800/80 px-4 py-3 text-xs text-zinc-400">
          <span className="tabular-nums">
            Page {data?.page ?? 1} of {data?.total_pages ?? 1}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page <= 1}
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 font-medium text-zinc-300 hover:bg-zinc-800 disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Prev
            </button>
            <button
              type="button"
              onClick={() => setPage((p) => Math.min(data?.total_pages ?? 1, p + 1))}
              disabled={!data || page >= data.total_pages}
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 font-medium text-zinc-300 hover:bg-zinc-800 disabled:opacity-40"
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
