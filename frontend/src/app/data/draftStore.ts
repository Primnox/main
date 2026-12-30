import { useEffect, useRef } from 'react';
import { API } from '../../lib/crs';

/* Unsent composer text, kept across restarts (backend chat/drafts.py).

   Stored by the backend in the encrypted database, not in localStorage, which
   the webview keeps as plain text on disk. Read once per run; written a
   moment after typing stops, and at once when the window is closing. Never
   for incognito chats. The composer's own text always wins over a stored
   one: a stored draft only fills an empty box. */

const SAVE_MS = 600;
let loaded: Promise<Map<string, string>> | null = null;
const pending = new Map<string, { text: string; timer: number }>();

export function loadDrafts(): Promise<Map<string, string>> {
  loaded ??= fetch(`${API}/drafts`)
    .then((r) => (r.ok ? r.json() : { drafts: {} }))
    .then((j) => new Map(Object.entries((j && j.drafts) || {}) as [string, string][]))
    .catch(() => new Map<string, string>());
  return loaded;
}

function put(id: string, text: string, keepalive = false) {
  void loaded?.then((m) => (text.trim() ? m.set(id, text) : m.delete(id)));
  return fetch(`${API}/drafts/${encodeURIComponent(id)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
    keepalive,
  }).catch(() => undefined);
}

export function keepDraft(id: string, text: string) {
  const was = pending.get(id);
  if (was) window.clearTimeout(was.timer);
  const timer = window.setTimeout(() => {
    pending.delete(id);
    void put(id, text);
  }, SAVE_MS);
  pending.set(id, { text, timer });
}

/** Write whatever is still waiting (the window is closing). */
export function flushDrafts() {
  for (const [id, { text, timer }] of pending) {
    window.clearTimeout(timer);
    void put(id, text, true);
  }
  pending.clear();
}

// 'primnox:closing' is the desktop app's word for it (closing.rs), said while the engine still runs: at 'pagehide' it was
// gone, and with it whatever had been typed in the last moment.
if (typeof window !== 'undefined') for (const last of ['pagehide', 'primnox:closing']) window.addEventListener(last, flushDrafts);

/** For tests: forget what was read this run. */
export function resetDraftStore() {
  loaded = null;
  pending.forEach((p) => window.clearTimeout(p.timer));
  pending.clear();
}

/* Restores a stored draft into an empty composer when a conversation opens,
   and keeps the composer's text as it changes.

   Nothing is saved for a conversation until its stored draft has been read:
   before that, the box may still show the previous conversation's text (on
   the render where the conversation changes) or be empty only because the
   restore hasn't landed, and saving either would put a draft under the wrong
   conversation or wipe the stored one. */
export function usePersistedDraft(id: string | null, incognito: boolean, draft: string, setDraft: (text: string) => void) {
  const draftNow = useRef(draft);
  draftNow.current = draft;
  const ready = useRef<string | null>(null);

  useEffect(() => {
    ready.current = null;
    if (!id || incognito) return undefined;
    let live = true;
    void loadDrafts().then((m) => {
      if (!live) return;
      const stored = m.get(id) ?? '';
      const now = draftNow.current;
      ready.current = id;
      if (now === '' && stored) setDraft(stored);
      else if (now !== stored) keepDraft(id, now); // typed before the read landed
    });
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, incognito]);

  useEffect(() => {
    if (!id || incognito || ready.current !== id) return;
    keepDraft(id, draft);
  }, [id, incognito, draft]);
}
