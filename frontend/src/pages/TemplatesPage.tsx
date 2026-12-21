import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link2, Loader2, Pencil, Plus, Star, Trash2 } from 'lucide-react';
import { api } from '../lib/api';
import type { AddonTemplate, AddonTemplatePayload } from '../lib/types';
import { ModalDialog } from '../components/ModalDialog';
import { useToast } from '../components/Toast';

export function TemplatesPage() {
  const queryClient = useQueryClient();
  const { notify } = useToast();

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<AddonTemplate | null>(null);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [urlTemplate, setUrlTemplate] = useState('');
  const [isDefault, setIsDefault] = useState(false);

  const templatesQuery = useQuery({
    queryKey: ['templates'],
    queryFn: api.listTemplates,
  });

  const saveMutation = useMutation({
    mutationFn: (payload: AddonTemplatePayload) =>
      editing ? api.updateTemplate(editing.id, payload) : api.createTemplate(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['templates'] });
      queryClient.invalidateQueries({ queryKey: ['audit-logs'] });
      notify(editing ? 'Template updated' : 'Template created', 'success');
      closeModal();
    },
    onError: (err) => {
      notify(err instanceof Error ? err.message : 'Failed to save template', 'error');
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteTemplate(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['templates'] });
      queryClient.invalidateQueries({ queryKey: ['audit-logs'] });
      notify('Template deleted', 'success');
    },
    onError: (err) => {
      notify(err instanceof Error ? err.message : 'Failed to delete template', 'error');
    },
  });

  const setDefaultMutation = useMutation({
    mutationFn: (id: string) => api.updateTemplate(id, { is_default: true }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['templates'] });
      notify('Default template updated', 'success');
    },
    onError: (err) => {
      notify(err instanceof Error ? err.message : 'Failed to update default', 'error');
    },
  });

  const openNew = () => {
    setEditing(null);
    setName('');
    setDescription('');
    setUrlTemplate('https://aiostreams.elfhosted.com/stremio/{api_token}/manifest.json');
    setIsDefault((templatesQuery.data?.length ?? 0) === 0);
    setModalOpen(true);
  };

  const openEdit = (tpl: AddonTemplate) => {
    setEditing(tpl);
    setName(tpl.name);
    setDescription(tpl.description ?? '');
    setUrlTemplate(tpl.url_template);
    setIsDefault(tpl.is_default);
    setModalOpen(true);
  };

  const closeModal = () => {
    setModalOpen(false);
    setEditing(null);
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    saveMutation.mutate({
      name: name.trim(),
      description: description.trim() || null,
      url_template: urlTemplate.trim(),
      is_default: isDefault,
    });
  };

  const previewUrl = urlTemplate.replace('{api_token}', 'tb_demo_key_••••••••');

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-zinc-100">Stremio Addon URL Templates</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Configure manifest URL templates with <code className="rounded bg-zinc-800 px-1.5 py-0.5 text-violet-300">{'{api_token}'}</code>{' '}
            (and optional <code className="rounded bg-zinc-800 px-1.5 py-0.5 text-zinc-300">{'{email}'}</code> /{' '}
            <code className="rounded bg-zinc-800 px-1.5 py-0.5 text-zinc-300">{'{stremio_email}'}</code>) for one-click customer setup links.
          </p>
        </div>

        <button
          type="button"
          onClick={openNew}
          className="inline-flex items-center gap-2 rounded-xl bg-violet-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-violet-500"
        >
          <Plus className="h-4 w-4" />
          <span>New Template</span>
        </button>
      </div>

      {templatesQuery.isLoading ? (
        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-10 text-center text-sm text-zinc-500">
          Loading templates…
        </div>
      ) : (templatesQuery.data?.length ?? 0) === 0 ? (
        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-10 text-center text-sm text-zinc-400">
          No addon templates configured yet. Create your first template to enable one-click Stremio links.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {templatesQuery.data?.map((tpl) => (
            <article
              key={tpl.id}
              className={`flex flex-col justify-between rounded-2xl border p-5 transition ${
                tpl.is_default
                  ? 'border-violet-500/40 bg-violet-500/5'
                  : 'border-zinc-800 bg-zinc-900/60'
              }`}
            >
              <div>
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <Link2 className="h-4 w-4 text-violet-400" />
                    <h2 className="font-semibold text-zinc-100">{tpl.name}</h2>
                    {tpl.is_default && (
                      <span className="inline-flex items-center gap-1 rounded-full border border-violet-500/40 bg-violet-500/15 px-2 py-0.5 text-[11px] font-medium text-violet-200">
                        <Star className="h-3 w-3 fill-current" />
                        Default
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-1">
                    {!tpl.is_default && (
                      <button
                        type="button"
                        onClick={() => setDefaultMutation.mutate(tpl.id)}
                        title="Set as default template"
                        className="rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-300 hover:border-violet-500/40 hover:text-violet-200"
                      >
                        Set Default
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => openEdit(tpl)}
                      aria-label={`Edit ${tpl.name}`}
                      className="rounded-lg border border-zinc-800 bg-zinc-900 p-1.5 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteMutation.mutate(tpl.id)}
                      aria-label={`Delete ${tpl.name}`}
                      className="rounded-lg border border-rose-500/20 bg-rose-500/10 p-1.5 text-rose-300 hover:bg-rose-500/20"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                {tpl.description && (
                  <p className="mt-2 text-xs text-zinc-400">{tpl.description}</p>
                )}

                <div className="mt-3 break-all rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2.5 font-mono text-xs text-zinc-200">
                  {tpl.url_template}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}

      <ModalDialog
        open={modalOpen}
        onClose={closeModal}
        title={editing ? 'Edit Addon Template' : 'Create Addon Template'}
        subtitle="Use {api_token} where the customer's decrypted TorBox API token should be injected."
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="tpl-name" className="block text-xs font-medium text-zinc-300">
              Template Name *
            </label>
            <input
              id="tpl-name"
              type="text"
              required
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="AIOStreams (4K + TorBox)"
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="tpl-url" className="block text-xs font-medium text-zinc-300">
              Manifest URL Template *
            </label>
            <input
              id="tpl-url"
              type="text"
              required
              value={urlTemplate}
              onChange={(e) => setUrlTemplate(e.target.value)}
              placeholder="https://aiostreams.elfhosted.com/stremio/{api_token}/manifest.json"
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-100 focus:border-violet-500 focus:outline-none"
            />
            {!urlTemplate.includes('{api_token}') && (
              <p className="mt-1 text-xs text-amber-400">
                Template must contain the <code>{'{api_token}'}</code> placeholder.
              </p>
            )}
          </div>

          <div className="rounded-xl border border-zinc-800 bg-zinc-950/70 p-3">
            <span className="text-[11px] font-medium tracking-wide text-zinc-500 uppercase">
              Preview (masked token)
            </span>
            <p className="mt-1 break-all font-mono text-xs text-violet-300">{previewUrl || '—'}</p>
          </div>

          <div>
            <label htmlFor="tpl-desc" className="block text-xs font-medium text-zinc-300">
              Description <span className="text-zinc-500">(optional)</span>
            </label>
            <input
              id="tpl-desc"
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="What this addon setup includes"
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
            />
          </div>

          <label className="flex items-center gap-2 text-sm text-zinc-200">
            <input
              type="checkbox"
              checked={isDefault}
              onChange={(e) => setIsDefault(e.target.checked)}
              className="h-4 w-4 rounded border-zinc-700 bg-zinc-900"
            />
            <span>Use as default template for one-click &ldquo;Copy Addon URL&rdquo;</span>
          </label>

          <div className="flex items-center justify-end gap-2.5 border-t border-zinc-800 pt-4">
            <button
              type="button"
              onClick={closeModal}
              className="rounded-xl border border-zinc-800 bg-zinc-900 px-4 py-2 text-sm font-medium text-zinc-300 hover:bg-zinc-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saveMutation.isPending || !urlTemplate.includes('{api_token}')}
              className="inline-flex items-center gap-2 rounded-xl bg-violet-600 px-4 py-2 text-sm font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
            >
              {saveMutation.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>{editing ? 'Update Template' : 'Create Template'}</span>
            </button>
          </div>
        </form>
      </ModalDialog>
    </div>
  );
}
