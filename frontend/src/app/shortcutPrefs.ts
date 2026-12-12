import { useEffect, useState } from 'react';
import { pressed } from './shortcuts';

/* The app-wide shortcuts the person can change or turn off (Claude's desktop
 * "Keyboard shortcuts" page). Keys inside the message box (Enter, Shift+Enter)
 * and inside panels stay fixed: they are how typing works, not commands.
 *
 * Kept on this computer only. "Ctrl" means Ctrl or Cmd, as everywhere else. */
export type ShortcutAction = 'search' | 'newChat' | 'sidebar' | 'settings' | 'copyLast';

export const ACTIONS: Record<ShortcutAction, { what: string; keys: string[] }> = {
  search: { what: 'Search everything', keys: ['Ctrl', 'K'] },
  newChat: { what: 'New chat', keys: ['Ctrl', 'Shift', 'O'] },
  sidebar: { what: 'Show or hide the sidebar', keys: ['Ctrl', 'B'] },
  settings: { what: 'Open Settings', keys: ['Ctrl', ','] },
  copyLast: { what: 'Copy the last reply', keys: ['Ctrl', 'Shift', 'C'] },
};

const STORE = 'primnox.shortcuts';
const EVENT = 'primnox:shortcuts';
type Stored = Partial<Record<ShortcutAction, string[] | null>>;

function read(): Stored {
  try {
    const v = JSON.parse(localStorage.getItem(STORE) ?? '{}');
    return v && typeof v === 'object' ? v : {};
  } catch {
    return {};
  }
}

/** The keys for an action now: the person's own, the default, or null if off. */
export function bindingFor(id: ShortcutAction, stored: Stored = read()): string[] | null {
  return id in stored ? stored[id] ?? null : ACTIONS[id].keys;
}

function write(next: Stored) {
  try {
    localStorage.setItem(STORE, JSON.stringify(next));
  } catch {
    /* no storage: the change lasts until the app closes */
  }
  window.dispatchEvent(new Event(EVENT));
}

export const setBinding = (id: ShortcutAction, keys: string[] | null) => write({ ...read(), [id]: keys });
export function resetBinding(id: ShortcutAction) {
  const next = read();
  delete next[id];
  write(next);
}
export const isDefault = (id: ShortcutAction) => !(id in read());

/** Whether this key press is the action's shortcut. Modifiers must match
 *  exactly, so Ctrl+Shift+K never fires Ctrl+K's action. */
export function matches(e: KeyboardEvent, id: ShortcutAction): boolean {
  const keys = bindingFor(id);
  if (!keys?.length) return false;
  const want = new Set(keys.slice(0, -1));
  if (want.has('Ctrl') !== (e.ctrlKey || e.metaKey)) return false;
  if (want.has('Shift') !== e.shiftKey) return false;
  if (want.has('Alt') !== e.altKey) return false;
  return pressed(e, keys[keys.length - 1]);
}

/** A key press as a shortcut to save, or null for a bare modifier or a key
 *  without Ctrl or Alt (a plain letter would fire while typing). */
export function comboFrom(e: KeyboardEvent): string[] | null {
  if (['Control', 'Shift', 'Alt', 'Meta'].includes(e.key)) return null;
  if (!(e.ctrlKey || e.metaKey || e.altKey)) return null;
  const key = /^Key[A-Z]$/.test(e.code) ? e.code.slice(3) : e.key.length === 1 ? e.key.toUpperCase() : e.key;
  return [...(e.ctrlKey || e.metaKey ? ['Ctrl'] : []), ...(e.altKey ? ['Alt'] : []), ...(e.shiftKey ? ['Shift'] : []), key];
}

/** Which action already uses these keys, to warn before two share them. */
export function takenBy(keys: string[], except: ShortcutAction): ShortcutAction | null {
  const want = keys.join('+').toLowerCase();
  return (Object.keys(ACTIONS) as ShortcutAction[]).find(
    (id) => id !== except && bindingFor(id)?.join('+').toLowerCase() === want,
  ) ?? null;
}

/** Re-render when a binding changes. */
export function useShortcutPrefs(): number {
  const [n, setN] = useState(0);
  useEffect(() => {
    const bump = () => setN((x) => x + 1);
    window.addEventListener(EVENT, bump);
    return () => window.removeEventListener(EVENT, bump);
  }, []);
  return n;
}
