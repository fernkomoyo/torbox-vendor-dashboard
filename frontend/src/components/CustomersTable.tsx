import { useId } from 'react';
import {
  Search,
  Eye,
  DollarSign,
  Trash2,
  UserPlus,
  KeyRound,
  Tv,
  Send,
  BellRing,
  MessageSquareText,
  CheckCircle2,
} from 'lucide-react';
import type { Customer, CustomerStatus, PaymentStatus } from '../lib/types';
import {
  formatBillingCycleShort,
  formatCountdown,
  formatCurrency,
  formatDueCountdown,
  formatPaymentMethodLabel,
  formatShortDate,
} from '../lib/format';
import { CustomerStatusBadge, PaymentStatusBadge } from './StatusBadge';

interface CustomersTableProps {
  customers: Customer[];
  currency?: string;
  isLoading: boolean;
  search: string;
  onSearchChange: (value: string) => void;
  statusFilter: CustomerStatus | '';
  onStatusFilterChange: (value: CustomerStatus | '') => void;
  paymentFilter: PaymentStatus | '';
  onPaymentFilterChange: (value: PaymentStatus | '') => void;
  copyingMessageId: string | null;
  onAddCustomer: () => void;
  onOpenMessageSettings: () => void;
  onSyncStremio: (customer: Customer) => void;
  onCopyWelcomeMessage: (customer: Customer) => void;
  onCopyRenewalMessage: (customer: Customer) => void;
  onViewDetails: (customer: Customer) => void;
  onRecordPayment: (customer: Customer) => void;
  onRequestRemove: (customer: Customer) => void;
}

