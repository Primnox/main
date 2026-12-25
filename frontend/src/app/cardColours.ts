/* The colours of a card are the model's to choose: any at all, for the tile, its words and its accent, and they are
 * drawn as it chose them (the owner, 2026-12-24: "let the model pick everything"). There was a check here that moved
 * colours too close to read; he had it taken out. All that is done is to read what the model wrote as a colour and make
 * it six hex digits, so nothing it writes goes into the page as it came, and to fill in one it left out. */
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
export const lightness = (c: string) =>
  read(c).map((v) => v / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((n, v, i) => n + v * [0.2126, 0.7152, 0.0722][i], 0);
/** How far apart two colours are to read, 1 to 21. */
export const apart = (a: string, b: string) => { const [x, y] = [lightness(a), lightness(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
const best = (on: string, of: string[]) => of.reduce((a, b) => (apart(b, on) > apart(a, on) ? b : a));

/** Palettes ready to wear: the card, its words, its accent. The calm ones are one family with the desk (colours.ts):
 *  flat, muted, no two louder than each other. A light one is a desk tile, in the desk's ink and with its black line; a
 *  deep one is a tile at night, in bone, with its line in the light of the same colour. */
const DEEP = '#F1EDE4';
type Three = readonly [string, string, string];
export const CALM: Record<string, Three> = {
  teal: [TEAL, INK, INK],
  lavender: [LAVENDER, INK, INK],
  bone: [BONE, INK, INK],
  amber: [AMBER, INK, INK],
  clay: [CLAY, INK, INK],
  rose: ['#DFA0AD', INK, INK],
  sky: ['#8DB7DB', INK, INK],
  sage: ['#A1B88A', INK, INK],
  sand: ['#D6BF90', INK, INK],
  paper: ['#EEEAE0', INK, '#A94A33'],
  pine: ['#173F3B', DEEP, '#63C9BF'],
  dusk: ['#2A2C4E', DEEP, '#A3A9EC'],
  cocoa: ['#40291F', DEEP, '#E4AE66'],
  wine: ['#47222F', DEEP, '#E5A5B2'],
  moss: ['#313A22', DEEP, '#B3C89B'],
  night: ['#1E1E27', DEEP, '#DF8B75'],
};

/** The loud ones, each from a place or a thing, for who picks Loud in Settings. They came first and were all there was
 *  for an hour; the owner wanted "something which suits the aesthetic", and then for people to say which (2026-12-24). */
export const LOUD: Record<string, Three> = {
  'night train': ['#14213D', '#F5EBDD', '#FCA311'],
  mango: ['#FFC145', '#3B1F0B', '#C4261D'],
  'deep sea': ['#053B50', '#E6F4F1', '#64CCC5'],
  forest: ['#0B3D2E', '#F4E9CD', '#F2A541'],
  beetroot: ['#5C1A3B', '#FFE3EC', '#FF7FA8'],
  monsoon: ['#2F4858', '#EAF2F6', '#8FC9E8'],
  newsprint: ['#F4EEDF', '#23211E', '#C2412A'],
  mint: ['#BDF0E3', '#0B4F4A', '#D43D2A'],
  sunset: ['#F95838', '#2B0F0A', '#FFF6E6'],
  lilac: ['#D9C7FF', '#2C1A5E', '#6A3FD0'],
  chilli: ['#A81C26', '#FFF0E0', '#FFC94A'],
  olive: ['#4F5D24', '#FBF6E2', '#E9C46A'],
  espresso: ['#2E1D16', '#F3E3D0', '#E09A55'],
  bubblegum: ['#FFC2DA', '#5A0F3C', '#C2185B'],
  marigold: ['#FFB000', '#2A1A00', '#7A1E48'],
  'pink city': ['#E8968F', '#3C1114', '#7A1F2B'],
  ice: ['#DDF1FA', '#0F3350', '#1769C2'],
  terminal: ['#0E1512', '#DDF5E3', '#4ADE80'],
  neon: ['#17121F', '#E6FF3C', '#FF4FD0'],
  brick: ['#9C4122', '#FFF2E4', '#FFD08A'],
};
/** A card is drawn in the palette it names whichever look is picked now: an old one keeps its colours. */
export const PALETTES: Record<string, Three> = { ...CALM, ...LOUD };

export type Palette = {
  card: string;
  /** Its words. */
  ink: string;
  /** Its buttons, bars, ticks and drawing. */
  accent: string;
  /** Words on the accent, which the model isn't asked for. */
  on: string;
  /** Close to the page itself, black or white: it needs an edge to be seen at all. */
  edge: boolean;
};

export function palette(card: string, ink: string | null, accent: string | null): Palette {
  // Only what was left out is chosen here: words that show on the card, and an accent like the words.
  const words = ink ?? best(card, [INK, PAPER]);
  const mark = accent ?? words;
  const l = lightness(card);
  return { card, ink: words, accent: mark, on: mark === INK ? '#FFFFFF' : apart(card, mark) >= 4.5 ? card : best(mark, ['#FFFFFF', INK]), edge: l < 0.012 || l > 0.82 };
}
