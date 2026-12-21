import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import { formatCurrency } from '../lib/format';
import type {
  BillingSettingsUpdate,
  Customer,
  CustomerStatus,
  MessageSettingsUpdate,
  PaymentStatus,
  ProvisionCustomerPayload,
  ProvisionCustomerResponse,
  RecordPaymentPayload,
  StremioSyncAddonsPayload,
  StremioSyncAddonsResponse,
} from '../lib/types';
import { OverviewCards } from '../components/OverviewCards';
import { CustomersTable } from '../components/CustomersTable';
import { AddCustomerModal } from '../components/AddCustomerModal';
import { CustomerDetailModal } from '../components/CustomerDetailModal';
import { ConfirmRemoveModal } from '../components/ConfirmRemoveModal';
import { RecordPaymentModal } from '../components/RecordPaymentModal';
import { BillingSettingsModal } from '../components/BillingSettingsModal';
import { StremioSyncModal } from '../components/StremioSyncModal';
import { MessageTemplatesModal } from '../components/MessageTemplatesModal';
import { useToast } from '../components/Toast';

export function DashboardPage() {
  const queryClient = useQueryClient();
  const { notify } = useToast();

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<CustomerStatus | ''>('');
  const [paymentFilter, setPaymentFilter] = useState<PaymentStatus | ''>('');

  const [showAddModal, setShowAddModal] = useState(false);
  const [showBillingSettings, setShowBillingSettings] = useState(false);
  const [showMessageSettings, setShowMessageSettings] = useState(false);
  const [provisionResult, setProvisionResult] = useState<ProvisionCustomerResponse | null>(null);
  const [provisionError, setProvisionError] = useState<string | null>(null);

  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(null);
  const [recordingPaymentFor, setRecordingPaymentFor] = useState<Customer | null>(null);
  const [syncingStremioFor, setSyncingStremioFor] = useState<Customer | null>(null);
  const [stremioSyncResult, setStremioSyncResult] = useState<StremioSyncAddonsResponse | null>(null);
  const [stremioSyncError, setStremioSyncError] = useState<string | null>(null);
  const [removingCustomer, setRemovingCustomer] = useState<Customer | null>(null);
  const [copyingMessageId, setCopyingMessageId] = useState<string | null>(null);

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

  const messageSettingsQuery = useQuery({
    queryKey: ['message-settings'],
    queryFn: api.getMessageSettings,
    enabled: showMessageSettings,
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

  const stremioSyncMutation = useMutation({
    mutationFn: ({ customer, payload }: { customer: Customer; payload: StremioSyncAddonsPayload }) =>
      api.syncStremioAddons(customer.id, payload),
    onSuccess: (res) => {
      setStremioSyncError(null);
      setStremioSyncResult(res);
      if (selectedCustomer?.id === res.customer.id) {
        setSelectedCustomer(res.customer);
      }
      invalidateDashboard();
      notify(res.detail, 'success');
    },
    onError: (err) => {
      const msg = err instanceof Error ? err.message : 'Stremio addon sync failed';
      setStremioSyncError(msg);
      notify(msg, 'error');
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

  const messageSettingsMutation = useMutation({
    mutationFn: (payload: MessageSettingsUpdate) => api.updateMessageSettings(payload),
    onSuccess: () => {
      setShowMessageSettings(false);
      queryClient.invalidateQueries({ queryKey: ['message-settings'] });
      queryClient.invalidateQueries({ queryKey: ['audit-logs'] });
      notify('Message templates & payment handles saved', 'success');
    },
    onError: (err) => {
      notify(err instanceof Error ? err.message : 'Failed to save message settings', 'error');
    },
  });

  const resetTemplatesMutation = useMutation({
    mutationFn: api.resetMessageTemplates,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['message-settings'] });
      notify('Restored default Welcome & Renewal templates', 'info');
    },
    onError: (err) => {
      notify(err instanceof Error ? err.message : 'Could not reset templates', 'error');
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

  const handleCopyWelcomeMessage = async (customer: Customer) => {
    const key = `welcome:${customer.id}`;
    setCopyingMessageId(key);
    try {
      const res = await api.generateWelcomeMessage(customer.id);
      await navigator.clipboard.writeText(res.message);
      queryClient.invalidateQueries({ queryKey: ['audit-logs'] });
      if (!res.has_stremio_password) {
        notify(
          `Copied welcome message for ${customer.full_name} (tip: save or sync their Stremio password first)`,
          'info'
        );
      } else {
        notify(`Copied Welcome Login Message for ${customer.full_name}`, 'success');
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not copy welcome message', 'error');
    } finally {
      setCopyingMessageId(null);
    }
  };

  const handleCopyRenewalMessage = async (customer: Customer) => {
    const key = `renewal:${customer.id}`;
    setCopyingMessageId(key);
    try {
      const res = await api.generateRenewalMessage(customer.id);
      await navigator.clipboard.writeText(res.message);
      if (res.missing_fields.includes('payment_handle')) {
        notify(
          `Copied renewal reminder for ${customer.full_name} (set your Zelle/Venmo handle in Message Templates)`,
          'info'
        );
      } else {
        notify(`Copied Renewal Reminder for ${customer.full_name}`, 'success');
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not copy renewal reminder', 'error');
    } finally {
      setCopyingMessageId(null);
    }
  };

  const openStremioSync = (customer: Customer) => {
    setStremioSyncResult(null);
    setStremioSyncError(null);
    setSyncingStremioFor(customer);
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
        copyingMessageId={copyingMessageId}
        onAddCustomer={() => {
          setProvisionResult(null);
          setProvisionError(null);
          setShowAddModal(true);
        }}
        onOpenMessageSettings={() => setShowMessageSettings(true)}
        onSyncStremio={openStremioSync}
        onCopyWelcomeMessage={handleCopyWelcomeMessage}
        onCopyRenewalMessage={handleCopyRenewalMessage}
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
        onLaunchStremioSync={openStremioSync}
        onCopyWelcomeMessage={handleCopyWelcomeMessage}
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
        onSyncStremio={openStremioSync}
        onCopyWelcomeMessage={handleCopyWelcomeMessage}
        onCopyRenewalMessage={handleCopyRenewalMessage}
      />

      <StremioSyncModal
        customer={syncingStremioFor}
        templates={templatesQuery.data ?? []}
        isSubmitting={stremioSyncMutation.isPending}
        result={stremioSyncResult}
        errorMessage={stremioSyncError}
        onClose={() => {
          setSyncingStremioFor(null);
          setStremioSyncResult(null);
          setStremioSyncError(null);
        }}
        onSubmit={(customer, payload) => stremioSyncMutation.mutate({ customer, payload })}
        onCopyWelcomeMessage={handleCopyWelcomeMessage}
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

      <MessageTemplatesModal
        open={showMessageSettings}
        settings={messageSettingsQuery.data ?? null}
        isSaving={messageSettingsMutation.isPending}
        isResetting={resetTemplatesMutation.isPending}
        onClose={() => setShowMessageSettings(false)}
        onSave={(payload) => messageSettingsMutation.mutate(payload)}
        onResetTemplates={() => resetTemplatesMutation.mutate()}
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