export function CustomersTable({
  customers,
  currency = 'USD',
  isLoading,
  search,
  onSearchChange,
  statusFilter,
  onStatusFilterChange,
  paymentFilter,
  onPaymentFilterChange,
  copyingMessageId,
  onAddCustomer,
  onOpenMessageSettings,
  onSyncStremio,
  onCopyWelcomeMessage,
  onCopyRenewalMessage,
  onViewDetails,
  onRecordPayment,
  onRequestRemove,
}: CustomersTableProps) {
  const captionId = useId();

  return (
    <section className="rounded-2xl border border-zinc-800/90 bg-zinc-900/50">
      {/* Toolbar */}
      <div className="flex flex-col gap-3 border-b border-zinc-800/80 p-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-1 flex-wrap items-center gap-2.5">
          <div className="relative min-w-[220px] flex-1 sm:max-w-sm">
            <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-500" />
            <input
              type="search"
              value={search}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search name, email, Stremio email, auth ID…"
              aria-label="Search customers"
              className="w-full rounded-xl border border-zinc-800 bg-zinc-950 py-2 pr-3 pl-9 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-violet-500 focus:outline-none"
            />
          </div>

          <select
            value={statusFilter}
            onChange={(e) => onStatusFilterChange(e.target.value as CustomerStatus | '')}
            aria-label="Filter by customer status"
            className="rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200 focus:border-violet-500 focus:outline-none"
          >
            <option value="">All Statuses</option>
            <option value="active">Active</option>
            <option value="expiring_soon">Expiring Soon</option>
            <option value="expired">Expired</option>
            <option value="removed">Removed</option>
          </select>

          <select
            value={paymentFilter}
            onChange={(e) => onPaymentFilterChange(e.target.value as PaymentStatus | '')}
            aria-label="Filter by payment status"
            className="rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-200 focus:border-violet-500 focus:outline-none"
          >
            <option value="">All Payments</option>
            <option value="paid">Paid</option>
            <option value="pending">Pending</option>
            <option value="overdue">Overdue</option>
            <option value="comped">Comped</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onOpenMessageSettings}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-zinc-700 bg-zinc-900 px-3.5 py-2 text-sm font-medium text-zinc-200 transition hover:bg-zinc-800 hover:text-white"
          >
            <MessageSquareText className="h-4 w-4 text-violet-400" />
            <span>Message Templates</span>
          </button>

          <button
            type="button"
            onClick={onAddCustomer}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-violet-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-violet-500"
          >
            <UserPlus className="h-4 w-4" />
            <span>Add Customer</span>
          </button>
        </div>
      </div>

      {/* Table */}
      <div
        tabIndex={0}
        role="region"
        aria-labelledby={captionId}
        className="table-wrapper max-h-[62vh]"
      >
        <table className="responsive-table text-left text-sm">
          <caption id={captionId} className="sr-only">
            Managed TorBox and Stremio customers
          </caption>
          <thead className="bg-zinc-900/95 text-xs font-medium tracking-wide text-zinc-400 uppercase backdrop-blur">
            <tr>
              <th scope="col" className="border-b border-zinc-800 px-4 py-3">
                Name
              </th>
              <th scope="col" className="border-b border-zinc-800 px-4 py-3">
                Email
              </th>
              <th scope="col" className="border-b border-zinc-800 px-4 py-3">
                Plan &amp; Status
              </th>
              <th scope="col" className="border-b border-zinc-800 px-4 py-3">
                TorBox Pool Exp.
              </th>
              <th scope="col" className="border-b border-zinc-800 px-4 py-3">
                Billing &amp; Renewal
              </th>
              <th scope="col" className="border-b border-zinc-800 px-4 py-3">
                Stremio Account
              </th>
              <th scope="col" className="border-b border-zinc-800 px-4 py-3 text-right">
                Actions
              </th>
            </tr>
          </thead>

          <tbody className="divide-y divide-zinc-800/70">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-4 py-12 text-center text-zinc-500">
                  Loading cached customers…
                </td>
              </tr>
            ) : customers.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-12 text-center">
                  <p className="text-sm font-medium text-zinc-300">No customers match your filters</p>
                  <p className="mt-1 text-xs text-zinc-500">
                    Click &ldquo;Add Customer&rdquo; to provision a new TorBox seat, or &ldquo;Sync Now&rdquo; to import existing vendor users.
                  </p>
                </td>
              </tr>
            ) : (
              customers.map((customer) => {
                const exp = formatCountdown(customer.premium_expires_at);
                const due = formatDueCountdown(customer.next_payment_due_at);
                const isRemoved = customer.status === 'removed';
                const isComped =
                  customer.billing_cycle === 'comped' || customer.payment_status === 'comped';
                return (
                  <tr
                    key={customer.id}
                    className={`transition hover:bg-zinc-800/35 ${isRemoved ? 'opacity-65' : ''}`}
                  >
                    <th
                      scope="row"
                      data-label="Name"
                      className="px-4 py-3 font-medium text-zinc-100"
                    >
                      <div className="flex items-center gap-2">
                        <span>{customer.full_name}</span>
                        {customer.has_api_token && (
                          <span title="Encrypted TorBox API token stored">
                            <KeyRound className="h-3.5 w-3.5 text-emerald-400" />
                          </span>
                        )}
                      </div>
                    </th>
                    <td data-label="Email" className="px-4 py-3 text-zinc-300">
                      <div className="max-w-[210px] truncate">{customer.email}</div>
                    </td>
                    <td data-label="Plan & Status" className="px-4 py-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="rounded-md bg-zinc-800 px-2 py-0.5 text-xs text-zinc-300">
                          {customer.plan_name}
                        </span>
                        <CustomerStatusBadge status={customer.status} />
                      </div>
                    </td>
                    <td data-label="TorBox Expiration" className="px-4 py-3 tabular-nums">
                      <div className="text-zinc-200">{formatShortDate(customer.premium_expires_at)}</div>
                      <div
                        className={`text-xs ${
                          exp.expired
                            ? 'text-rose-400'
                            : exp.daysRemaining !== null && exp.daysRemaining <= 7
                              ? 'text-amber-300'
                              : 'text-zinc-500'
                        }`}
                      >
                        {exp.label}
                      </div>
                    </td>
                    <td data-label="Billing & Renewal" className="px-4 py-3 tabular-nums">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <PaymentStatusBadge status={customer.payment_status} />
                        {!isComped && (
                          <span className="text-xs font-medium text-zinc-200">
                            {formatCurrency(customer.effective_price_cents, currency)}/
                            {formatBillingCycleShort(customer.billing_cycle)}
                          </span>
                        )}
                      </div>
                      <div className="mt-1 text-xs">
                        {isComped ? (
                          <span className="text-zinc-500">Free / Comped</span>
                        ) : customer.next_payment_due_at ? (
                          <span
                            className={
                              due.overdue
                                ? 'font-medium text-rose-400'
                                : due.dueSoon
                                  ? 'font-medium text-amber-300'
                                  : 'text-zinc-400'
                            }
                          >
                            {formatShortDate(customer.next_payment_due_at)} · {due.label}
                          </span>
                        ) : (
                          <span className="text-zinc-500">
                            {customer.payment_method
                              ? formatPaymentMethodLabel(customer.payment_method)
                              : 'No due date'}
                          </span>
                        )}
                      </div>
                    </td>
                    <td data-label="Stremio Account" className="px-4 py-3 text-zinc-400">
                      <div className="max-w-[190px] truncate text-zinc-300">
                        {customer.stremio_email || customer.email}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px]">
                        {customer.stremio_synced_addons.length > 0 ? (
                          <span
                            title={`Synced to Stremio: ${customer.stremio_synced_addons.join(', ')}`}
                            className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-emerald-300"
                          >
                            <CheckCircle2 className="h-3 w-3" />
                            Synced ({customer.stremio_synced_addons.length})
                          </span>
                        ) : customer.has_stremio_password ? (
                          <span className="rounded-full border border-zinc-700 bg-zinc-800/80 px-2 py-0.5 text-zinc-300">
                            Login saved
                          </span>
                        ) : (
                          <span className="text-zinc-600">Not set up</span>
                        )}
                      </div>
                    </td>
                    <td data-label="Actions" className="px-4 py-3">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => onSyncStremio(customer)}
                          disabled={isRemoved}
                          title="Push addons directly to their Stremio account"
                          className="inline-flex items-center gap-1 rounded-lg border border-zinc-700 bg-zinc-800/80 px-2 py-1.5 text-xs font-medium text-zinc-200 transition hover:border-violet-500/60 hover:bg-violet-500/15 hover:text-violet-200 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                          <Tv className="h-3.5 w-3.5" />
                          <span className="hidden 2xl:inline">Stremio</span>
                        </button>

                        <button
                          type="button"
                          onClick={() => onCopyWelcomeMessage(customer)}
                          disabled={isRemoved || copyingMessageId === `welcome:${customer.id}`}
                          title="Copy Welcome Login Message (Email + Password for WhatsApp/iMessage)"
                          className="rounded-lg border border-violet-500/30 bg-violet-500/10 p-1.5 text-violet-300 transition hover:bg-violet-500/20 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                          <Send className="h-3.5 w-3.5" />
                        </button>

                        {!isRemoved && !isComped && (
                          <button
                            type="button"
                            onClick={() => onCopyRenewalMessage(customer)}
                            disabled={copyingMessageId === `renewal:${customer.id}`}
                            title="Copy Renewal Reminder message with your payment handle"
                            className={`rounded-lg border p-1.5 transition disabled:opacity-40 ${
                              customer.payment_status === 'overdue' || due.overdue
                                ? 'border-rose-500/40 bg-rose-500/15 text-rose-300 hover:bg-rose-500/25'
                                : due.dueSoon
                                  ? 'border-amber-500/40 bg-amber-500/15 text-amber-300 hover:bg-amber-500/25'
                                  : 'border-zinc-800 bg-zinc-900 text-zinc-400 hover:border-zinc-700 hover:bg-zinc-800 hover:text-zinc-200'
                            }`}
                          >
                            <BellRing className="h-3.5 w-3.5" />
                          </button>
                        )}

                        <button
                          type="button"
                          onClick={() => onViewDetails(customer)}
                          title="View & edit customer details"
                          className="rounded-lg border border-zinc-800 bg-zinc-900 p-1.5 text-zinc-300 transition hover:border-zinc-700 hover:bg-zinc-800 hover:text-white"
                        >
                          <Eye className="h-3.5 w-3.5" />
                        </button>

                        {!isRemoved && !isComped && (
                          <button
                            type="button"
                            onClick={() => onRecordPayment(customer)}
                            title="Record Payment & advance due date"
                            className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-1.5 text-emerald-300 transition hover:bg-emerald-500/20"
                          >
                            <DollarSign className="h-3.5 w-3.5" />
                          </button>
                        )}

                        {!isRemoved && (
                          <button
                            type="button"
                            onClick={() => onRequestRemove(customer)}
                            title="Remove / Unlink customer"
                            className="rounded-lg border border-rose-500/20 bg-rose-500/10 p-1.5 text-rose-300 transition hover:bg-rose-500/20"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
