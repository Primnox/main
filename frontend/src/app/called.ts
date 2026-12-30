/* What Primnox calls you: on Home, in Code, and in a chat (backend context/service.py `_called`). Asked for on the first
 * screens (setup/Setup.tsx) and kept in Settings › General. Until somebody says, it is the first name of their account.
 * With the other settings, since the model is told of it, and here, so Home opens with it. */
import { useSyncExternalStore } from 'react';
import { api } from '../lib/crs';

export const NAME_KEY = 'person.name';
export const NAME_MAX = 40;
const HERE = 'primnox.called';
const tidy = (v: unknown) => (typeof v === 'string' ? v.replace(/\s+/g, ' ').trim().slice(0, NAME_MAX) : '');

let now: string | null = null;
let written = 0;
const listeners = new Set<() => void>();

const here = (): string => {
  if (now === null) {
    try { now = tidy(localStorage.getItem(HERE)); } catch { now = ''; }
  }
  return now;
};
/** On the screen, and not kept yet: Home greets by the name while it is typed. */
export function showCalled(name: string) {
  const next = tidy(name);
  if (next === here()) return;
  now = next;
  written++;
  listeners.forEach((f) => f());
}
/** Kept: here, and with the settings. Throws what went wrong, in words. */
export async function keepCalled(name: string): Promise<void> {
  showCalled(name);
  const next = here();
  try {
    if (next) localStorage.setItem(HERE, next);
    else localStorage.removeItem(HERE);
  } catch { /* until the window closes */ }
  const r = await api.writeSettings({ [NAME_KEY]: next });
  if (r.rejected?.[NAME_KEY]) throw new Error(r.rejected[NAME_KEY]);
}
const read = () => {
  const at = written;
  api.settings().then((r) => {
    // Typed over meanwhile: the answer is older than what is on the screen.
    if (at !== written || !(NAME_KEY in (r.stored ?? {}))) return;
    showCalled(tidy(r.stored?.[NAME_KEY]));
    try { localStorage.setItem(HERE, here()); } catch { /* read again next time */ }
  }).catch(() => undefined);
};
const listen = (f: () => void) => {
  listeners.add(f);
  // Each time Home comes up: "call me Alex" in a chat changes it too (backend memory/lasting.py, hear_name).
  if (listeners.size === 1) read();
  return () => void listeners.delete(f);
};
/** '' until they have said. */
export const useCalled = (): string => useSyncExternalStore(listen, here, () => '');

/** The first name of an account, or nothing when it only has an address.
 *  An account with no name gives its email's first part ("ada.l92"), which is an
 *  address, not a name: the word it opens with, capitalised, or nothing at all. */
export function firstName(full?: string): string | null {
  const name = full?.trim().split(/\s+/)[0];
  if (!name) return null;
  if (!/^[a-z0-9._+-]+$/.test(name)) return name;
  const word = /^[a-z]+/.exec(name)?.[0] ?? '';
  return word.length < 3 ? null : word[0].toUpperCase() + word.slice(1);
}
