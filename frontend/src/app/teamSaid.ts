import { useEffect, useSyncExternalStore } from 'react';
import { API } from '../lib/crs';

/* What the people who run Primnox say to every copy of it (web/server/src/controls.ts, backend account/controls.py): a sentence to show, and
 * which parts rest. Asked now and then, and never waited for: no answer is no message. */
export type Said = { notice: { id: string; text: string; kind: 'info' | 'warning'; until: string } | null; off: string[] };
const NOTHING: Said = { notice: null, off: [] };
const ASK_MS = 5 * 60_000;

let said = NOTHING;
let ask: () => Promise<unknown> = () => fetch(`${API}/web/controls`).then((r) => (r.ok ? r.json() : null));
const seers = new Set<() => void>();

/** Primnox Web asks the server itself: before somebody is signed in there is no backend in the page (web/start.ts). */
export const askWith = (fn: () => Promise<unknown>): void => {
  ask = fn;
};

const clean = (v: unknown): Said => {
  const o = (v ?? {}) as { notice?: Said['notice']; off?: unknown };
  const n = o.notice;
  return {
    notice: n && typeof n.id === 'string' && typeof n.text === 'string' && Date.parse(n.until) > Date.now() ? { id: n.id, text: n.text.slice(0, 300), kind: n.kind === 'warning' ? 'warning' : 'info', until: n.until } : null,
    off: Array.isArray(o.off) ? o.off.filter((x): x is string => typeof x === 'string') : [],
  };
};

export async function hear(): Promise<void> {
  const got = await ask().catch(() => null);
  if (got === null || got === undefined) return; // away: what was said last stands
  const next = clean(got);
  if (JSON.stringify(next) === JSON.stringify(said)) return;
  said = next;
  for (const f of seers) f();
}
export const rests = (part: 'sync' | 'credits'): boolean => said.off.includes(part);

export function useSaid(): Said {
  const now = useSyncExternalStore((f) => (seers.add(f), () => void seers.delete(f)), () => said, () => said);
  useEffect(() => {
    void hear();
    const timer = setInterval(() => void hear(), ASK_MS);
    const back = () => document.visibilityState === 'visible' && void hear();
    document.addEventListener('visibilitychange', back);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', back);
    };
  }, []);
  return now;
}

/** For tests. */
export const forgetSaid = (): void => {
  said = NOTHING;
};
