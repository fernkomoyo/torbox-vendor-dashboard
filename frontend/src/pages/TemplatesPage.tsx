import { useState, type ChangeEvent, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  FileJson,
  Globe,
  Link2,
  Loader2,
  Pencil,
  Plus,
  Send,
  Star,
  Trash2,
  Upload,
} from 'lucide-react';
import { api } from '../lib/api';
import type { AddonTemplate, AddonTemplatePayload, TemplateType } from '../lib/types';
import { ModalDialog } from '../components/ModalDialog';
import { useToast } from '../components/Toast';

export function TemplatesPage() {
  const queryClient = useQueryClient();
  const { notify } = useToast();

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<AddonTemplate | null>(null);
  const [templateType, setTemplateType] = useState<TemplateType>('aiostreams_config');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [urlTemplate, setUrlTemplate] = useState('');
  const [configText, setConfigText] = useState('');
  const [jsonError, setJsonError] = useState<string | null>(null);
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

  const pushAllMutation = useMutation({
    mutationFn: (id: string) => api.pushAIOStreamsTemplate(id),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['audit-logs'] });
      if (res.updated_count === 0 && res.failed_count === 0) {
        notify('No active customers have an AIOStreams profile on this instance yet.', 'info');
      } else if (res.failed_count > 0) {
        notify(
          `Updated ${res.updated_count} profiles; ${res.failed_count} failed (${res.errors[0] || ''}).`,
          'error'
        );
      } else {
        notify(
          `Pushed latest ${res.template_name} config to ${res.updated_count} active customer(s)!`,
          'success'
        );
      }
    },
    onError: (err) => {
      notify(err instanceof Error ? err.message : 'Bulk push failed', 'error');
    },
  });

  const openNew = (type: TemplateType = 'aiostreams_config') => {
    setEditing(null);
    setTemplateType(type);
    setName('');
    setDescription('');
    setJsonError(null);
    if (type === 'aiostreams_config') {
      setUrlTemplate('https://aiostreamsfortheweebs.midnightignite.me');
      setConfigText('');
    } else if (type === 'static_url') {
      setUrlTemplate('https://aiometadata.elfhosted.com/stremio/.../manifest.json');
      setConfigText('');
    } else {
      setUrlTemplate('https://torrentio.strem.fun/sort=qualitysize|torbox={api_token}/manifest.json');
      setConfigText('');
    }
    setIsDefault((templatesQuery.data?.length ?? 0) === 0);
    setModalOpen(true);
  };

  const openEdit = (tpl: AddonTemplate) => {
    setEditing(tpl);
    setTemplateType(tpl.template_type);
    setName(tpl.name);
    setDescription(tpl.description ?? '');
    setUrlTemplate(tpl.url_template);
    setConfigText(tpl.config_json ? JSON.stringify(tpl.config_json, null, 2) : '');
    setJsonError(null);
    setIsDefault(tpl.is_default);
    setModalOpen(true);
  };

  const closeModal = () => {
    setModalOpen(false);
    setEditing(null);
    setJsonError(null);
  };

  const handleFileUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        setJsonError('Uploaded file must contain a JSON object.');
        return;
      }
      setConfigText(JSON.stringify(parsed, null, 2));
      setJsonError(null);
      if (!name.trim() && typeof parsed.addonName === 'string') {
        setName(parsed.addonName);
      }
      notify(`Loaded ${file.name}`, 'success');
    } catch {
      setJsonError('Invalid JSON file. Please export a config JSON directly from AIOStreams.');
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    let parsedJson: Record<string, unknown> | null = null;
    if (templateType === 'aiostreams_config') {
      try {
        const obj = JSON.parse(configText);
        if (!obj || typeof obj !== 'object' || Array.isArray(obj)) {
          setJsonError('Config must be a valid JSON object.');
          return;
        }
        parsedJson = obj as Record<string, unknown>;
      } catch {
        setJsonError('Invalid JSON syntax. Paste or upload an exported AIOStreams config file.');
        return;
      }
    }

    saveMutation.mutate({
      name: name.trim(),
      description: description.trim() || null,
      template_type: templateType,
      url_template: urlTemplate.trim(),
      config_json: parsedJson,
      is_default: isDefault,
    });
  };

  const previewUrl = urlTemplate.replace('{api_token}', '<customer_api_token>');

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-zinc-100">Stremio Addons &amp; Templates</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Configure both <strong>AIOStreams v2 JSON configs</strong> (auto-provisioned per customer via{' '}
            <code className="rounded bg-zinc-800 px-1.5 py-0.5 text-fuchsia-300">POST /api/v1/user</code>) and{' '}
            <strong>URL templates</strong> (like Torrentio using{' '}
            <code className="rounded bg-zinc-800 px-1.5 py-0.5 text-violet-300">{'{api_token}'}</code>).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => openNew('aiostreams_config')}
            className="inline-flex items-center gap-2 rounded-xl bg-violet-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-violet-500"
          >
            <FileJson className="h-4 w-4" />
            <span>New AIOStreams Config</span>
          </button>
          <button
            type="button"
            onClick={() => openNew('static_url')}
            className="inline-flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-2 text-sm font-medium text-emerald-200 transition hover:bg-emerald-500/20"
          >
            <Globe className="h-4 w-4" />
            <span>New Shared Addon</span>
          </button>
          <button
            type="button"
            onClick={() => openNew('url_template')}
            className="inline-flex items-center gap-2 rounded-xl border border-zinc-700 bg-zinc-900 px-3.5 py-2 text-sm font-medium text-zinc-200 transition hover:bg-zinc-800"
          >
            <Plus className="h-4 w-4" />
            <span>New URL Template</span>
          </button>
        </div>
      </div>

      {templatesQuery.isLoading ? (
        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-10 text-center text-sm text-zinc-500">
          Loading templates…
        </div>
      ) : (templatesQuery.data?.length ?? 0) === 0 ? (
        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-10 text-center text-sm text-zinc-400">
          No addon templates configured yet. Add an AIOStreams JSON config or Torrentio URL template to enable one-click Stremio links.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {templatesQuery.data?.map((tpl) => {
            const isAIO = tpl.template_type === 'aiostreams_config';
            const isStatic = tpl.template_type === 'static_url';
            return (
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
                    <div className="flex flex-wrap items-center gap-2">
                      {isAIO ? (
                        <FileJson className="h-4 w-4 text-fuchsia-400" />
                      ) : isStatic ? (
                        <Globe className="h-4 w-4 text-emerald-400" />
                      ) : (
                        <Link2 className="h-4 w-4 text-violet-400" />
                      )}
                      <h2 className="font-semibold text-zinc-100">{tpl.name}</h2>
                      <span
                        className={`rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                          isAIO
                            ? 'border-fuchsia-500/30 bg-fuchsia-500/10 text-fuchsia-300'
                            : isStatic
                              ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                              : 'border-sky-500/30 bg-sky-500/10 text-sky-300'
                        }`}
                      >
                        {isAIO ? 'AIOStreams API' : isStatic ? 'Shared Addon' : 'URL Template'}
                      </span>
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

                  {isAIO && tpl.config_summary && (
                    <div className="mt-3 space-y-2 rounded-xl border border-zinc-800/80 bg-zinc-950/60 p-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2 text-zinc-300">
                        <span>
                          <strong>{tpl.config_summary.enabled_addon_count}</strong> enabled presets ·
                          TorBox key auto-injected
                        </span>
                        <button
                          type="button"
                          onClick={() => pushAllMutation.mutate(tpl.id)}
                          disabled={pushAllMutation.isPending}
                          title="Push this updated config to all active customers who already have an AIOStreams profile on this instance"
                          className="inline-flex items-center gap-1.5 rounded-lg border border-fuchsia-500/30 bg-fuchsia-500/10 px-2.5 py-1 text-[11px] font-medium text-fuchsia-200 hover:bg-fuchsia-500/20 disabled:opacity-50"
                        >
                          {pushAllMutation.isPending ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : (
                            <Send className="h-3 w-3" />
                          )}
                          Push Update to All Users
                        </button>
                      </div>
                      {tpl.config_summary.enabled_addons.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {tpl.config_summary.enabled_addons.map((addon) => (
                            <span
                              key={addon}
                              className="rounded bg-zinc-800/90 px-2 py-0.5 text-[11px] text-zinc-300"
                            >
                              {addon}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}

      <ModalDialog
        open={modalOpen}
        onClose={closeModal}
        title={editing ? 'Edit Addon Template' : 'Create Addon Template'}
        subtitle={
          templateType === 'aiostreams_config'
            ? 'Upload or paste an exported AIOStreams JSON config. Customer TorBox keys are injected automatically into services[id="torbox"].credentials.apiKey.'
            : templateType === 'static_url'
              ? 'A shared manifest URL (like AIOMetadata, catalogs, or subtitles) installed identically for every customer without a TorBox token.'
              : "Use {api_token} where each customer's decrypted TorBox API token should be injected."
        }
        wide={templateType === 'aiostreams_config'}
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Template Type Toggle */}
          <div className="grid grid-cols-3 gap-1.5 rounded-xl border border-zinc-800 bg-zinc-950 p-1">
            <button
              type="button"
              onClick={() => {
                setTemplateType('aiostreams_config');
                if (urlTemplate.includes('{api_token}') || urlTemplate.endsWith('manifest.json')) {
                  setUrlTemplate('https://aiostreamsfortheweebs.midnightignite.me');
                }
              }}
              className={`rounded-lg px-2.5 py-2 text-xs font-semibold transition ${
                templateType === 'aiostreams_config'
                  ? 'bg-violet-600 text-white'
                  : 'text-zinc-400 hover:text-zinc-100'
              }`}
            >
              AIOStreams JSON
            </button>
            <button
              type="button"
              onClick={() => {
                setTemplateType('static_url');
                if (!urlTemplate.endsWith('manifest.json') || urlTemplate.includes('{api_token}')) {
                  setUrlTemplate('https://aiometadata.elfhosted.com/stremio/.../manifest.json');
                }
              }}
              className={`rounded-lg px-2.5 py-2 text-xs font-semibold transition ${
                templateType === 'static_url'
                  ? 'bg-emerald-600 text-white'
                  : 'text-zinc-400 hover:text-zinc-100'
              }`}
            >
              Shared Addon (AIOMetadata)
            </button>
            <button
              type="button"
              onClick={() => {
                setTemplateType('url_template');
                if (!urlTemplate.includes('{api_token}')) {
                  setUrlTemplate(
                    'https://torrentio.strem.fun/sort=qualitysize|torbox={api_token}/manifest.json'
                  );
                }
              }}
              className={`rounded-lg px-2.5 py-2 text-xs font-semibold transition ${
                templateType === 'url_template'
                  ? 'bg-violet-600 text-white'
                  : 'text-zinc-400 hover:text-zinc-100'
              }`}
            >
              URL Template ({'{api_token}'})
            </button>
          </div>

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
              placeholder={
                templateType === 'aiostreams_config'
                  ? 'AIOStreams (MidnightIgnite)'
                  : templateType === 'static_url'
                    ? 'AIOMetadata (Tamtaro Catalogs)'
                    : 'Torrentio (TorBox)'
              }
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="tpl-url" className="block text-xs font-medium text-zinc-300">
              {templateType === 'aiostreams_config'
                ? 'AIOStreams Instance URL *'
                : templateType === 'static_url'
                  ? 'Shared Manifest URL *'
                  : 'Manifest URL Template *'}
            </label>
            <input
              id="tpl-url"
              type="text"
              required
              value={urlTemplate}
              onChange={(e) => setUrlTemplate(e.target.value)}
              placeholder={
                templateType === 'aiostreams_config'
                  ? 'https://aiostreamsfortheweebs.midnightignite.me'
                  : templateType === 'static_url'
                    ? 'https://aiometadata.elfhosted.com/stremio/<uuid>/manifest.json'
                    : 'https://torrentio.strem.fun/sort=qualitysize|torbox={api_token}/manifest.json'
              }
              className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-100 focus:border-violet-500 focus:outline-none"
            />
            {templateType === 'url_template' && !urlTemplate.includes('{api_token}') && (
              <p className="mt-1 text-xs text-amber-400">
                URL template must contain the <code>{'{api_token}'}</code> placeholder.
              </p>
            )}
            {templateType === 'static_url' && !urlTemplate.trim().endsWith('manifest.json') && (
              <p className="mt-1 text-xs text-amber-400">
                Shared addon URL should end with <code>/manifest.json</code>.
              </p>
            )}
          </div>

          {templateType === 'url_template' ? (
            <div className="rounded-xl border border-zinc-800 bg-zinc-950/70 p-3">
              <span className="text-[11px] font-medium tracking-wide text-zinc-500 uppercase">
                Preview (masked token)
              </span>
              <p className="mt-1 break-all font-mono text-xs text-violet-300">
                {previewUrl || '—'}
              </p>
            </div>
          ) : templateType === 'static_url' ? (
            <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3 text-xs text-emerald-200">
              Installed identically on every customer&rsquo;s Stremio account. Catalog/metadata addons
              like <strong>AIOMetadata</strong> are automatically placed at the top of the addon list.
            </div>
          ) : (
            <div>
              <div className="flex items-center justify-between gap-2">
                <label htmlFor="tpl-json" className="block text-xs font-medium text-zinc-300">
                  Exported AIOStreams Config JSON *
                </label>
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-2.5 py-1 text-xs font-medium text-zinc-200 hover:bg-zinc-800">
                  <Upload className="h-3.5 w-3.5" />
                  <span>Upload .json</span>
                  <input
                    type="file"
                    accept=".json,application/json"
                    onChange={handleFileUpload}
                    className="hidden"
                  />
                </label>
              </div>
              <textarea
                id="tpl-json"
                rows={8}
                required
                value={configText}
                onChange={(e) => {
                  setConfigText(e.target.value);
                  setJsonError(null);
                }}
                placeholder='Paste exported JSON from AIOStreams (e.g. {"addonName": "AIOStreams", "services": [...], "presets": [...]})'
                className="mt-1.5 w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-200 placeholder:text-zinc-600 focus:border-violet-500 focus:outline-none"
              />
              {jsonError && <p className="mt-1 text-xs text-rose-400">{jsonError}</p>}
            </div>
          )}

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
            <span>Use as default template for one-click &ldquo;Addon URL&rdquo;</span>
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
              disabled={
                saveMutation.isPending ||
                (templateType === 'url_template' && !urlTemplate.includes('{api_token}')) ||
                (templateType === 'static_url' && !urlTemplate.trim().endsWith('manifest.json')) ||
                (templateType === 'aiostreams_config' && !configText.trim())
              }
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
