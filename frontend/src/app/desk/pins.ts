/* Where you put things on the desk. A tile you drag, or pin, stays in its place while newer things
 * come and go around it; the rest of the desk goes on arranging itself (things.ts, arrange).
 *
 * Kept in this browser, like the colours: a place, not a fact about the thing. A pin whose thing is
 * gone (deleted, archived) holds nothing, and its place is used until the thing is back. */
import { useSyncExternalStore } from 'react';

/** The place of a tile (0 is the large one), and what is pinned there. */
export type Pins = Readonly<Record<number, string>>;
/** After a tile is moved the others stay exactly where they were, until something new happens (`was`
 *  is things.ts, newsOf): then those that aren't pinned find their own places again. */
export type Settled = { was: string; at: Readonly<Record<string, number>> };
export type DeskPins = { pins: Pins; settled: Settled | null };

const KEY = 'primnox.deskPins';
export const PLACES = 5;
let state: DeskPins | null = null;
const listeners = new Set<() => void>();

function load(): DeskPins {
  if (state) return state;
  const pins: Record<number, string> = {};
  try {
    const got: unknown = JSON.parse(localStorage.getItem(KEY) ?? '{}');
    if (got && typeof got === 'object') {
      for (const [place, key] of Object.entries(got)) {
        const n = Number(place);
        if (Number.isInteger(n) && n >= 0 && n < PLACES && typeof key === 'string' && !Object.values(pins).includes(key)) pins[n] = key;
      }
    }
  } catch {
    /* nothing is pinned */
  }
  state = { pins, settled: null };
  return state;
}

function set(pins: Record<number, string>, settled: Settled | null) {
  state = { pins, settled };
  try {
    localStorage.setItem(KEY, JSON.stringify(pins));
  } catch {
    /* pinned until the app is closed */
  }
  listeners.forEach((f) => f());
}

export const deskPins = (): DeskPins => load();
export const useDeskPins = (): DeskPins =>
  useSyncExternalStore((f) => {
    listeners.add(f);
    return () => void listeners.delete(f);
  }, load);

export const placeOf = (pins: Pins, key: string): number | undefined => {
  const found = Object.entries(pins).find(([, k]) => k === key);
  return found && Number(found[0]);
};
const without = (pins: Pins, ...keys: string[]) => Object.fromEntries(Object.entries(pins).filter(([, k]) => !keys.includes(k)));
const stay = (order: readonly string[], was: string): Settled => ({ was, at: Object.fromEntries(order.map((k, i) => [k, i])) });

/** Two tiles trade places. The one that was moved is pinned where it lands; the other is pinned only
 *  if it already was. `order`: what is on the desk, by place; `was`: the newest thing then (things.ts, newsOf). */
export function trade(order: readonly string[], was: string, from: number, to: number): void {
  const [a, b] = [order[from], order[to]];
  if (a === undefined || b === undefined || from === to) return;
  const pins = load().pins;
  const next: Record<number, string> = { ...without(pins, a, b), [to]: a };
  if (placeOf(pins, b) !== undefined) next[from] = b;
  const after = [...order];
  after[to] = a;
  after[from] = b;
  set(next, stay(after, was));
}

/** Pin what is at a place to it, or let it go. Nothing moves either way. */
export function togglePin(order: readonly string[], was: string, place: number): void {
  const key = order[place];
  if (key === undefined) return;
  const pins = load().pins;
  const next = without(pins, key);
  if (placeOf(pins, key) === undefined) next[place] = key;
  set(next, stay(order, was));
}

/** From the sidebar, for a chat that may not be on the desk: into the last place nobody has pinned,
 *  so the large tile stays the newest thing. False when every place is taken. */
export function putOnDesk(key: string): boolean {
  const pins = load().pins;
  if (placeOf(pins, key) !== undefined) return true;
  for (let place = PLACES - 1; place >= 0; place -= 1) {
    if (pins[place] === undefined) {
      set({ ...pins, [place]: key }, null);
      return true;
    }
  }
  return false;
}
export const takeOffDesk = (key: string): void => set(without(load().pins, key), null);

/** For tests: read what is stored again. */
export const forgetPins = () => {
  state = null;
};
