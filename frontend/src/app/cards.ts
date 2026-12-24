/* Cards the model designs in a reply. It decides when an answer is better as something to glance at
 * or press, and writes it as a ```cards fence of JSON; this reads what it wrote. Data only: there is
 * no HTML, link or script in a card, and a button sends exactly the words on it. */
import { hex, NIGHT, palette, PALETTES, type Palette } from './cardColours';
import { FONT_NAMES, type FontName } from './cardFonts';
import { drawingOf, fontOf, many, obj, paletteOf, pick, readBar, readItem, readRow, say, themeOf } from './cardWords';
import { COLOURS } from './desk/colours';
import { MOTIF_NAMES, type MotifName } from './desk/Motif';
import { SCENE_NAMES, type SceneName } from './desk/Scene';

/* What a card is shaped like. The model picks one that suits what is on it, or none. */
export const THEMES = ['ticket', 'receipt', 'note', 'page', 'poster', 'score', 'postcard'] as const;
export type Theme = (typeof THEMES)[number] | 'plain';

export type Card = {
  title: string;
  theme: Theme;
  /** Any the model likes, as it chose them (cardColours.ts). */
  colours: Palette;
  font: FontName;
  drawing: SceneName | MotifName | 'lines' | null;
  big: string;
  text: string;
  rows: [string, string][];
  list: { text: string; done?: boolean }[];
  bars: { label: string; value: number; shown: string }[];
  buttons: string[];
};

export const MAX_CARDS = 8;
const [, , BONE, AMBER] = COLOURS;
const SKY = '#8CC0EC';
/* What a theme wears when the model names no colour, and whether it wants a drawing nobody asked for. */
const WEARS: Partial<Record<Theme, string>> = { receipt: BONE, note: AMBER, page: BONE, score: NIGHT, postcard: SKY };
const DRAWN = [...SCENE_NAMES, ...MOTIF_NAMES] as (SceneName | MotifName)[];
const PALETTES_BY = new Map(Object.entries(PALETTES));
const BARE: readonly Theme[] = ['receipt', 'note', 'page', 'score'];
/** Results side by side: two to four, each short enough to be large. Anything else is a table, and drawn as one. */
const isScore = (rows: readonly [string, string][]) => rows.length > 1 && rows.length < 5 && rows.every(([a, b]) => b && b.length <= 9 && a.length <= 24);

function card(raw: unknown, at: number): Card | null {
  const c = obj(raw);
  if (!c) return null;
  const rows = many(c.rows).slice(0, 12).map(readRow).filter(([a, b]) => a || b);
  const list = many(c.list ?? c.items).slice(0, 16).map(readItem).filter((i) => i.text);
  const bars = many(c.bars).slice(0, 12).map(readBar).filter((b) => b.label && Number.isFinite(b.value) && b.value >= 0);
  const big = say(c.big, 28);
  const wanted = themeOf(c.theme, THEMES) ?? 'plain';
  const theme: Theme = (wanted === 'score' && !isScore(rows)) || (wanted === 'page' && !big) ? 'plain' : wanted;
  // A palette by its name, or three colours as a list; or "colour", "ink" and "accent" apart.
  const given = c.palette ?? c.colours ?? c.colour ?? c.color ?? (themeOf(c.theme, THEMES) ? undefined : c.theme);
  const by = obj(given) ?? {};
  const listed: readonly unknown[] = Array.isArray(given) ? given : [];
  const isName = typeof given === 'string' ? given : listed.length === 1 ? listed[0] : by.name;
  // What is a colour to anybody ("#173F3B", "navy") is that colour, unless it is the name of a palette whole.
  const name = PALETTES_BY.has(String(isName).trim().toLowerCase()) || !hex(isName) ? paletteOf(isName, [...PALETTES_BY.keys()]) : null;
  const set: readonly unknown[] = name ? PALETTES_BY.get(name)! : listed;
  const colours = palette(
    hex(name ? set[0] : c.colour ?? c.color ?? c.background ?? by.card ?? by.colour ?? by.background ?? set[0] ?? c.palette) ?? WEARS[wanted] ?? COLOURS[at % COLOURS.length],
    hex(c.ink ?? by.ink ?? by.text ?? set[1]),
    hex(c.accent ?? by.accent ?? set[2]),
  );
  const drawing = say(c.drawing, 40).toLowerCase();
  const made: Card = {
    title: say(c.title ?? c.heading, 90),
    theme,
    colours,
    // A note is written by hand unless something else is asked for.
    font: fontOf(c.font, FONT_NAMES) ?? (theme === 'note' ? 'handwritten' : 'clean'),
    drawing: drawing === 'none' ? null : drawing === 'lines' ? 'lines' : drawingOf(drawing, DRAWN) ?? (BARE.includes(theme) ? null : 'lines'),
    big,
    text: say(c.text ?? c.description ?? c.subtitle, 400),
    rows,
    list,
    bars,
    buttons: [...new Set(many(c.buttons).slice(0, 4).map((b) => say(obj(b) ? pick(obj(b)!, 'text', 'label', 'title', 'message', 'name') : b, 60)).filter(Boolean))],
  };
  return made.title || made.big || made.text || rows.length || list.length || bars.length ? made : null;
}

