/* Cards the model designs in a reply. It decides when an answer is better as something to glance at
 * or press, and writes it as a ```cards fence of JSON; this reads what it wrote. Data only: there is
 * no HTML, link or script in a card, and a button sends exactly the words on it. */
import { hex, NIGHT, palette, PALETTES, type Palette } from './cardColours';
import { readFont, type FontName } from './cardFonts';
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
const PALETTES_BY = new Map(Object.entries(PALETTES));
const BARE: readonly Theme[] = ['receipt', 'note', 'page', 'score'];
/** Results side by side: two to four, each short enough to be large. Anything else is a table, and drawn as one. */
const isScore = (rows: readonly [string, string][]) => rows.length > 1 && rows.length < 5 && rows.every(([a, b]) => b && b.length <= 9 && a.length <= 24);

const obj = (v: unknown): Record<string, unknown> | null => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : null);
/** One line of text. Cut at a word, and shown as cut: a model's long line ended "(Haleem is R". */
const say = (v: unknown, max: number): string => {
  const s = typeof v === 'string' || typeof v === 'number' ? String(v).replace(/\s+/g, ' ').trim() : '';
  return s.length <= max ? s : `${s.slice(0, max - 1).replace(/\s+\S*$/, '')}…`;
};
const many = (v: unknown, max: number): unknown[] => (Array.isArray(v) ? v.slice(0, max) : []);

function card(raw: unknown, at: number): Card | null {
  const c = obj(raw);
  if (!c) return null;
  const rows = (Array.isArray(c.rows) ? c.rows : Object.entries(obj(c.rows) ?? {}))
    .slice(0, 12)
    .map((r: unknown): [string, string] => (Array.isArray(r) ? [say(r[0], 60), say(r[1], 280)] : [say(obj(r)?.label, 60), say(obj(r)?.value, 280)]))
    .filter(([a, b]: [string, string]) => a || b);
  const list = many(c.list, 16)
    .map((i) => {
      const o = obj(i);
      return o ? { text: say(o.text, 240), ...(typeof o.done === 'boolean' ? { done: o.done } : {}) } : { text: say(i, 240) };
    })
    .filter((i) => i.text);
  const bars = many(c.bars, 12)
    .map((b) => {
      const [label, value, shown] = Array.isArray(b) ? b : [obj(b)?.label, obj(b)?.value, obj(b)?.shown];
      const n = typeof value === 'number' ? value : Number(String(value ?? '').replace(/[^\d.-]/g, '') || NaN);
      return { label: say(label, 40), value: n, shown: say(shown, 20) || say(value, 20) };
    })
    .filter((b) => b.label && Number.isFinite(b.value) && b.value >= 0);
  const drawing = say(c.drawing, 20).toLowerCase();
  const wanted = say(c.theme, 20).toLowerCase() as Theme;
  const theme: Theme = !(THEMES as readonly string[]).includes(wanted) || (wanted === 'score' && !isScore(rows)) || (wanted === 'page' && !say(c.big, 28)) ? 'plain' : wanted;
  // A palette by its name, or three colours as a list; or "colour", "ink" and "accent" apart.
  const given = c.palette ?? c.colours ?? c.colour ?? c.color;
  const ready = typeof given === 'string' ? PALETTES_BY.get(given.trim().toLowerCase()) : undefined;
  const set: readonly unknown[] = ready ?? (Array.isArray(given) ? given : []);
  const by = obj(given) ?? {};
  const colours = palette(
    hex(ready ? set[0] : c.colour ?? c.color ?? c.background ?? by.card ?? by.colour ?? by.background ?? set[0] ?? c.palette) ?? WEARS[wanted] ?? COLOURS[at % COLOURS.length],
    hex(c.ink ?? by.ink ?? by.text ?? set[1]),
    hex(c.accent ?? by.accent ?? set[2]),
  );
  const made: Card = {
    title: say(c.title, 90),
    theme,
    colours,
    // A note is written by hand unless something else is asked for.
    font: readFont(c.font) ?? (theme === 'note' ? 'handwritten' : 'clean'),
    drawing: drawing === 'none' ? null : ([...SCENE_NAMES, ...MOTIF_NAMES] as string[]).includes(drawing) ? (drawing as SceneName | MotifName) : BARE.includes(theme) && drawing !== 'lines' ? null : 'lines',
    big: say(c.big, 28),
    text: say(c.text, 400),
    rows,
    list,
    bars,
    buttons: [...new Set(many(c.buttons, 4).map((b) => say(obj(b)?.text ?? obj(b)?.label ?? b, 60)).filter(Boolean))],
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

const FIELDS = new Set(['theme', 'title', 'big', 'text', 'rows', 'list', 'bars', 'buttons', 'colour', 'color', 'ink', 'accent', 'background', 'colours', 'palette', 'font', 'drawing']);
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
