import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import type {
  Customer,
  CustomerStatus,
  PaymentStatus,
  ProvisionCustomerPayload,
  ProvisionCustomerResponse,
} from '../lib/types';
import { OverviewCards } from '../components/OverviewCards';
import { CustomersTable } from '../components/CustomersTable';
import { AddCustomerModal } from '../components/AddCustomerModal';
import { CustomerDetailModal } from '../components/CustomerDetailModal';
import { ConfirmRemoveModal } from '../components/ConfirmRemoveModal';
import { useToast } from '../components/Toast';

export function DashboardPage() {
  const queryClient = useQueryClient();
  const { notify } = useToast();

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<CustomerStatus | ''>('');
  const [paymentFilter, setPaymentFilter] = useState<PaymentStatus | ''>('');

  const [showAddModal, setShowAddModal] = useState(false);
  const [provisionResult, setProvisionResult] = useState<ProvisionCustomerResponse | null>(null);
  const [provisionError, setProvisionError] = useState<string | null>(null);

  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(null);
  const [removingCustomer, setRemovingCustomer] = useState<Customer | null>(null);
  const [copyingCustomerId, setCopyingCustomerId] = useState<string | null>(null);
  const [markingPaidId, setMarkingPaidId] = useState<string | null>(null);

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

  const handleMarkPaid = async (customer: Customer) => {
    setMarkingPaidId(customer.id);
    try {
      await api.markCustomerPaid(customer.id);
      invalidateDashboard();
      notify(`Marked ${customer.full_name} as Paid`, 'success');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to mark paid', 'error');
    } finally {
      setMarkingPaidId(null);
    }
  };

  return (
    <div className="space-y-6">
      <OverviewCards
        overview={overviewQuery.data}
        isLoading={overviewQuery.isLoading}
        isSyncing={syncMutation.isPending}
        onSync={(backfill) => syncMutation.mutate(backfill)}
      />

      <CustomersTable
        customers={customersQuery.data?.items ?? []}
        isLoading={customersQuery.isLoading}
        search={search}
        onSearchChange={setSearch}
        statusFilter={statusFilter}
        onStatusFilterChange={setStatusFilter}
        paymentFilter={paymentFilter}
        onPaymentFilterChange={setPaymentFilter}
        copyingCustomerId={copyingCustomerId}
        markingPaidId={markingPaidId}
        onAddCustomer={() => {
          setProvisionResult(null);
          setProvisionError(null);
          setShowAddModal(true);
        }}
        onCopyAddonUrl={handleCopyAddonUrl}
        onViewDetails={(c) => setSelectedCustomer(c)}
        onMarkPaid={handleMarkPaid}
        onRequestRemove={(c) => setRemovingCustomer(c)}
      />

      <AddCustomerModal
        open={showAddModal}
        templates={templatesQuery.data ?? []}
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
        onClose={() => setSelectedCustomer(null)}
        onUpdated={(updated) => {
          setSelectedCustomer(updated);
          invalidateDashboard();
        }}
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
