import { useCallback, useEffect, useState } from 'react';
import { Brain, Check, Pencil, Search, Trash2, X } from 'lucide-react';
import { API } from '../lib/crs';
import { FactList } from './FactList';
import { Chip, Field, ListSkeleton } from '@primnox/ui';

/* ── Permanent memory ───────────────────────────────────────────────────────
   What Primnox knows about you, as opposed to what it knows about your files.
   Separate surface because the two have different lifetimes: the graph is
   rebuilt from source whenever source changes, and this is only ever changed
   by you. */
export function MemoryPanel({ onClose, embedded }: {
  onClose?: () => void;
  /** A section beside the rail, not an overlay over the app. */
  embedded?: boolean;
}) {
  // `null` until the first load resolves — distinct from `[]`, which means
  // "loaded, genuinely nothing here." Collapsing the two showed the "nothing
  // remembered yet" empty state for a beat on every open, before the real
  // list (if any) popped in over it.
  const [rows, setRows] = useState<any[] | null>(null);
  const [stats, setStats] = useState<any>(null);
  const [categories, setCategories] = useState<string[]>([]);
  const [query, setQuery] = useState('');
  const [draft, setDraft] = useState('');
  const [category, setCategory] = useState('personal');
  const [busy, setBusy] = useState(false);
  const [confirmWipe, setConfirmWipe] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [editId, setEditId] = useState<string | null>(null);
  const [editText, setEditText] = useState('');

  const load = useCallback((q = '') => {
    const url = q.trim() ? `${API}/memories?q=${encodeURIComponent(q)}` : `${API}/memories`;
    fetch(url).then(r => r.json()).then(d => {
      setRows(d.memories ?? []);
      setStats(d.stats ?? null);
      setCategories(d.categories ?? []);
    }).catch(() => setRows([]));
  }, []);
  useEffect(() => { load(); }, [load]);

  const add = useCallback(async () => {
    if (!draft.trim()) return;
    setBusy(true); setNote(null);
    try {
      const r = await fetch(`${API}/memories`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: draft.trim(), category }),
      });
      const d = await r.json();
      // Saying so matters: a silent no-op on a near-duplicate looks like the
      // save failed, and the user writes it again.
      setNote(d.stored ? 'Saved.' : 'Already known — nothing added.');
      setDraft('');
      load(query);
    } finally { setBusy(false); }
  }, [draft, category, load, query]);

  const forget = useCallback(async (id: string) => {
    await fetch(`${API}/memories/${id}`, { method: 'DELETE' });
    load(query);
  }, [load, query]);

  const saveEdit = useCallback(async (id: string) => {
    const text = editText.trim();
    if (!text) return;
    await fetch(`${API}/memories/${id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
    setEditId(null); setEditText('');
    load(query);
  }, [editText, load, query]);

  const wipe = useCallback(async () => {
    // A wipe issued from a filtered list forgets what the list shows, not the
    // whole store. DELETE /memories takes no filter, so when a search is
    // active this forgets the shown rows one by one instead — hitting "yes"
    // under a search for "pistachio" must not clear everything else.
    if (query.trim() && rows && rows.length) {
      await Promise.all(rows.map(m =>
        fetch(`${API}/memories/${m.id}`, { method: 'DELETE' })));
      setConfirmWipe(false); setNote(`Forgot ${rows.length} matching.`);
    } else {
      await fetch(`${API}/memories`, { method: 'DELETE' });
      setConfirmWipe(false); setNote('Everything forgotten.');
    }
    load(query);
  }, [load, query, rows]);

  return (
    <div className={embedded
      ? 'h-full w-full min-w-0 bg-surface flex flex-col'
      : 'fixed inset-0 z-50 bg-surface flex flex-col'}>
      <header className="h-14 shrink-0 flex items-center gap-3 px-6 border-b border-on-surface/[0.07]">
        <Brain size={15} className="text-on-surface/60" />
        <span className="font-display font-bold text-[13px] uppercase tracking-[0.18em]">
          Memory
        </span>
        {stats && (
          <span className="px-label ml-1">
            {stats.total} kept{stats.forgotten ? ` · ${stats.forgotten} forgotten` : ''}
          </span>
        )}
        <div className="ml-auto flex items-center gap-2">
          <div className="flex items-center gap-2 border border-on-surface/[0.12] rounded-lg px-2.5 py-1.5 w-56">
            <Search size={12} className="text-on-surface/50 shrink-0" aria-hidden="true" />
            {/* Named, not just hinted. The magnifier says "search" to someone
                who can see it; the label says it to everyone else, and it
                survives the placeholder disappearing on the first keystroke. */}
            <label htmlFor="memory-search" className="sr-only">Search memories</label>
            <input id="memory-search" type="search" value={query}
              onChange={e => { setQuery(e.target.value); load(e.target.value); }}
              placeholder="Search memories…"
              className="flex-1 bg-transparent text-[12px] outline-none placeholder:text-on-surface/50" />
          </div>
          {onClose && (
            <button onClick={onClose} aria-label="Close memory"
              className="p-1.5 rounded-lg text-on-surface/50 hover:text-on-surface hover:bg-on-surface/[0.05] transition duration-150">
              <X size={16} />
            </button>
          )}
        </div>
      </header>

      <div className="flex-1 overflow-y-auto custom-scrollbar">
        <div className="max-w-2xl mx-auto px-8 py-8 space-y-8">

          <section className="space-y-3">
            <p className="px-eyebrow">Add one by hand</p>
            <p className="text-[12px] text-on-surface/50 -mt-1">
              Usually you will not need this. Say “remember that…” in any chat
              and it is saved from there, with the conversation it came from
              attached. This screen is for reviewing and forgetting.
            </p>
            <Field as="textarea" label="What to remember" hideLabel
              value={draft} onChange={(e: any) => setDraft(e.target.value)}
              onKeyDown={(e: any) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) add(); }}
              rows={2} placeholder="I prefer concise answers and dark themes."
              className="resize-none" />
            <div className="flex items-center gap-2">
              <select value={category} onChange={e => setCategory(e.target.value)}
                aria-label="Category"
                className="bg-transparent border border-on-surface/[0.12] rounded-lg px-2.5 py-1.5 text-[12px] outline-none focus-visible:border-on-surface/40">
                {categories.map(c => (
                  <option key={c} value={c} className="bg-surface">{c}</option>
                ))}
              </select>
              <button onClick={add} disabled={busy || !draft.trim()}
                className="px-3.5 py-1.5 rounded-lg border border-on-surface/[0.12] hover:border-on-surface/25 text-[11px] uppercase tracking-[0.1em] disabled:opacity-40 transition duration-150">
                Remember
              </button>
              {note && <span className="text-[12px] text-on-surface/55">{note}</span>}
            </div>
          </section>

          {/* Below the hand-added memories and above nothing else: this is the
              larger half of "what does it know", and it is the half the user
              never wrote. Hidden while searching, because the search box above
              queries /memories and showing an unfiltered list underneath a
              filtered one reads as the filter having failed. */}
          {!query && (
            <section className="space-y-2">
              <p className="px-eyebrow">What it has observed</p>
              <p className="-mt-1 text-[12px] text-on-surface/50">
                Recorded from files, tools and repositories rather than from
                you — each one carrying where it came from, so a guess is not
                mistaken for something seen.
              </p>
              <FactList />
            </section>
          )}

          <section className="space-y-2">
            <p className="px-eyebrow">
              {query ? `Matching “${query}”` : 'Everything it knows'}
            </p>
            {rows === null && <ListSkeleton count={3} />}
            {rows !== null && rows.length === 0 && (
              <p className="text-sm text-on-surface/50 py-6">
                {query
                  ? 'Nothing matches.'
                  : 'Nothing remembered yet. Tell Primnox something worth keeping in a chat — “remember that I prefer short answers” — and it appears here.'}
              </p>
            )}
            {rows?.map(m => {
              // A memory this similar to a later one is treated as an update,
              // not a second fact (cognition/conflict.py) — the old row stays
              // in the store (findable, forgettable) but is no longer what
              // Primnox believes. Shown here, not just excluded from prompts:
              // a list that silently drops it looks like the memory vanished,
              // and a list that shows it identically to a live fact looks like
              // Primnox believes two contradictory things at once. Measured
              // live — "I use Postgres" and "I use MySQL" rendered with
              // identical styling, no way to tell which one was current.
              const supersededByText = m.superseded_by
                ? rows.find(r => r.id === m.superseded_by)?.text
                : null;
              return (
              <div key={m.id}
                className={`group flex items-start gap-3 px-4 py-3 rounded-xl border border-on-surface/[0.07] hover:border-on-surface/[0.16] transition duration-150 ${m.superseded_by ? 'opacity-55' : ''}`}>
                <div className="min-w-0 flex-1">
                  {editId === m.id ? (
                    <textarea
                      value={editText}
                      onChange={e => setEditText(e.target.value)}
                      onKeyDown={e => {
                        if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); saveEdit(m.id); }
                        if (e.key === 'Escape') { setEditId(null); setEditText(''); }
                      }}
                      rows={2}
                      autoFocus
                      className="w-full resize-none bg-transparent text-sm leading-relaxed border border-on-surface/25 rounded-lg px-2 py-1.5 outline-none focus-visible:border-on-surface/50"
                    />
                  ) : (
                    <p className={`text-sm leading-relaxed ${m.superseded_by ? 'line-through decoration-on-surface/40' : ''}`}>{m.text}</p>
                  )}
                  {/* Where a fact came from is the difference between a fact, a
                      guess, and someone else's data. Three values, not a
                      boolean: an `imported` memory falling through to "you said"
                      tells the user they stated something they never did, which
                      is the one mistake a memory list must not make.

                      As Chips rather than <span title=…>: the explanation used
                      to live in a tooltip, which is unreachable by keyboard,
                      unreachable on touch, and unreliably announced. Chip turns
                      it into a real disclosure anyone can open. */}
                  <div className="mt-2 flex flex-wrap items-start gap-2">
                    <Chip>{m.category ?? 'personal'}</Chip>
                    {m.provenance === 'inferred_chat'
                      ? <Chip tone="primary" detail="Primnox decided this was worth keeping while you were talking — you did not ask for it.">inferred</Chip>
                      : m.provenance === 'imported'
                        ? <Chip tone="warn" detail="Loaded from an imported dataset. You never said it in a chat.">imported</Chip>
                        : <Chip tone="success" detail="You asked for this to be kept.">you said</Chip>}
                    {m.superseded_by && (
                      <Chip tone="neutral" detail={supersededByText
                        ? `Replaced by a more recent, similar memory: "${supersededByText}". Kept here, not shown to Primnox.`
                        : 'Replaced by a more recent, similar memory. Kept here, not shown to Primnox.'}>
                        superseded
                      </Chip>
                    )}
                    {/* When it was kept, and — if the model changed it since —
                        when that happened. A list with no dates cannot answer
                        "is this still current". */}
                    {m.created_at && (
                      <span className="text-[11px] text-on-surface/40 self-center">
                        {new Date(m.created_at).toLocaleDateString(undefined,
                          { year: 'numeric', month: 'short', day: 'numeric' })}
                        {m.updated_at && m.updated_at !== m.created_at
                          ? ` · edited ${new Date(m.updated_at).toLocaleDateString(undefined,
                              { month: 'short', day: 'numeric' })}`
                          : ''}
                      </span>
                    )}
                  </div>
                </div>
                {editId === m.id ? (
                  <div className="flex items-start gap-1">
                    <button onClick={() => saveEdit(m.id)} aria-label="Save edit"
                      className="p-1.5 rounded-lg text-on-surface/60 hover:text-on-surface hover:bg-on-surface/[0.06] transition duration-150">
                      <Check size={13} />
                    </button>
                    <button onClick={() => { setEditId(null); setEditText(''); }} aria-label="Cancel edit"
                      className="p-1.5 rounded-lg text-on-surface/50 hover:text-on-surface hover:bg-on-surface/[0.05] transition duration-150">
                      <X size={13} />
                    </button>
                  </div>
                ) : (
                  <div className="flex items-start gap-1 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition duration-150">
                    <button onClick={() => { setEditId(m.id); setEditText(m.text); }}
                      aria-label={`Edit: ${m.text.slice(0, 40)}`}
                      className="p-1.5 rounded-lg text-on-surface/50 hover:text-on-surface hover:bg-on-surface/[0.06] transition duration-150">
                      <Pencil size={13} />
                    </button>
                    <button onClick={() => forget(m.id)} aria-label={`Forget: ${m.text.slice(0, 40)}`}
                      className="p-1.5 rounded-lg text-on-surface/50 hover:text-warn hover:bg-warn/10 transition duration-150">
                      <Trash2 size={13} />
                    </button>
                  </div>
                )}
              </div>
              );
            })}
          </section>

          {!!rows?.length && (
            <section className="pt-4 border-t border-on-surface/[0.07]">
              {confirmWipe ? (
                <div className="flex items-center gap-2">
                  <span className="text-[13px] text-on-surface/70">
                    {query.trim()
                      ? `Forget the ${rows?.length ?? 0} shown, keep the rest?`
                      : 'Forget everything?'}
                  </span>
                  <button onClick={wipe}
                    className="px-3 py-1.5 rounded-lg border border-warn/40 text-warn text-[11px] uppercase tracking-[0.1em] hover:bg-warn/10 transition duration-150">
                    {query.trim() ? 'Yes, forget these' : 'Yes, forget all'}
                  </button>
                  <button onClick={() => setConfirmWipe(false)}
                    className="px-3 py-1.5 rounded-lg border border-on-surface/[0.12] text-[11px] uppercase tracking-[0.1em] hover:border-on-surface/25 transition duration-150">
                    Cancel
                  </button>
                </div>
              ) : (
                <button onClick={() => setConfirmWipe(true)}
                  className="text-[12px] text-on-surface/50 hover:text-warn transition-colors duration-200">
                  {query.trim() ? `Forget the ${rows?.length ?? 0} shown` : 'Forget everything'}
                </button>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}

