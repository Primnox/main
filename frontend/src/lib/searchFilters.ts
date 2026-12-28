/* The filters typed into Search, as Discord has them: `from:me in:"Trip to Hampi" has:link after:2026-12-01 train`.
   Read here, once, for the desktop and the web: which day "yesterday" is, and which chat is called what, only the
   screen knows. What is asked of the service is plain (GET /search/messages, backend chat/find.py). */

export type FilterKey = 'from' | 'in' | 'has' | 'before' | 'after' | 'during' | 'pinned';
export const HAS = ['file', 'image', 'link', 'code', 'artifact'] as const;
export type Has = (typeof HAS)[number];
export type Kind = 'chats' | 'code';

/** `title`s are what `in:` can name. */
export type Place = { id: string; title: string; folder?: string };

export type Asked = {
  /** What is left when the filters are taken out: the words to look for. */
  words: string;
  from?: 'me' | 'primnox';
  kinds: Kind[];
  /** Ids of the chats and sessions named; null when none was. Empty: a name nothing has. */
  places: string[] | null;
  has: Has[];
  after?: number;
  before?: number;
  pinned: boolean;
  /** Any filter that is understood. */
  filtered: boolean;
  /** A filter whose value says nothing: "before:soon". */
  unclear: { key: FilterKey; value: string }[];
  /** The filter being typed at the end of the line, for what can come after it. */
  typing: { key: FilterKey; value: string; at: number } | null;
};

const KEYS: Record<string, FilterKey> = {
  from: 'from', in: 'in', has: 'has', before: 'before', until: 'before', after: 'after', since: 'after', during: 'during', on: 'during', pinned: 'pinned',
};
// At the start of a word only: "https://" and "note:this" are words.
const TOKEN = /(^|\s)(from|in|has|before|until|after|since|during|on|pinned):(?:"([^"]*)"?|(\S*))/gi;
const ME = /^(me|you|myself|i)$/i;
const PRIMNOX = /^(primnox|ai|assistant|bot)$/i;
const HAS_WORDS: Record<string, Has> = {
  file: 'file', files: 'file', attachment: 'file', image: 'image', images: 'image', picture: 'image', photo: 'image', screenshot: 'image',
  link: 'link', links: 'link', url: 'link', code: 'code', artifact: 'artifact', artifacts: 'artifact', page: 'artifact',
};
const KINDS: Record<string, Kind> = { chat: 'chats', chats: 'chats', code: 'code', session: 'code', sessions: 'code' };
const MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];

const day = (y: number, m: number, d: number) => new Date(y, m, d).getTime();
const real = (y: number, m: number, d: number) => m >= 0 && m < 12 && new Date(y, m, d).getDate() === d && new Date(y, m, d).getMonth() === m;

