/* What cards are made of: flat tiles, poured out by the drop, or liquid. The person's to pick, for every card at once,
 * old ones too: it is how the app draws them, where their colours are the model's (Settings > Appearance > Cards).
 * Kept with the other settings, since the model is told of it (context/cards.py), and here, so a chat opens in it. */
import { createContext, useContext, useSyncExternalStore } from 'react';
import { api } from '../lib/crs';

export const CARD_WAYS = ['flat', 'poured', 'liquid'] as const;
export type CardWay = (typeof CARD_WAYS)[number];
export const WAY_KEY = 'chat.card_way';
const HERE = 'primnox.cardWay';
export const readWay = (v: unknown): CardWay => ((CARD_WAYS as readonly unknown[]).includes(v) ? (v as CardWay) : 'flat');

let now: CardWay | null = null;
let asked = false;
const listeners = new Set<() => void>();
function here(): CardWay {
  if (now) return now;
  try { now = readWay(localStorage.getItem(HERE)); } catch { now = 'flat'; }
  return now;
}
export function showWay(way: CardWay) {
  if (way === here()) return;
  now = way;
  try { localStorage.setItem(HERE, way); } catch { /* until the window closes */ }
  listeners.forEach((f) => f());
}
const listen = (f: () => void) => {
  listeners.add(f);
  // Once, with the first card there is: it may have been picked on another screen of the same account.
  if (!asked) {
    asked = true;
    api.settings().then((r) => showWay(readWay(r.stored?.[WAY_KEY])), () => { asked = false; });
  }
  return () => void listeners.delete(f);
};
/** One of them whatever is picked, for the examples in Settings. */
export const WayContext = createContext<CardWay | null>(null);
export function useCardWay(): CardWay {
  const picked = useSyncExternalStore(listen, here, () => 'flat' as const);
  return useContext(WayContext) ?? picked;
}
