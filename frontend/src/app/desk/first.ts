/* What somebody said they would use Primnox for (setup/Setup.tsx), the most important first. Home begins with those ways
 * to start; their own chats and files take the places over as they come (things.ts, arrange), which is why these are not
 * pins. Kept in this browser, like the pins and the colours. */
import { useSyncExternalStore } from 'react';
import { STARTERS, type Thing } from './things';

const KEY = 'primnox.deskFirst';
const known = new Set(STARTERS.map((s) => s.id));
let state: readonly string[] | null = null;
const listeners = new Set<() => void>();

function load(): readonly string[] {
  if (state) return state;
  try {
    const got: unknown = JSON.parse(localStorage.getItem(KEY) ?? '[]');
    state = Array.isArray(got) ? [...new Set(got.filter((x): x is string => typeof x === 'string' && known.has(x)))] : [];
  } catch {
    state = [];
  }
  return state;
}
export function setDeskFirst(ids: readonly string[]) {
  state = [...ids];
  try {
    localStorage.setItem(KEY, JSON.stringify(state));
  } catch {
    /* until the window closes */
  }
  listeners.forEach((f) => f());
}
export const useDeskFirst = () =>
  useSyncExternalStore((f) => {
    listeners.add(f);
    return () => void listeners.delete(f);
  }, load);

/** The ways to start, those first. */
export const inOrder = (starters: readonly Thing[], first: readonly string[]): Thing[] => {
  const place = (t: Thing) => (first.includes(t.id) ? first.indexOf(t.id) : first.length);
  return [...starters].sort((a, b) => place(a) - place(b));
};
/** For tests: read what is stored again. */
export const forgetDeskFirst = () => {
  state = null;
};
