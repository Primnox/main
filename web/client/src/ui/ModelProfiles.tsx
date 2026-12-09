/* Your providers — the web port of the desktop's ModelProfiles.

   A profile is provider + base URL + model + key, named and saved (vault/keys).
   One is active. Each row answers "what have I got, and does it work": Test
   probes the endpoint with the stored key and reports in the provider's own
   terms; Discover asks it what models it offers. Keys are never read back to
   this screen — only the last four characters. */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Check, Download, Loader2, Pin, Plus, RefreshCw, StickyNote, Trash2, Upload, Zap,
} from 'lucide-react';
import type { PrimnoxClient } from '../client';
import type { ProviderId } from '../model';
import { KNOWN_MODELS, listModels, listModelsDetailed, probeProvider, type Probe } from '../model/catalog';
import { labelFor, type Profile } from '../vault/keys';
import { hasTesterProfile, type TesterStatus } from '../model/testerCredit';

const PROVIDERS: ProviderId[] = ['openrouter', 'anthropic', 'gemini', 'groq'];

const field =
  'w-full border border-dr-rule-firm bg-[var(--bg)] px-2.5 py-2 font-mono text-[13px] text-on-surface outline-none focus-visible:border-primary';
const iconBtn =
  'shrink-0 rounded p-1.5 text-on-surface-variant transition hover:bg-on-surface/[0.06] hover:text-on-surface disabled:opacity-40';

function toneFor(probe: Probe | undefined, hasKey: boolean, needsKey: boolean): { tone: string; label: string } {
  if (probe) {
    if (probe.ok) return { tone: 'bg-success', label: `reachable · ${probe.latencyMs}ms` };
    return { tone: 'bg-error', label: probe.reason.replace(/_/g, ' ') };
  }
  if (needsKey && !hasKey) return { tone: 'bg-warn', label: 'no key' };
  return { tone: 'bg-on-surface/25', label: 'not tested' };
}

