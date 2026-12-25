/* What Primnox is made of: flat tiles, poured by the drop, or liquid. The person's to pick, for everything at once: the
 * cards in a reply, the tiles on Home, the head of a chat, and how it thinks (Settings > Appearance > Style). Flat is how
 * it starts. The three were drawn on 2026-12-23, and the owner wanted people to choose. Kept with the other settings,
 * since the model is told of it (context/cards.py), and here, so the app opens in it. */
import { createContext, useContext, useSyncExternalStore } from 'react';
import { api } from '../lib/crs';

export const APP_STYLES = ['flat', 'poured', 'liquid'] as const;
export type AppStyle = (typeof APP_STYLES)[number];
export const STYLE_KEY = 'look.style';
const HERE = 'primnox.style';
export const readStyle = (v: unknown): AppStyle => ((APP_STYLES as readonly unknown[]).includes(v) ? (v as AppStyle) : 'flat');

let now: AppStyle | null = null;
let asked = false;
const listeners = new Set<() => void>();
/** For the stylesheets (styles/desk.css, "Liquid all over"). */
const mark = (style: AppStyle) => {
  if (style === 'flat') delete document.documentElement.dataset.pnxStyle;
  else document.documentElement.dataset.pnxStyle = style;
};
function here(): AppStyle {
  if (now) return now;
  try { now = readStyle(localStorage.getItem(HERE)); } catch { now = 'flat'; }
  mark(now);
  return now;
}
export function showStyle(style: AppStyle) {
  if (style === here()) return;
  now = style;
  mark(style);
  try { localStorage.setItem(HERE, style); } catch { /* until the window closes */ }
  listeners.forEach((f) => f());
}
let presses = 0;
let sending: Promise<void> | null = null;
let wanted: AppStyle | null = null;
/** What is kept with the settings, on the screen. An answer asked for before a press is older than the press, and is dropped. */
export async function readKept() {
  const at = sending ? -1 : presses;
  const r = await api.settings();
  if (at === presses) showStyle(readStyle(r.stored?.[STYLE_KEY]));
}
/** Picked: on the screen at once, and kept. One write at a time, and only the last press after it: three sent together
 * could land in any order, and a slow refusal of the first put the screen back over the third. */
export function pickStyle(next: AppStyle): Promise<void> {
  const before = here();
  presses++;
  wanted = next;
  showStyle(next);
  return (sending ??= keep(before));
}
async function keep(kept: AppStyle) {
  try {
    while (wanted) {
      const next = wanted;
      wanted = null;
      try {
        const r = await api.writeSettings({ [STYLE_KEY]: next });
        if (r.rejected?.[STYLE_KEY]) throw new Error(r.rejected[STYLE_KEY]);
        kept = next;
      } catch (e) {
        if (wanted) continue; // Pressed again since: that one decides.
        showStyle(kept);
        throw e;
      }
    }
  } finally { sending = null; }
}
// Another window of the app: what is picked there is picked here too. Not while this one is keeping its own.
if (typeof window !== 'undefined') window.addEventListener('storage', (e) => {
  if (e.key !== HERE || !e.newValue || sending) return;
  presses++;
  showStyle(readStyle(e.newValue));
});
const listen = (f: () => void) => {
  listeners.add(f);
  // Once, with the first tile there is: it may have been picked on another screen of the same account.
  if (!asked) {
    asked = true;
    readKept().catch(() => { asked = false; });
  }
  return () => void listeners.delete(f);
};
/** One of them whatever is picked, for the examples in Settings. */
export const StyleContext = createContext<AppStyle | null>(null);
export function useAppStyle(): AppStyle {
  const picked = useSyncExternalStore(listen, here, () => 'flat' as const);
  return useContext(StyleContext) ?? picked;
}
