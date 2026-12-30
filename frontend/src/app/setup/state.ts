/* Whether the first screens are up. They come once, by themselves, for somebody with nothing in Primnox yet
 * (account/AccountGate.tsx), and again whenever they are asked for in Settings › General. */
import { useSyncExternalStore } from 'react';
import { api } from '../../lib/crs';

export const DONE_KEY = 'setup.done';
const HERE = 'primnox.setupDone';
/** Where somebody was who closed the app half way, to get Ollama for one. */
const AT = 'primnox.setupAt';

const get = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };
const put = (k: string, v: string | null) => {
  try {
    if (v === null) localStorage.removeItem(k);
    else localStorage.setItem(k, v);
  } catch { /* asked again next time */ }
};

export const doneHere = () => get(HERE) === '1';
export const readAt = () => get(AT);
export const keepAt = (step: string | null) => put(AT, step);

/** Gone through or skipped. Kept with the settings too: this browser's own store may be cleared. */
export function setupDone() {
  put(HERE, '1');
  keepAt(null);
  void api.writeSettings({ [DONE_KEY]: 'yes' }).catch(() => undefined);
}

/** Somebody with a chat already knows their way, whatever this version adds. */
export async function isNewHere(): Promise<boolean> {
  if (doneHere()) return false;
  const [s, c] = await Promise.all([api.settings(), api.listConversations()]);
  const fresh = s.stored?.[DONE_KEY] !== 'yes' && !(c.conversations ?? []).some((x: { turn_count?: number }) => (x.turn_count ?? 0) > 0);
  if (!fresh) put(HERE, '1');
  return fresh;
}

const listeners = new Set<() => void>();
/* On the screen now, however it came there: what has to be told first (web/BetaNotice.tsx) is told after. */
let up = 0;
export function setupIsUp() {
  up++;
  listeners.forEach((f) => f());
  return () => {
    up--;
    listeners.forEach((f) => f());
  };
}
export const useSetupUp = () =>
  useSyncExternalStore((f) => {
    listeners.add(f);
    return () => void listeners.delete(f);
  }, () => up > 0);

let open = false;
export function showSetup(yes: boolean) {
  open = yes;
  listeners.forEach((f) => f());
}
export const useSetupAsked = () =>
  useSyncExternalStore((f) => {
    listeners.add(f);
    return () => void listeners.delete(f);
  }, () => open);
