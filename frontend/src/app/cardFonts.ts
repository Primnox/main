/* Font pairs for a card: one for what is large on it, one for the rest. The model picks by name, for the feel of the
 * subject. Only faces Primnox already speaks in: DM Sans everywhere, the serif of its sign-in, the hand of the notes
 * beside a chat, the mono of its lessons. Each is fetched when a card first wears it, as the fonts for easier reading
 * are (easyReading.ts). A letter one lacks (₹ in some, Hindi in most) comes from DM Sans. */
import type { CSSProperties } from 'react';

type Pair = {
  head: string; body: string;
  /** Against DM Sans at the same size: how much larger or smaller the large one, and the rest, is set. */
  k: number; b?: number;
  weight: number; track: string; lead?: number;
  load: () => Promise<unknown>;
};

const PAIRS = {
  editorial: { head: 'Instrument Serif', body: '', k: 1.18, weight: 400, track: '-0.025em', lead: 0.98, load: () => Promise.all([import('@fontsource/instrument-serif/latin-400.css'), import('@fontsource/instrument-serif/latin-ext-400.css')]) },
  mono: { head: 'Geist Mono', body: 'Geist Mono', k: 0.88, b: 0.94, weight: 600, track: '-0.065em', load: () => Promise.all([import('@fontsource/geist-mono/500.css'), import('@fontsource/geist-mono/600.css'), import('@fontsource/geist-mono/700.css')]) },
  handwritten: { head: 'Patrick Hand', body: 'Patrick Hand', k: 1.12, b: 1.18, weight: 400, track: '0', lead: 1.02, load: () => import('@fontsource/patrick-hand/400.css') },
} satisfies Record<string, Pair>;

export type FontName = 'clean' | keyof typeof PAIRS;
/** `clean` is the app's own, DM Sans. */
export const FONT_NAMES = ['clean', ...Object.keys(PAIRS)] as FontName[];
export const readFont = (v: unknown): FontName | null => {
  const name = typeof v === 'string' ? v.trim().toLowerCase() : '';
  return (FONT_NAMES as string[]).includes(name) ? (name as FontName) : null;
};

const asked = new Set<FontName>();
/** Fetch a pair, once. Until it is here, and if it can't be had, the card is in the app's own font. */
export function wear(name: FontName): void {
  if (name === 'clean' || asked.has(name)) return;
  asked.add(name);
  PAIRS[name].load().catch(() => asked.delete(name));
}

export function fontStyle(name: FontName): CSSProperties {
  if (name === 'clean') return {};
  const p: Pair = PAIRS[name];
  const own = 'var(--fontFamilyBase)';
  return { '--pnx-head': `'${p.head}', ${own}`, '--pnx-body': p.body ? `'${p.body}', ${own}` : own, '--pnx-k': p.k, '--pnx-b': p.b ?? 1, '--pnx-weight': p.weight, '--pnx-track': p.track, '--pnx-lead': p.lead ?? 1 } as CSSProperties;
}
