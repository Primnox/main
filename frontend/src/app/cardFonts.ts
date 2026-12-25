/* Font pairs for a card: one for what is large on it, one for the rest. The model picks by name, for the feel of the
 * subject. The calm look has only faces Primnox already speaks in: DM Sans everywhere, the serif of its sign-in, the hand
 * of the notes beside a chat, the mono of its lessons. Loud and Surprise me have eight more. Each is fetched when a card first wears it, as the fonts for easier reading
 * are (easyReading.ts). A letter one lacks (₹ in some, Hindi in most) comes from DM Sans. */
import type { CSSProperties } from 'react';

type Pair = {
  head: string; body: string;
  /** Against DM Sans at the same size: how much larger or smaller the large one, and the rest, is set. */
  k: number; b?: number;
  weight: number; track: string; lead?: number;
  /** How wide a letter is, in ems, where it isn't about DM Sans's: a long figure is set to fit its card by it. */
  wide?: number;
  load: () => Promise<unknown>;
};

const LORA = () => Promise.all([import('@fontsource/lora/latin-500.css'), import('@fontsource/lora/latin-ext-500.css'), import('@fontsource/lora/latin-700.css'), import('@fontsource/lora/latin-ext-700.css')]);
const GEIST = () => Promise.all([import('@fontsource/geist-mono/500.css'), import('@fontsource/geist-mono/600.css'), import('@fontsource/geist-mono/700.css')]);

const PAIRS = {
  editorial: { head: 'Instrument Serif', body: '', k: 1.18, weight: 400, track: '-0.025em', lead: 0.98, load: () => Promise.all([import('@fontsource/instrument-serif/latin-400.css'), import('@fontsource/instrument-serif/latin-ext-400.css')]) },
  mono: { head: 'Geist Mono', body: 'Geist Mono', k: 0.88, b: 0.94, weight: 600, track: '-0.065em', load: GEIST },
  handwritten: { head: 'Patrick Hand', body: 'Patrick Hand', k: 1.12, b: 1.18, weight: 400, track: '0', lead: 1.02, load: () => import('@fontsource/patrick-hand/400.css') },
  // The loud ones (cardColours.ts LOUD), bundled like the rest (OFL, from @fontsource).
  storybook: { head: 'Fraunces', body: 'Lora', k: 0.96, weight: 700, track: '-0.035em', lead: 1.02, load: () => Promise.all([import('@fontsource/fraunces/latin-700.css'), import('@fontsource/fraunces/latin-ext-700.css'), LORA()]) },
  elegant: { head: 'Playfair Display', body: 'Lora', k: 0.96, weight: 700, track: '-0.025em', lead: 1.04, load: () => Promise.all([import('@fontsource/playfair-display/latin-700.css'), import('@fontsource/playfair-display/latin-ext-700.css'), LORA()]) },
  sporty: { head: 'Anton', body: '', k: 1.08, weight: 400, track: '0', lead: 1.08, load: () => Promise.all([import('@fontsource/anton/latin-400.css'), import('@fontsource/anton/latin-ext-400.css')]) },
  festive: { head: 'Shrikhand', body: '', k: 0.92, weight: 400, track: '-0.01em', lead: 1.08, load: () => Promise.all([import('@fontsource/shrikhand/latin-400.css'), import('@fontsource/shrikhand/latin-ext-400.css'), import('@fontsource/shrikhand/gujarati-400.css')]) },
  playful: { head: 'Baloo 2', body: 'Baloo 2', k: 1.06, b: 1.06, weight: 700, track: '-0.03em', lead: 1, load: () => Promise.all([import('@fontsource/baloo-2/latin-500.css'), import('@fontsource/baloo-2/latin-ext-500.css'), import('@fontsource/baloo-2/devanagari-500.css'), import('@fontsource/baloo-2/latin-700.css'), import('@fontsource/baloo-2/latin-ext-700.css'), import('@fontsource/baloo-2/devanagari-700.css')]) },
  techy: { head: 'Space Grotesk', body: 'Geist Mono', k: 0.95, b: 0.92, weight: 700, track: '-0.045em', load: () => Promise.all([import('@fontsource/space-grotesk/latin-700.css'), import('@fontsource/space-grotesk/latin-ext-700.css'), GEIST()]) },
  typewriter: { head: 'Special Elite', body: 'Courier Prime', k: 0.76, b: 1.03, weight: 400, track: '-0.02em', lead: 1.1, load: () => Promise.all([import('@fontsource/special-elite/latin-400.css'), import('@fontsource/special-elite/latin-ext-400.css'), import('@fontsource/courier-prime/latin-400.css'), import('@fontsource/courier-prime/latin-ext-400.css'), import('@fontsource/courier-prime/latin-700.css'), import('@fontsource/courier-prime/latin-ext-700.css')]) },
  arcade: { head: 'Press Start 2P', body: 'Geist Mono', k: 0.54, b: 0.92, weight: 400, track: '-0.02em', lead: 1.35, load: () => Promise.all([import('@fontsource/press-start-2p/latin-400.css'), import('@fontsource/press-start-2p/latin-ext-400.css'), GEIST()]) },
} satisfies Record<string, Pair>;

export type FontName = 'clean' | keyof typeof PAIRS;
/** `clean` is the app's own, DM Sans. */
export const FONT_NAMES = ['clean', ...Object.keys(PAIRS)] as FontName[];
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
  return { '--pnx-head': `'${p.head}', ${own}`, '--pnx-body': p.body ? `'${p.body}', ${own}` : own, '--pnx-k': p.k, '--pnx-b': p.b ?? 1, '--pnx-weight': p.weight, '--pnx-track': p.track, '--pnx-lead': p.lead ?? 1, '--pnx-wide': p.wide ?? 0.57 } as CSSProperties;
}
