/* Which way a text runs, for a box somebody writes in.
 *
 * dir="auto" on a textarea gives every line the way of its own first letter, and the
 * browser looks for it again at each layout, in time that grows with the square of the
 * text: with 900,000 characters in it each key took 2.3 s (2026-12-23), and without it
 * 0.3. A paste that long becomes a file (longPaste.ts); a text that is dropped, or a
 * draft that comes back, doesn't. So a long one gets one answer, from its first letter. */
export const LONG_TEXT = 20_000;
const RIGHT_TO_LEFT = /[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]/;

export function dirOf(text: string): 'auto' | 'ltr' | 'rtl' {
  if (text.length <= LONG_TEXT) return 'auto';
  return wayOf(text);
}

/** The way of its first letter. */
export function wayOf(text: string): 'ltr' | 'rtl' {
  const first = /\p{L}/u.exec(text.slice(0, 2_000))?.[0] ?? '';
  return RIGHT_TO_LEFT.test(first) ? 'rtl' : 'ltr';
}