export function ModelProfiles({ client }: { client: PrimnoxClient }) {
  const [profiles, setProfiles] = useState<Profile[]>(() => client.listProfiles());
  const [activeId, setActiveId] = useState<string | null>(() => client.activeProfileId());
  const [busy, setBusy] = useState<string | null>(null);
  const [probes, setProbes] = useState<Record<string, Probe>>({});
  const [noting, setNoting] = useState<string | null>(null);
  const [noteDraft, setNoteDraft] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [discovering, setDiscovering] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const [beta, setBeta] = useState<TesterStatus | null>(null);
  const [betaMsg, setBetaMsg] = useState<string | null>(null);

  // add form
  const [name, setName] = useState('');
  const [provider, setProvider] = useState<ProviderId>('openrouter');
  const [baseUrl, setBaseUrl] = useState('');
  const [model, setModel] = useState('');
  const [apiKey, setApiKey] = useState('');
  const [formModels, setFormModels] = useState<string[]>(KNOWN_MODELS.openrouter);
  const [formMsg, setFormMsg] = useState<string | null>(null);
  const [customModel, setCustomModel] = useState(false);
  const [freeOnly, setFreeOnly] = useState(false);
  // ids the provider lists at zero cost — accumulated across every discovery
  const [freeIds, setFreeIds] = useState<Set<string>>(new Set());
  const labelOf = useCallback(
    (id: string) => (freeIds.has(id) ? `${id}  ·  free` : id),
    [freeIds],
  );

  const refresh = useCallback(() => {
    setProfiles(client.listProfiles());
    setActiveId(client.activeProfileId());
  }, [client]);

  useEffect(() => {
    let live = true;
    void client.testerCreditStatus().then((s) => {
      if (live) setBeta(s);
    });
    return () => {
      live = false;
    };
  }, [client]);

  const claimBeta = async (replace: boolean) => {
    setBusy('beta');
    setBetaMsg(null);
    try {
      await client.claimTesterCredit(replace);
      refresh();
      setBeta((b) => (b ? { ...b, issued: true } : b));
    } catch (e) {
      setBetaMsg(e instanceof Error ? e.message : 'Could not get a beta key.');
    } finally {
      setBusy(null);
    }
  };

  const absorbFree = useCallback((infos: { id: string; free: boolean }[]) => {
    const add = infos.filter((i) => i.free).map((i) => i.id);
    if (add.length) setFreeIds((s) => new Set([...s, ...add]));
  }, []);

  useEffect(() => {
    setFormModels(KNOWN_MODELS[provider]);
    setModel((m) => (m && !KNOWN_MODELS[provider].includes(m) ? '' : m));
  }, [provider]);

  // Discover every saved profile's model list on open — no "Discover" click.
  // Best-effort per profile; a failure just leaves that row's picker as-is.
  useEffect(() => {
    let cancelled = false;
    const run = async () => {
      const list = client.listProfiles();
      if (list.length === 0) return;
      setDiscovering(true);
      for (const p of list) {
        const infos = await listModelsDetailed(p.provider, p.apiKey, p.baseUrl).catch(() => []);
        if (cancelled) return;
        absorbFree(infos);
        const models = infos.map((i) => i.id);
        if (models.length && models.join(' ') !== (p.models ?? []).join(' ')) {
          await client.patchProfile(p.id, { models });
        }
      }
      if (!cancelled) {
        refresh();
        setDiscovering(false);
      }
    };
    void run();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [client, profiles.length]);

  // Discover models for the add form. OpenRouter needs no key, so it loads the
  // moment the provider is picked; the others load once a key is pasted.
  useEffect(() => {
    const key = apiKey.trim();
    if (provider !== 'openrouter' && key.length < 20) {
      setFormMsg(needsKey ? 'paste a key to load models' : null);
      return;
    }
    const ac = new AbortController();
    setFormMsg('loading models…');
    const t = setTimeout(() => {
      listModelsDetailed(provider, key, baseUrl || undefined, ac.signal).then((infos) => {
        if (ac.signal.aborted) return;
        if (infos.length) {
          absorbFree(infos);
          const ids = infos.map((i) => i.id);
          setFormModels(ids);
          setFormMsg(`${infos.length} models`);
          setModel((m) => m || ids[0]);
        } else {
          setFormMsg('no list returned — enter a model id below');
        }
      });
    }, 500);
    return () => {
      clearTimeout(t);
      ac.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [provider, apiKey, baseUrl]);

  const act = useCallback(async (id: string, fn: () => Promise<unknown>) => {
    setBusy(id);
    setMsg(null);
    try {
      await fn();
      refresh();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }, [refresh]);

  const add = () =>
    act('__add__', async () => {
      await client.saveProfile({
        name: name.trim() || labelFor(provider),
        provider,
        model: model.trim(),
        apiKey: apiKey.trim(),
        ...(baseUrl.trim() ? { baseUrl: baseUrl.trim() } : {}),
        ...(formModels.length ? { models: formModels } : {}),
      });
      setName('');
      setBaseUrl('');
      setModel('');
      setApiKey('');
    });

  const test = (p: Profile) =>
    act(p.id, async () => {
      const probe = await probeProvider(p.provider, p.apiKey, p.baseUrl);
      setProbes((x) => ({ ...x, [p.id]: probe }));
      if (probe.ok && probe.models.length) await client.patchProfile(p.id, { models: probe.models });
    });

  const testAll = () =>
    act('__all__', async () => {
      const out: Record<string, Probe> = {};
      for (const p of profiles) out[p.id] = await probeProvider(p.provider, p.apiKey, p.baseUrl);
      setProbes(out);
    });

  const discover = (p: Profile) =>
    act(p.id, async () => {
      const list = await listModels(p.provider, p.apiKey, p.baseUrl);
      if (list.length) await client.patchProfile(p.id, { models: list });
      else setMsg(`${p.name}: no model list returned`);
    });

  const saveNote = (p: Profile) =>
    act(p.id, async () => {
      await client.patchProfile(p.id, { note: noteDraft });
      setNoting(null);
    });

  const exportProfiles = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(client.exportProfiles(), null, 2));
      setMsg('Copied to clipboard — without any keys.');
    } catch {
      setMsg('Clipboard unavailable in this browser.');
    }
  };

  const importProfiles = (file: File) =>
    act('__import__', async () => {
      const parsed = JSON.parse(await file.text());
      const rows = Array.isArray(parsed) ? parsed : parsed?.profiles;
      if (!Array.isArray(rows)) throw new Error('not a profile export');
      const n = await client.importProfiles(rows);
      setMsg(`Imported ${n} profile${n === 1 ? '' : 's'} — set their keys.`);
    });

  const sorted = useMemo(
    () =>
      [...profiles].sort(
        (a, b) =>
          Number(!!b.favourite) - Number(!!a.favourite) ||
          Number(b.id === activeId) - Number(a.id === activeId) ||
          a.name.localeCompare(b.name),
      ),
    [profiles, activeId],
  );

  const needsKey = provider !== 'openrouter';

  return (
    <section className="px-panel mt-4 p-4">
      <div className="flex items-center justify-between">
        <h3 className="px-label mb-1 flex items-center gap-2">
          Your providers
          {discovering && <Loader2 size={11} className="animate-spin text-on-surface-variant" />}
        </h3>
        <span className="flex items-center gap-1">
          <button className="px-btn-ghost !px-2 !py-0.5 text-[10px]" disabled={busy !== null || profiles.length === 0} onClick={testAll}>
            {busy === '__all__' ? <Loader2 size={11} className="animate-spin" /> : 'Test all'}
          </button>
          <button className={iconBtn} disabled={profiles.length === 0} aria-label="Copy an export" onClick={exportProfiles}>
            <Download size={12} />
          </button>
          <button className={iconBtn} aria-label="Import profiles" onClick={() => fileInput.current?.click()}>
            <Upload size={12} />
          </button>
        </span>
      </div>
      <p className="mb-3 font-mono text-[11.5px] text-on-surface-variant">
        Provider + base URL + model + key, saved and named. Sealed in your vault; sent straight to
        the provider, never to Primnox. Keys are never shown back.
      </p>
      <input
        ref={fileInput}
        type="file"
        accept="application/json"
        className="sr-only"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) importProfiles(f);
          e.target.value = '';
        }}
      />
      {msg && <p className="mb-2 font-mono text-[11px] text-primary">{msg}</p>}

      {/* rows */}
      <ul>
        {sorted.map((p) => {
          const probe = probes[p.id];
          const { tone, label } = toneFor(probe, !!p.apiKey, p.provider !== 'openrouter');
          const options = p.models?.length ? p.models : [p.model].filter(Boolean);
          return (
            <li key={p.id} className="border-t border-dr-rule py-2.5">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${tone}`} aria-hidden />
                <button
                  className="min-w-0 flex-1 basis-[11rem] text-left disabled:cursor-default"
                  disabled={busy !== null || p.id === activeId}
                  onClick={() => act(p.id, () => client.activateProfile(p.id))}
                >
                  <span className="block truncate font-mono text-[12px] text-on-surface">
                    {p.name}
                    {p.id === activeId && (
                      <span className="ml-2 text-[9px] uppercase tracking-[0.14em] text-success">active</span>
                    )}
                  </span>
                  <span className="mt-0.5 block truncate font-mono text-[10px] text-on-surface-variant">
                    {label} · {p.provider} · ••••{p.apiKey.slice(-4)}
                  </span>
                </button>
                <span className="ml-auto flex flex-wrap items-center justify-end gap-1">
                  <select
                    className="mr-1 max-w-[150px] shrink rounded border border-dr-rule-firm bg-transparent px-1.5 py-1 font-mono text-[10px] text-on-surface outline-none"
                    value={p.model}
                    aria-label={`Model for ${p.name}`}
                    disabled={busy !== null}
                    onChange={(e) => act(p.id, () => client.patchProfile(p.id, { model: e.target.value }))}
                  >
                    {options.map((m) => (
                      <option key={m} value={m} className="bg-surface">
                        {labelOf(m)}
                      </option>
                    ))}
                  </select>
                  <button className={iconBtn} disabled={busy !== null} aria-label={`Test ${p.name}`} title="Probe the endpoint with its key" onClick={() => test(p)}>
                    {busy === p.id ? <Loader2 size={12} className="animate-spin" /> : <Zap size={12} />}
                  </button>
                  <button className={iconBtn} disabled={busy !== null} aria-label={`Discover models for ${p.name}`} title="Ask the provider what models it offers" onClick={() => discover(p)}>
                    <RefreshCw size={12} />
                  </button>
                  <button
                    className={`${iconBtn} ${p.favourite ? '!text-primary' : ''}`}
                    disabled={busy !== null}
                    aria-pressed={!!p.favourite}
                    aria-label={`${p.favourite ? 'Unpin' : 'Pin'} ${p.name}`}
                    onClick={() => act(p.id, () => client.patchProfile(p.id, { favourite: !p.favourite }))}
                  >
                    <Pin size={12} />
                  </button>
                  <button
                    className={`${iconBtn} ${p.note ? '!text-on-surface' : ''}`}
                    aria-label={`Note for ${p.name}`}
                    onClick={() => {
                      setNoting(noting === p.id ? null : p.id);
                      setNoteDraft(p.note ?? '');
                    }}
                  >
                    <StickyNote size={12} />
                  </button>
                  <button className={`${iconBtn} hover:!text-error`} disabled={busy !== null} aria-label={`Delete ${p.name}`} onClick={() => act(p.id, () => client.deleteProfile(p.id))}>
                    <Trash2 size={13} />
                  </button>
                </span>
              </div>

              {probe && !probe.ok && (
                <p className="mt-1.5 font-mono text-[11px] leading-relaxed text-error">{probe.detail}</p>
              )}
              {probe?.ok && probe.models.length > 0 && (
                <p className="mt-1.5 font-mono text-[11px] text-on-surface-variant">
                  {probe.models.length} models offered — completions not tested.
                </p>
              )}
              {p.note && noting !== p.id && (
                <p className="mt-1.5 font-mono text-[11px] text-on-surface-variant">{p.note}</p>
              )}
              {noting === p.id && (
                <div className="mt-1.5 flex items-center gap-2">
                  <input
                    className="min-w-0 flex-1 bg-transparent font-mono text-[12px] text-on-surface outline-none placeholder:text-on-surface-variant"
                    value={noteDraft}
                    onChange={(e) => setNoteDraft(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && saveNote(p)}
                    placeholder="Which account does this bill to?"
                  />
                  <button className={iconBtn} onClick={() => saveNote(p)} aria-label="Save note">
                    <Check size={12} />
                  </button>
                </div>
              )}
            </li>
          );
        })}
      </ul>

      {beta?.eligible && !hasTesterProfile(profiles) && (
        <div className="mt-4 rounded-lg border border-dr-rule p-3">
          <h4 className="px-label mb-1">Primnox beta credit</h4>
          <p className="text-xs text-on-surface-variant">
            {beta.issued
              ? 'Your beta key is not on this device. Getting a new one switches the old one off.'
              : `Up to $${beta.limitUsd} a month of AI use, paid by Primnox, through your own key.`}
          </p>
          {betaMsg && (
            <p role="alert" className="mt-1 text-xs text-error">
              {betaMsg}
            </p>
          )}
          <button className="px-btn mt-2" disabled={busy !== null} onClick={() => claimBeta(beta.issued)}>
            {busy === 'beta' ? 'Getting your key…' : beta.issued ? 'Get a new beta key' : 'Use beta credit'}
          </button>
        </div>
      )}

      {/* add form */}
      <div className="mt-4 border-t border-dr-rule pt-4">
        <h4 className="px-label mb-2 flex items-center gap-1.5">
          <Plus size={11} /> Add a provider
        </h4>
        <div className="grid gap-2 sm:grid-cols-2">
          <input className={field} placeholder="Name (e.g. OpenRouter — work)" value={name} onChange={(e) => setName(e.target.value)} />
          <select className={field} aria-label="Provider" value={provider} onChange={(e) => setProvider(e.target.value as ProviderId)}>
            {PROVIDERS.map((id) => (
              <option key={id} value={id}>
                {labelFor(id)}
              </option>
            ))}
          </select>
          <input className={field} placeholder="Base URL (optional override)" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} />
          <input className={field} type="password" autoComplete="off" placeholder={needsKey ? 'API key' : 'API key (not needed for OpenRouter)'} value={apiKey} onChange={(e) => setApiKey(e.target.value)} />
          <div className="sm:col-span-2">
            {(() => {
              const freeList = formModels.filter((m) => freeIds.has(m));
              const shown = freeOnly ? freeList : formModels;
              return (
                <>
                  <div className="flex items-center justify-between">
                    <label className="px-label" htmlFor="add-model">Model</label>
                    <span className="flex items-center gap-2 font-mono text-[10px] text-on-surface-variant">
                      {formMsg}
                      {freeList.length > 0 && (
                        <button
                          className={`underline hover:text-on-surface ${freeOnly ? 'text-primary' : ''}`}
                          onClick={() => {
                            const next = !freeOnly;
                            setFreeOnly(next);
                            if (next && !freeIds.has(model)) setModel(freeList[0] ?? '');
                          }}
                        >
                          {freeList.length} free{freeOnly ? ' ✓' : ''}
                        </button>
                      )}
                      {formModels.length > 0 && (
                        <button className="underline hover:text-on-surface" onClick={() => setCustomModel((v) => !v)}>
                          {customModel ? 'pick from list' : 'custom id'}
                        </button>
                      )}
                    </span>
                  </div>
                  {!customModel && shown.length > 0 ? (
                    <select id="add-model" className={`${field} mt-1`} value={model} onChange={(e) => setModel(e.target.value)}>
                      {!model && <option value="">Select a model…</option>}
                      {(model && !shown.includes(model) ? [model, ...shown] : shown).map((m) => (
                        <option key={m} value={m} className="bg-surface">
                          {labelOf(m)}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <input id="add-model" className={`${field} mt-1`} placeholder="Model id" value={model} onChange={(e) => setModel(e.target.value)} />
                  )}
                </>
              );
            })()}
          </div>
        </div>
        <button className="px-btn mt-3" disabled={busy !== null || !model.trim() || (needsKey && !apiKey.trim())} onClick={add}>
          {busy === '__add__' ? 'Saving…' : 'Save provider'}
        </button>
      </div>
    </section>
  );
}