/** JSON as smaller models write it: a comma too many, notes, curly quotes round a name, a line
 *  break inside a text, Python's True, or cards one after another with no list around them. Only
 *  what is outside a text is touched, and what still can't be read is null. */
function loose(source: string): unknown {
  try {
    return JSON.parse(source);
  } catch {
    /* mended below */
  }
  const out: string[] = [];
  let depth = 0;
  let tops = 0;
  for (let i = 0; i < source.length; i++) {
    const c = source[i];
    const close = c === '"' ? '"' : c === '“' || c === '”' ? '”' : c === "'" ? "'" : '';
    if (close) {
      let text = '';
      let end = i + 1;
      // An apostrophe in a 'text' ends it only where something can follow a text.
      const ends = (at: number) => source[at] === close && (close !== "'" || /^\s*([,:\]}]|$)/.test(source.slice(at + 1)));
      while (end < source.length && !ends(end)) {
        if (source[end] === '\\') {
          text += source[end + 1] === "'" ? "'" : source.slice(end, end + 2);
          end += 2;
        } else {
          text += source[end] === '\n' ? '\\n' : source[end] === '\r' ? '' : source[end] === '\t' ? '\\t' : source[end] === '"' ? '\\"' : source[end];
          end++;
        }
      }
      if (end >= source.length) return null; // still being written
      out.push(`"${text}"`);
      i = end;
    } else if (c === '/' && source[i + 1] === '/') {
      while (i < source.length && source[i] !== '\n') i++;
    } else if (c === '/' && source[i + 1] === '*') {
      i = source.indexOf('*/', i);
      if (i < 0) return null;
      i++;
    } else {
      if ('{['.includes(c)) {
        if (depth === 0 && tops++) out.push(',');
        depth++;
      }
      if ('}]'.includes(c)) depth--;
      if (depth > 0 || '}]'.includes(c)) out.push(c);
    }
  }
  // The texts are whole pieces of `out`, so these see only what is between them.
  const isText = (s: string) => s.length > 1 && s[0] === '"';
  const tidy = out
    .reduce<string[]>((all, s) => {
      if (isText(s) || !all.length || isText(all[all.length - 1])) all.push(s);
      else all[all.length - 1] += s;
      return all;
    }, [])
    .map((s) => (isText(s) ? s : s.replace(/,(\s*[}\]])/g, '$1').replace(/\bTrue\b/g, 'true').replace(/\bFalse\b/g, 'false').replace(/\bNone\b/g, 'null').replace(/([{,]\s*)([A-Za-z_]\w*)(\s*:)/g, '$1"$2"$3')))
    .join('');
  try {
    return JSON.parse(tops > 1 ? `[${tidy}]` : tidy);
  } catch {
    return null;
  }
}

const FIELDS = new Set(['theme', 'title', 'big', 'text', 'rows', 'list', 'bars', 'buttons', 'colour', 'color', 'ink', 'accent', 'background', 'colours', 'palette', 'font', 'drawing', 'heading', 'description', 'subtitle', 'items']);
/** Whether a ```json block is really a card: some models write the right thing under the usual name. */
export function isCardJson(source: string): boolean {
  if (!/"(?:cards|drawing|colou?r|buttons|big)"\s*:/.test(source)) return false;
  const data = loose(source);
  const one = (v: unknown) => {
    const o = obj(v);
    return !!o && Object.keys(o).every((k) => FIELDS.has(k)) && 'title' in o && ('drawing' in o || 'buttons' in o || 'big' in o || 'colour' in o);
  };
  const cards = obj(data)?.cards ?? data;
  return Array.isArray(cards) ? cards.length > 0 && cards.every(one) : one(cards);
}

/** The cards in a fence, or null when it isn't (yet) something to show. */
export function readCards(source: string): Card[] | null {
  const data = loose(source);
  if (data === null) return null;
  const raw = Array.isArray(data) ? data : Array.isArray(obj(data)?.cards) ? (obj(data)!.cards as unknown[]) : [data];
  const made = raw.slice(0, MAX_CARDS).map(card).filter((c): c is Card => !!c);
  return made.length ? made : null;
}

/** The same in words, for copying, reading aloud and anywhere a tile can't go. */
export function cardsAsText(source: string): string {
  const cards = readCards(source);
  if (!cards) return source;
  return cards
    .map((c) =>
      [[c.title, c.big].filter(Boolean).join(': '), c.text, ...c.rows.map(([a, b]) => (a && b ? `${a}: ${b}` : a || b)), ...c.list.map((i) => `${i.done === undefined ? '•' : i.done ? '☑' : '☐'} ${i.text}`), ...c.bars.map((b) => `${b.label}: ${b.shown}`)]
        .filter(Boolean)
        .join('\n'),
    )
    .join('\n\n');
}
