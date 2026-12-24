/* The colours of a card are the model's to choose: any at all, for the tile, its words and its accent (the owner,
 * 2026-12-24: "let model pick everything"). Two things are kept here. What it writes is read as a colour and made into
 * six hex digits, never put into the page as it came. And whatever it picks, the words can be read: a pale yellow on
 * white is a nice idea and an unreadable card. */
import { COLOURS, INK } from './desk/colours';

export const NIGHT = '#262633';
export const PAPER = '#F6F3EA';
const [TEAL, LAVENDER, BONE, AMBER, CLAY] = COLOURS;

/** Colours by name: the app's own, and those a model reaches for when it doesn't write hex. */
const NAMED = new Map(Object.entries({
  teal: TEAL, lavender: LAVENDER, bone: BONE, amber: AMBER, clay: CLAY, rose: '#EDA6BC', sky: '#8CC0EC', moss: '#ABC56E', ink: NIGHT, night: NIGHT, dark: NIGHT,
  black: '#121214', white: '#FAFAF7', grey: '#C9C9CF', gray: '#C9C9CF', silver: '#D3D6DB', charcoal: '#33343B', slate: '#5B6675', cream: '#F7EDD5', ivory: '#FBF7E9', beige: '#E8DCC2', sand: '#E3CDA0', tan: '#CDAA7D',
  red: '#E5484D', crimson: '#B3123B', maroon: '#6B1530', burgundy: '#6E1A35', coral: '#FF7F61', salmon: '#F79A86', tomato: '#F0563A', rust: '#B4512B', brown: '#7A4B2C', chocolate: '#4C2C1B', terracotta: '#D2714E',
  orange: '#F5923E', peach: '#FFC39E', apricot: '#FBB46E', gold: '#E6B325', mustard: '#D9A521', yellow: '#FBD84B', lemon: '#FCE96A', lime: '#B7DB3F', olive: '#7C7F32', sage: '#A9BD9A', mint: '#A8E3CB', green: '#3FA35B', emerald: '#12936A', forest: '#1D5038',
  aqua: '#6FD9DE', cyan: '#4CC6DA', turquoise: '#39BFB4', blue: '#4C82F0', azure: '#4AA3F2', cobalt: '#2450B8', navy: '#1B2A52', indigo: '#45409E', periwinkle: '#8E95E1', violet: '#8558D6', purple: '#7E49B8', plum: '#6C2F62', lilac: '#C9B2EA', magenta: '#CF3A92', fuchsia: '#DB3BA6', pink: '#F49BBE', blush: '#F6CDD0',
}));

/** "#0b3d2e", "0B3D2E", "#fc0", "rgb(11, 61, 46)", "Forest green", as #0B3D2E; null for what is no colour. */
export function hex(v: unknown): string | null {
  const s = typeof v === 'string' ? v.trim().toLowerCase() : '';
  const six = /^#?([0-9a-f]{6})(?:[0-9a-f]{2})?$/.exec(s);
  if (six) return `#${six[1].toUpperCase()}`;
  const three = /^#([0-9a-f])([0-9a-f])([0-9a-f])$/.exec(s);
  if (three) return `#${three.slice(1).map((d) => d + d).join('').toUpperCase()}`;
  const rgb = /^rgba?\(\s*(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})\b[^()]*\)$/.exec(s);
  if (rgb) return write(rgb.slice(1).map(Number));
  if (!/^[a-z][a-z\s_-]*$/.test(s)) return null;
  const name = s.replace(/[\s_-]+/g, ' ');
  const whole = NAMED.get(name);
  if (whole) return whole;
  // "deep navy", "forest green": the word that names it, the first when two do.
  const word = name.length <= 24 ? name.split(/\s+/).find((w) => NAMED.has(w)) : undefined;
  return word ? NAMED.get(word)! : null;
}

const read = (c: string) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
const write = (c: number[]) => `#${c.map((v) => Math.round(Math.min(255, Math.max(0, v))).toString(16).padStart(2, '0')).join('').toUpperCase()}`;
const mix = (a: string, b: string, part: number) => { const y = read(b); return write(read(a).map((v, i) => v + (y[i] - v) * part)); };
export const lightness = (c: string) =>
  read(c).map((v) => v / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((n, v, i) => n + v * [0.2126, 0.7152, 0.0722][i], 0);
/** How far apart two colours are to read, 1 to 21. */
export const apart = (a: string, b: string) => { const [x, y] = [lightness(a), lightness(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
/** `c` taken towards another no further than it must go to stand `enough` away from `on`. */
const until = (c: string, towards: string, on: string, enough: number) => {
  for (let part = 0; part < 1; part += 0.06) { const m = mix(c, towards, part); if (apart(m, on) >= enough) return m; }
  return towards;
};
const best = (on: string, of: string[]) => of.reduce((a, b) => (apart(b, on) > apart(a, on) ? b : a));

export type Palette = {
  card: string;
  /** Its words. */
  ink: string;
  /** Its buttons, bars, ticks and drawing. */
  accent: string;
  /** Words on the accent. */
  on: string;
  /** Close to the page itself, black or white: it needs an edge to be seen at all. */
  edge: boolean;
};

const WORDS = 4.5, OURS = 6, MARKS = 3, NEAR = 2.4;

export function palette(card: string, wantedInk: string | null, wantedAccent: string | null): Palette {
  let ink = wantedInk;
  let second = wantedAccent;
  let ground = card;
  if (ink && apart(ink, card) < WORDS) {
    const away = lightness(ink) > lightness(card) ? '#000000' : '#FFFFFF';
    const deeper = until(card, away, ink, WORDS);
    if (second && apart(second, card) >= WORDS) {
      // Cream on orange can't be read, and the brown it chose for the drawing can: they change places.
      [ink, second] = [second, ink];
    } else if (apart(ink, card) >= NEAR && apart(ink, mix(card, away, 0.4)) >= WORDS) {
      // Nearly: the tile goes a shade further from its words, and both stay what they were.
      ground = deeper;
    } else {
      // The same hue, deep or pale enough to read, before giving it up for one of ours.
      const bent = until(ink, best(card, ['#000000', '#FFFFFF']), card, OURS);
      ink = apart(bent, card) >= WORDS ? bent : null;
    }
  }
  if (!ink) {
    ink = best(card, [INK, PAPER]);
    // A middling grey is far from neither: the tile itself moves a little.
    ground = until(card, ink === INK ? '#FFFFFF' : '#000000', ink, OURS);
  }
  let accent = ink;
  if (second) {
    // Further the way it already lies: cream on orange becomes white, and went through every grey on its way to brown.
    accent = until(second, lightness(second) > lightness(ground) ? '#FFFFFF' : '#000000', ground, MARKS);
    if (apart(accent, ground) < MARKS) accent = until(second, ink, ground, MARKS);
  }
  const on = [ground, PAPER, INK, '#FFFFFF', '#000000'].find((c) => apart(c, accent) >= WORDS) ?? best(accent, ['#FFFFFF', '#000000']);
  const l = lightness(ground);
  return { card: ground, ink, accent, on: second || ink !== INK ? on : '#FFFFFF', edge: l < 0.012 || l > 0.82 };
}
