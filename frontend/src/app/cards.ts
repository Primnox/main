/* Cards the model designs in a reply. It decides when an answer is better as something to glance at
 * or press, and writes it as a ```cards fence of JSON; this reads what it wrote. Data only: there is
 * no HTML, link or script in a card, and a button sends exactly the words on it. */
import { COLOURS } from './desk/colours';
import { SCENE_NAMES, type SceneName } from './desk/Scene';

export type Card = {
  title: string;
  colour: string;
  drawing: SceneName | 'lines' | null;
  big: string;
  text: string;
  rows: [string, string][];
  list: { text: string; done?: boolean }[];
  bars: { label: string; value: number; shown: string }[];
  buttons: string[];
};

export const MAX_CARDS = 8;
const HUES: Record<string, string> = { teal: COLOURS[0], green: COLOURS[0], lavender: COLOURS[1], purple: COLOURS[1], blue: COLOURS[1], bone: COLOURS[2], white: COLOURS[2], grey: COLOURS[2], amber: COLOURS[3], yellow: COLOURS[3], orange: COLOURS[3], clay: COLOURS[4], red: COLOURS[4], pink: COLOURS[4] };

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
  const made: Card = {
    title: say(c.title, 90),
    colour: HUES[say(c.colour ?? c.color, 20).toLowerCase()] ?? COLOURS[at % COLOURS.length],
    drawing: drawing === 'none' ? null : SCENE_NAMES.includes(drawing as SceneName) ? (drawing as SceneName) : 'lines',
    big: say(c.big, 28),
    text: say(c.text, 400),
    rows,
    list,
    bars,
    buttons: [...new Set(many(c.buttons, 4).map((b) => say(b, 60)).filter(Boolean))],
  };
  return made.title || made.big || made.text || rows.length || list.length || bars.length ? made : null;
}

/** The cards in a fence, or null when it isn't (yet) something to show. */
export function readCards(source: string): Card[] | null {
  let data: unknown;
  try {
    data = JSON.parse(source);
  } catch {
    return null;
  }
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