/** The stretch of time a word stands for, from its first moment to the first one after it. */
export function span(value: string, now = new Date()): [number, number] | null {
  const v = value.trim().toLowerCase().replace(/[\s_/.-]+/g, '-');
  const [y, m, d] = [now.getFullYear(), now.getMonth(), now.getDate()];
  if (v === 'today') return [day(y, m, d), day(y, m, d + 1)];
  if (v === 'yesterday') return [day(y, m, d - 1), day(y, m, d)];
  // A week begins on Monday, as the calendar here has it.
  const monday = d - ((now.getDay() + 6) % 7);
  if (v === 'week' || v === 'this-week') return [day(y, m, monday), day(y, m, monday + 7)];
  if (v === 'last-week') return [day(y, m, monday - 7), day(y, m, monday)];
  if (v === 'month' || v === 'this-month') return [day(y, m, 1), day(y, m + 1, 1)];
  if (v === 'last-month') return [day(y, m - 1, 1), day(y, m, 1)];
  if (v === 'year' || v === 'this-year') return [day(y, 0, 1), day(y + 1, 0, 1)];
  if (v === 'last-year') return [day(y - 1, 0, 1), day(y, 0, 1)];
  let at = /^(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?$/.exec(v);
  if (at) {
    const [yy, mm, dd] = [Number(at[1]), at[2] ? Number(at[2]) - 1 : undefined, at[3] ? Number(at[3]) : undefined];
    if (mm === undefined) return [day(yy, 0, 1), day(yy + 1, 0, 1)];
    if (!real(yy, mm, dd ?? 1)) return null;
    return dd === undefined ? [day(yy, mm, 1), day(yy, mm + 1, 1)] : [day(yy, mm, dd), day(yy, mm, dd + 1)];
  }
  // "dec", "december-2026", "24-dec", "dec-24-2026". Without a year, the last one there was.
  at = /^(?:(\d{1,2})-)?([a-z]{3,9})(?:-(\d{1,2}))?(?:-(\d{4}))?$/.exec(v);
  const month = at ? MONTHS.indexOf(at[2]!.slice(0, 3)) : -1;
  if (at && month >= 0 && 'january february march april may june july august september october november december'.split(' ')[month]!.startsWith(at[2]!)) {
    const dd = at[1] ?? at[3];
    const yy = at[4] ? Number(at[4]) : day(y, month, dd ? Number(dd) : 1) > now.getTime() ? y - 1 : y;
    if (dd === undefined) return [day(yy, month, 1), day(yy, month + 1, 1)];
    return real(yy, month, Number(dd)) ? [day(yy, month, Number(dd)), day(yy, month, Number(dd) + 1)] : null;
  }
  return null;
}

const folderName = (p: Place) => p.folder?.split(/[\\/]/).filter(Boolean).pop() ?? '';

/** The chats and sessions `in:` means by a name: the one called exactly that, else each that has it in its name. */
export function named(value: string, places: Place[]): string[] {
  const v = value.trim().toLowerCase();
  if (!v) return [];
  const exact = places.filter((p) => p.title.toLowerCase() === v || folderName(p).toLowerCase() === v);
  return (exact.length ? exact : places.filter((p) => p.title.toLowerCase().includes(v) || folderName(p).toLowerCase().includes(v))).map((p) => p.id);
}

export function parseSearch(line: string, places: Place[] = [], now = new Date()): Asked {
  const text = line.replace(/[\u201c\u201d]/g, '"');
  const out: Asked = { words: '', kinds: [], places: null, has: [], pinned: false, filtered: false, unclear: [], typing: null };
  const narrow = (from?: number, to?: number) => {
    if (from !== undefined) out.after = Math.max(out.after ?? from, from);
    if (to !== undefined) out.before = Math.min(out.before ?? to, to);
  };
  out.words = text
    .replace(TOKEN, (whole, gap: string, name: string, quoted: string | undefined, bare: string | undefined, at: number) => {
      const key = KEYS[name.toLowerCase()]!;
      const value = (quoted ?? bare ?? '').trim();
      const ends = at + whole.length === text.length && !(quoted !== undefined && whole.endsWith('"') && quoted !== '');
      if (ends) out.typing = { key, value, at: at + gap.length };
      if (!value) return gap;
      let clear = true;
      if (key === 'from') {
        if (ME.test(value)) out.from = 'me';
        else if (PRIMNOX.test(value)) out.from = 'primnox';
        else clear = false;
      } else if (key === 'has') {
        const what = HAS_WORDS[value.toLowerCase()];
        if (what) out.has.push(...(out.has.includes(what) ? [] : [what]));
        else clear = false;
      } else if (key === 'pinned') {
        if (/^(true|yes)$/i.test(value)) out.pinned = true;
        else clear = false;
      } else if (key === 'in') {
        const kind = KINDS[value.toLowerCase()];
        if (kind) out.kinds.push(...(out.kinds.includes(kind) ? [] : [kind]));
        else out.places = [...new Set([...(out.places ?? []), ...named(value, places)])];
      } else {
        const when = span(value, now);
        if (!when) clear = false;
        // As Discord has it: before a day is until it begins, after it is once it is over.
        else if (key === 'before') narrow(undefined, when[0]);
        else if (key === 'after') narrow(when[1]);
        else narrow(...when);
      }
      if (clear) out.filtered = true;
      else out.unclear.push({ key, value });
      return gap;
    })
    .replace(/\s+/g, ' ')
    .trim();
  return out;
}

/** A value as it goes in the line: in quotes where it has a space. */
export const quoted = (value: string) => (/\s/.test(value) ? `"${value.replace(/"/g, '')}"` : value);

/** The line with `key:value` in place of the filter being typed at its end, or added to it. */
export function withFilter(line: string, key: FilterKey, value?: string): string {
  const { typing } = parseSearch(line);
  const head = (typing ? line.slice(0, typing.at) : line).replace(/\s+$/, '');
  return `${head ? `${head} ` : ''}${key}:${value === undefined ? '' : `${quoted(value)} `}`;
}
