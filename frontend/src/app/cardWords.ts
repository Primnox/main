/* What a model writes in a card, taken for what it means. It is told the names and shapes (backend context/cards.py),
 * and then says "boarding pass", puts stars round a word, or gives a price as "₹12k": the thing is clear, and a card
 * that drops half of it is worse than none. Nothing here guesses at what is on a card, only at how it was spelled. */

/** One line of plain text: without the marks a chat's text would have, cut at a word, and shown as cut. */
export function say(v: unknown, max: number): string {
  if (typeof v !== 'string' && typeof v !== 'number') return '';
  // Long enough to cut from, short enough that nothing below takes a second over it.
  const s = String(v).slice(0, max * 6 + 200)
    .replace(/<(?:br|\/p|\/div|\/li)\s*\/?>/gi, ' ').replace(/<\/?(?:b|i|u|s|em|strong|span|small|mark|code|sub|sup|p|div|li|ul|ol)(?:\s[^<>]*)?>/gi, '')
    .replace(/!?\[([^[\]]+)\]\([^()\s]*\)/g, '$1')
    .replace(/(\*\*|__|~~)(?=\S)([^*_~]+)\1/g, '$2').replace(/(^|[\s("“'])([*_])(?=\S)([^*_\n]*[^\s*_])\2(?=$|[\s)"”'.,:;!?])/g, '$1$3').replace(/`([^`]+)`/g, '$1')
    .replace(/^\s*#{1,6}\s+/, '').replace(/\s+/g, ' ').trim();
  return s.length <= max ? s : `${s.slice(0, max - 1).replace(/\s+\S*$/, '')}…`;
}

export const obj = (v: unknown): Record<string, unknown> | null => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : null);
const scalar = (v: unknown): v is string | number => typeof v === 'string' || typeof v === 'number';
/** The first of these names that has something in it. */
export const pick = (o: Record<string, unknown>, ...names: string[]): unknown => names.map((n) => o[n]).find((v) => scalar(v) && v !== '');
/** A list, one thing where a list belongs, a text with a line each, or an object of names and values. */
export const many = (v: unknown): unknown[] => (Array.isArray(v) ? v : typeof v === 'string' ? v.split(/\r?\n/).filter((x) => x.trim()) : obj(v) ? Object.entries(v as object) : []);

const LABELS = ['label', 'name', 'item', 'key', 'title', 'what', 'heading', 'day', 'time'];
const VALUES = ['value', 'price', 'amount', 'text', 'detail', 'details', 'description', 'total', 'cost', 'count'];

/** A row: ["Thali", "₹960"], {name, price}, "Thali: ₹960", or more than two columns, the rest kept together. */
export function readRow(r: unknown): [string, string] {
  if (Array.isArray(r)) return [say(r[0], 60), say(r.slice(1).filter(scalar).map((x) => say(x, 280)).filter(Boolean).join(' · '), 280)];
  const o = obj(r);
  if (o) {
    const [a, b] = [pick(o, ...LABELS), pick(o, ...VALUES)];
    if (a !== undefined && b !== undefined) return [say(a, 60), say(b, 280)];
    const [first, ...rest] = Object.values(o).filter(scalar);
    return [say(first, 60), say(rest.map((x) => say(x, 280)).join(' · '), 280)];
  }
  // A colon with a space after it: the one in 9:30 is part of a time.
  const m = typeof r === 'string' ? /^\s*(?:[-*•]\s+)?(.{1,60}?)\s*(?::\s+|\s[–—|]\s)(.+)$/s.exec(r) : null;
  return m ? [say(m[1], 60), say(m[2], 280)] : [say(r, 60), ''];
}

export function readItem(i: unknown): { text: string; done?: boolean } {
  const o = obj(i);
  if (o) {
    const done = [o.done, o.checked, o.completed, o.complete].find((d): d is boolean => typeof d === 'boolean');
    return { text: say(pick(o, 'text', 'item', 'title', 'label', 'name', 'task', 'value'), 240), ...(done === undefined ? {} : { done }) };
  }
  const m = typeof i === 'string' ? /^\s*(?:[-*•]\s+)?(?:\[([ xX✓])\]\s*|([☐☑✅✓✔])\s*)?(.*)$/s.exec(i) : null;
  if (!m) return { text: say(i, 240) };
  const mark = m[1] ?? m[2];
  return { text: say(m[3], 240), ...(mark === undefined ? {} : { done: !(mark === ' ' || mark === '☐') }) };
}

const TIMES: [RegExp, number][] = [[/^(?:k|thousand)$/i, 1e3], [/^(?:M|mn|mio|million)$/, 1e6], [/^(?:b|bn|billion)$/i, 1e9], [/^(?:l|lac|lacs|lakh|lakhs)$/i, 1e5], [/^(?:cr|crore|crores)$/i, 1e7], [/^(?:min|mins|minute|minutes)$/i, 1 / 60]];
/** "₹12k", "1.5 lakh", "45%", "1h 30m" as a number to draw a bar by; NaN for what has none. */
export function amount(v: unknown): number {
  if (typeof v === 'number') return v;
  const s = typeof v === 'string' ? v : '';
  const time = /(\d+(?:\.\d+)?)\s*h(?:rs?|ours?)?\s*(\d+)\s*(?:m|min)/i.exec(s);
  if (time) return Number(time[1]) + Number(time[2]) / 60;
  const m = /(-\s?)?\D{0,4}?(\d[\d,]*(?:\.\d+)?|\.\d+)\s*([a-z]+)?/i.exec(s.replace(/−/g, '-'));
  if (!m) return NaN;
  const by = TIMES.find(([r]) => m[3] && r.test(m[3]))?.[1] ?? 1;
  return (m[1] ? -1 : 1) * Number(m[2].replace(/,/g, '')) * by;
}

export function readBar(b: unknown): { label: string; value: number; shown: string } {
  const o = obj(b);
  const [label, value, shown] = Array.isArray(b) ? b : o ? [pick(o, ...LABELS), pick(o, 'value', 'amount', 'count', 'total', 'number', 'percent', 'price', 'cost'), pick(o, 'shown', 'display', 'text')] : readRow(b);
  return { label: say(label, 40), value: amount(value), shown: say(shown, 20) || say(value, 20) };
}

/* Names said another way. */
const ALSO = (o: Record<string, string>) => new Map(Object.entries(o).flatMap(([to, from]) => from.split(',').map((x) => [x.trim(), to] as const)));
const THEME = ALSO({
  ticket: 'boarding pass,pass,booking,reservation,flight,train', receipt: 'bill,invoice,check,expense,expenses,split,recipt', note: 'sticky,sticky note,memo,checklist,notepad,notebook,to do,todo',
  page: 'calendar,calendar page,date,day', poster: 'quote,banner,headline,hero', score: 'scoreboard,scorecard,scores,stats,stat,result,results,versus,vs', postcard: 'place,post card,destination',
});
const DRAWING = ALSO({
  travel: 'airplane,aeroplane,plane,flight,train,bus,car,trip,map,suitcase,luggage', food: 'meal,restaurant,dinner,lunch,breakfast,coffee,cooking,recipe,cake,bowl', money: 'cash,coin,coins,wallet,bank,budget,finance,rupee,dollar', health: 'heart,medical,doctor,medicine,dentist',
  fitness: 'gym,run,running,sport,sports,workout,exercise,dumbbell', shopping: 'cart,bag,shop,groceries,store', weather: 'sun,rain,cloud,umbrella,snow', home: 'house,rent,move,moving', work: 'briefcase,office,business,job,meeting', people: 'friends,family,person,team,birthday,party',
  study: 'book,books,school,learning,exam,reading,education', writing: 'pen,pencil,write,essay,letter', code: 'laptop,computer,programming,software,tech', games: 'game,controller,gaming,football,cricket', sleep: 'moon,night,bed,rest', idea: 'bulb,lightbulb,light bulb,tip,creative',
  calendar: 'date,clock,time,schedule,event', files: 'document,documents,folder,file,paper', graph: 'chart,network,data', music: 'song,headphones,guitar,concert',
});
const FONT = ALSO({ editorial: 'serif,elegant,fancy,magazine', mono: 'monospace,monospaced,typewriter,code,terminal', handwritten: 'hand,handwriting,script,cursive', clean: 'sans,sans serif,default,modern,bold' });

/** One of `of`, said by its name, by another, or inside a few words ("a Boarding-Pass card"). */
function named<T extends string>(v: unknown, of: readonly T[], also: Map<string, string>): T | null {
  const s = typeof v === 'string' ? v.toLowerCase().replace(/[^\p{L}]+/gu, ' ').trim() : '';
  if (!s || s.length > 40) return null;
  const known = (x: string) => ((of as readonly string[]).includes(x) ? x : also.get(x)) as T | undefined;
  const w = s.split(' ');
  return known(s) ?? w.map((x, i) => (w[i + 1] && known(`${x} ${w[i + 1]}`)) || known(x)).find((x): x is T => !!x) ?? null;
}
export const themeOf = <T extends string>(v: unknown, of: readonly T[]) => named(v, of, THEME);
export const drawingOf = <T extends string>(v: unknown, of: readonly T[]) => named(v, of, DRAWING);
export const fontOf = <T extends string>(v: unknown, of: readonly T[]) => named(v, of, FONT);
const PATTERN = ALSO({ dots: 'dot,polka dots,polka,halftone', stripes: 'stripe,striped,lines,diagonal', checks: 'check,checked,checkered,checkerboard,gingham,plaid', grid: 'graph paper,squares', waves: 'wave,wavy,water', rays: 'ray,sunburst,sun rays,burst', confetti: 'sprinkles,party', stars: 'star,starry,sparkles' });
export const patternOf = <T extends string>(v: unknown, of: readonly T[]) => named(v, of, PATTERN);
export const paletteOf = <T extends string>(v: unknown, of: readonly T[]) => named(v, of, new Map());
