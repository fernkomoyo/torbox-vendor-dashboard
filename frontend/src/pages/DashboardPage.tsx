import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import { formatCurrency } from '../lib/format';
import type {
  BillingSettingsUpdate,
  Customer,
  CustomerStatus,
  PaymentStatus,
  ProvisionCustomerPayload,
  ProvisionCustomerResponse,
  RecordPaymentPayload,
} from '../lib/types';
import { OverviewCards } from '../components/OverviewCards';
import { CustomersTable } from '../components/CustomersTable';
import { AddCustomerModal } from '../components/AddCustomerModal';
import { CustomerDetailModal } from '../components/CustomerDetailModal';
import { ConfirmRemoveModal } from '../components/ConfirmRemoveModal';
import { RecordPaymentModal } from '../components/RecordPaymentModal';
import { BillingSettingsModal } from '../components/BillingSettingsModal';
import { useToast } from '../components/Toast';

export function DashboardPage() {
  const queryClient = useQueryClient();
  const { notify } = useToast();

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<CustomerStatus | ''>('');
  const [paymentFilter, setPaymentFilter] = useState<PaymentStatus | ''>('');

  const [showAddModal, setShowAddModal] = useState(false);
  const [showBillingSettings, setShowBillingSettings] = useState(false);
  const [provisionResult, setProvisionResult] = useState<ProvisionCustomerResponse | null>(null);
  const [provisionError, setProvisionError] = useState<string | null>(null);

  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(null);
  const [recordingPaymentFor, setRecordingPaymentFor] = useState<Customer | null>(null);
  const [removingCustomer, setRemovingCustomer] = useState<Customer | null>(null);
  const [copyingCustomerId, setCopyingCustomerId] = useState<string | null>(null);

  const overviewQuery = useQuery({
    queryKey: ['overview'],
    queryFn: api.getOverview,
  });

  const customersQuery = useQuery({
    queryKey: ['customers', search, statusFilter, paymentFilter],
    queryFn: () =>
      api.listCustomers({
        search,
        status: statusFilter,
        payment_status: paymentFilter,
      }),
  });

  const templatesQuery = useQuery({
    queryKey: ['templates'],
    queryFn: api.listTemplates,
  });

  const invalidateDashboard = () => {
    queryClient.invalidateQueries({ queryKey: ['overview'] });
    queryClient.invalidateQueries({ queryKey: ['customers'] });
    queryClient.invalidateQueries({ queryKey: ['audit-logs'] });
  };

  const syncMutation = useMutation({
    mutationFn: (backfillTokens: boolean) => api.syncWithTorBox(backfillTokens),
    onSuccess: (res) => {
      invalidateDashboard();
      notify(
        `Synced ${res.synced_accounts} TorBox accounts (${res.created_customers} new, ${res.updated_customers} updated${res.tokens_backfilled ? `, ${res.tokens_backfilled} keys encrypted` : ''}).`,
        'success'
      );
    },
    onError: (err) => {
      notify(err instanceof Error ? err.message : 'TorBox sync failed', 'error');
    },
  });

  const provisionMutation = useMutation({
    mutationFn: (payload: ProvisionCustomerPayload) => api.provisionCustomer(payload),
    onSuccess: (res) => {
      setProvisionError(null);
      setProvisionResult(res);
      invalidateDashboard();
      notify(`Provisioned ${res.customer.email} in TorBox`, 'success');
    },
    onError: (err) => {
      const msg = err instanceof Error ? err.message : 'Provisioning failed';
      setProvisionError(msg);
      notify(msg, 'error');
    },
  });

  const recordPaymentMutation = useMutation({
    mutationFn: ({ customer, payload }: { customer: Customer; payload: RecordPaymentPayload }) =>
      api.recordCustomerPayment(customer.id, payload),
    onSuccess: (res) => {
      setRecordingPaymentFor(null);
      if (selectedCustomer?.id === res.customer.id) {
        setSelectedCustomer(res.customer);
      }
      queryClient.invalidateQueries({ queryKey: ['customer-payments', res.customer.id] });
      invalidateDashboard();
      const currency = overviewQuery.data?.billing?.currency ?? 'USD';
      notify(
        `Recorded ${formatCurrency(res.payment.amount_cents, currency)} payment for ${res.customer.full_name}`,
        'success'
      );
    },
    onError: (err) => {
      notify(err instanceof Error ? err.message : 'Failed to record payment', 'error');
    },
  });

  const billingSettingsMutation = useMutation({
    mutationFn: (payload: BillingSettingsUpdate) => api.updateBillingSettings(payload),
    onSuccess: () => {
      setShowBillingSettings(false);
      invalidateDashboard();
      notify('Billing & TorBox partner tier settings saved', 'success');
    },
    onError: (err) => {
      notify(err instanceof Error ? err.message : 'Failed to save billing settings', 'error');
    },
  });

  const removeMutation = useMutation({
    mutationFn: ({
      customer,
      unlinkInTorBox,
      deleteAIOStreams,
      reason,
    }: {
      customer: Customer;
      unlinkInTorBox: boolean;
      deleteAIOStreams: boolean;
      reason: string;
    }) =>
      api.removeCustomer(customer.id, {
        unlink_in_torbox: unlinkInTorBox,
        delete_aiostreams: deleteAIOStreams,
        reason: reason || undefined,
      }),
    onSuccess: (res) => {
      setRemovingCustomer(null);
      invalidateDashboard();
      notify(res.detail, 'success');
    },
    onError: (err) => {
      notify(err instanceof Error ? err.message : 'Failed to remove customer', 'error');
    },
  });

  const handleCopyAddonUrl = async (customer: Customer) => {
    setCopyingCustomerId(customer.id);
    try {
      const res = await api.generateAddonUrl(customer.id);
      await navigator.clipboard.writeText(res.manifest_url);
      notify(`Copied ${res.template_name} URL for ${customer.full_name}`, 'success');
      queryClient.invalidateQueries({ queryKey: ['audit-logs'] });
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not copy addon URL', 'error');
    } finally {
      setCopyingCustomerId(null);
    }
  };

  const currency = overviewQuery.data?.billing?.currency ?? 'USD';
  const defaultPriceCents =
    overviewQuery.data?.billing?.settings.default_customer_price_cents ?? 500;
  const activeBillableSeats =
    overviewQuery.data?.billing?.torbox_invoice.billable_seats ??
    overviewQuery.data?.active_customers ??
    0;

  return (
    <div className="space-y-6">
      <OverviewCards
        overview={overviewQuery.data}
        isLoading={overviewQuery.isLoading}
        isSyncing={syncMutation.isPending}
        onSync={(backfill) => syncMutation.mutate(backfill)}
        onOpenBillingSettings={() => setShowBillingSettings(true)}
        onFilterOverdue={() => setPaymentFilter('overdue')}
      />

      <CustomersTable
        customers={customersQuery.data?.items ?? []}
        currency={currency}
        isLoading={customersQuery.isLoading}
        search={search}
        onSearchChange={setSearch}
        statusFilter={statusFilter}
        onStatusFilterChange={setStatusFilter}
        paymentFilter={paymentFilter}
        onPaymentFilterChange={setPaymentFilter}
        copyingCustomerId={copyingCustomerId}
        onAddCustomer={() => {
          setProvisionResult(null);
          setProvisionError(null);
          setShowAddModal(true);
        }}
        onCopyAddonUrl={handleCopyAddonUrl}
        onViewDetails={(c) => setSelectedCustomer(c)}
        onRecordPayment={(c) => setRecordingPaymentFor(c)}
        onRequestRemove={(c) => setRemovingCustomer(c)}
      />

      <AddCustomerModal
        open={showAddModal}
        templates={templatesQuery.data ?? []}
        defaultPriceCents={defaultPriceCents}
        isSubmitting={provisionMutation.isPending}
        result={provisionResult}
        errorMessage={provisionError}
        onClose={() => {
          setShowAddModal(false);
          setProvisionResult(null);
          setProvisionError(null);
        }}
        onSubmit={(payload) => provisionMutation.mutate(payload)}
      />

      <CustomerDetailModal
        customer={selectedCustomer}
        templates={templatesQuery.data ?? []}
        currency={currency}
        onClose={() => setSelectedCustomer(null)}
        onUpdated={(updated) => {
          setSelectedCustomer(updated);
          invalidateDashboard();
        }}
        onRecordPayment={(c) => setRecordingPaymentFor(c)}
      />

      <RecordPaymentModal
        customer={recordingPaymentFor}
        currency={currency}
        isSubmitting={recordPaymentMutation.isPending}
        onClose={() => setRecordingPaymentFor(null)}
        onSubmit={(customer, payload) => recordPaymentMutation.mutate({ customer, payload })}
      />

      <BillingSettingsModal
        open={showBillingSettings}
        settings={overviewQuery.data?.billing?.settings ?? null}
        activeSeats={activeBillableSeats}
        isSaving={billingSettingsMutation.isPending}
        onClose={() => setShowBillingSettings(false)}
        onSave={(payload) => billingSettingsMutation.mutate(payload)}
      />

      <ConfirmRemoveModal
        customer={removingCustomer}
        isRemoving={removeMutation.isPending}
        onClose={() => setRemovingCustomer(null)}
        onConfirm={(customer, unlinkInTorBox, deleteAIOStreams, reason) =>
          removeMutation.mutate({ customer, unlinkInTorBox, deleteAIOStreams, reason })
        }
      />
    </div>
  );
}
