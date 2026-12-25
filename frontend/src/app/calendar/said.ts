/* "Dinner with Meera Friday 8pm" as an event: what it is, which day, from when to when. Read here, on this computer, as it
 * is typed: no model is asked, so it is there at once and works with none.
 *
 * Only what is plainly about when is taken; the rest is what the event is called. Each thing found is taken out of the
 * words, so nothing is read twice, and what it made of them is shown before it is kept (EventSaid.tsx). */
import type { Repeat } from '../../lib/crs';

export type SaidEvent = {
  title: string;
  /** Null: nothing was said about it. */
  day: Date | null;
  /** The last day, where there are several. */
  lastDay: Date | null;
  /** Minutes since midnight. */
  from: number | null;
  to: number | null;
  allDay: boolean;
  repeat: Repeat | null;
  until: Date | null;
  location: string;
  /** Minutes before. */
  remind: number | null;
  /** For Primnox to do then: "tell me the news". */
  ask: string;
};

const DAYS = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'];
const MONTHS = ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'];
const DAY = '(?:sun|mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?)(?:day)?';
const MONTH = '(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\\.?';
const NTH = '(\\d{1,2})(?:st|nd|rd|th)?';
const CLOCK = '(\\d{1,2})(?:[:.]([0-5]\\d))?\\s*(am|pm|a\\.m\\.?|p\\.m\\.?|o[’\']?clock)?';
const TO = '\\s*(?:-|–|—|to|until|till|til)\\s*';
const COUNT: Record<string, number> = { a: 1, an: 1, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, half: 0.5 };
const NUMBER = '(\\d+(?:\\.\\d+)?|an?|one|two|three|four|five|six|seven|eight|nine|ten|half(?: an?)?)';
const number = (w: string) => COUNT[w.toLowerCase().split(' ')[0]] ?? Number(w);
/** What is done in the evening, when somebody says "at 8". */
const EVENING = /\b(?:dinner|supper|drinks?|party|movie|film|concert|gig|show|date|bar|theatre|theater|play|night|evening|tonight)\b/i;
const PARTS: Record<string, number> = { morning: 9, afternoon: 15, evening: 19, night: 20 };

const dayOnly = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const plus = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const weekday = (w: string) => DAYS.findIndex((d) => d.startsWith(w.toLowerCase().slice(0, 3)));
const month = (w: string) => MONTHS.findIndex((m) => m.startsWith(w.toLowerCase().slice(0, 3)));
/** A day of a month, where there is one: none for the 31st of April. */
const dated = (y: number, m: number, d: number) => { const at = new Date(y, m, d); return at.getMonth() === m && at.getDate() === d ? at : null; };
/** Whether this computer writes the day before the month: 3/4 is the third of April or the fourth of March. */
const dayFirst = (locale?: string) => { const p = new Intl.DateTimeFormat(locale).formatToParts(new Date(2020, 10, 22)); return p.findIndex((x) => x.type === 'day') < p.findIndex((x) => x.type === 'month'); };

export function readSaid(text: string, now: Date, locale?: string): SaidEvent {
  const today = dayOnly(now);
  const out: SaidEvent = { title: '', day: null, lastDay: null, from: null, to: null, allDay: false, repeat: null, until: null, location: '', remind: null, ask: '' };
  let s = ` ${text.replace(/\s+/g, ' ').trim()} `;
  /** Takes the first of these out of the words. */
  const take = (source: string): RegExpExecArray | null => {
    const m = new RegExp(`(?<=[\\s,;(])${source}(?=[\\s,;.!?)])`, 'i').exec(s);
    if (m) s = `${s.slice(0, m.index)} ${s.slice(m.index + m[0].length)}`;
    return m;
  };

  /* ── a day, in any of the ways one is said ── */
  /** The next one of these, today included. */
  const coming = (w: string, next = false) => { const on = weekday(w); return next ? plus(today, 7 - today.getDay() + on) : plus(today, (on - today.getDay() + 7) % 7); };
  const inYear = (m: number, d: number, y?: string) => {
    if (y) return dated(y.length === 2 ? 2000 + Number(y) : Number(y), m, d);
    const this_ = dated(now.getFullYear(), m, d);
    return this_ && this_ < today ? dated(now.getFullYear() + 1, m, d) : this_ ?? dated(now.getFullYear() + 1, m, d);
  };
  const YEAR = '(?:,?\\s+(20\\d\\d))?';
  /** A day there isn't, the 31st of April, is left in the words it was said in. */
  const aDay = (lead: string): Date | null => {
    const was = s;
    const on = findDay(lead);
    if (!on) s = was;
    return on;
  };
  const findDay = (lead: string): Date | null => {
    let m = take(`${lead}(\\d{4})-(\\d{1,2})-(\\d{1,2})`);
    if (m) return dated(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    if ((m = take(`${lead}(?:the )?${NTH}(?: of)? (${MONTH})${YEAR}`))) return inYear(month(m[2]), Number(m[1]), m[3]);
    if ((m = take(`${lead}(${MONTH}) (?:the )?${NTH}${YEAR}`))) return inYear(month(m[1]), Number(m[2]), m[3]);
    if ((m = take(`${lead}(\\d{1,2})/(\\d{1,2})(?:/(\\d{4}|\\d{2}))?`))) {
      const [a, b] = [Number(m[1]), Number(m[2])];
      const first = a > 12 || (b <= 12 && dayFirst(locale));
      return inYear((first ? b : a) - 1, first ? a : b, m[3]);
    }
    if (take(`${lead}(?:the )?day after tomorrow`)) return plus(today, 2);
    if (take(`${lead}(?:today)`)) return today;
    if (take(`${lead}(?:tomorrow|tomorow|tommorow|tommorrow|tmrw|tmr)`)) return plus(today, 1);
    if ((m = take(`${lead}((?:sun|mon|tues|wednes|thurs|fri|satur)day) week`))) return plus(coming(m[1]), 7);
    if ((m = take(`${lead}(next |this |coming )(${DAY})`))) return coming(m[2], /next/i.test(m[1]));
    // Shortened, only where it can't be another word: "sat" and "sun" are.
    if ((m = take(`${lead}((?:sun|mon|tues|wednes|thurs|fri|satur)day)s?`))) return coming(m[1]);
    if ((m = lead ? take(`${lead}(${DAY})`) : take(`(${DAY})(?=\\s*(?:$|,|at\\b|from\\b|\\d|noon|morning|afternoon|evening|night))`))) return coming(m[1]);
    return null;
  };

  /* ── to begin with, who it is for ── */
  const told = /^\s*(?:please\s+)?(?:remind me|reminder)(?:\s*:)?\s+(?:to\s+|about\s+|of\s+)?(?!\d|an?\b.*\bbefore\b)/i.exec(s);
  if (told) s = ` ${s.slice(told[0].length)}`;
  const early = take(`(?:and |, ?)?(?:remind(?: me)?|reminder|alert(?: me)?) ${NUMBER} ?(min(?:ute)?s?|h(?:ou)?rs?|days?|weeks?)(?: (?:before|earlier|ahead))?`);
  if (early) out.remind = Math.round(number(early[1]) * (/^m/i.test(early[2]) ? 1 : /^h/i.test(early[2]) ? 60 : /^d/i.test(early[2]) ? 1440 : 10080));

  /* ── again and again ── */
  let part: string | null = null;
  let m = take(`(?:every (?:other|second) (${DAY})|(?:every (?:two|2) weeks|every (?:other|second) week|fortnightly)(?: on (${DAY})s?)?)`);
  if (m) { out.repeat = 'fortnightly'; if (m[1] || m[2]) out.day = coming(m[1] || m[2]); }
  else if ((m = take(`(?:every|each) (${DAY})s?`))) { out.repeat = 'weekly'; out.day = coming(m[1]); }
  else if (take('(?:(?:every|each) (?:weekday|week day|working day)|(?:on )?weekdays)')) out.repeat = 'weekdays';
  else if ((m = take('(?:every|each) (day|morning|afternoon|evening|night|week|month|year)'))) {
    const each = m[1].toLowerCase();
    out.repeat = each === 'week' ? 'weekly' : each === 'month' ? 'monthly' : each === 'year' ? 'yearly' : 'daily';
    if (each in PARTS) part = each;
  } else if ((m = take('(daily|weekly|monthly|yearly|annually)'))) out.repeat = /ann|year/i.test(m[1]) ? 'yearly' : (m[1].toLowerCase() as Repeat);
  if (out.repeat) out.until = aDay('(?:until|till|til) ');

  /* ── how long ── */
  let mins = 0;
  let days = 0;
  if ((m = take(`for ${NUMBER} ?(min(?:ute)?s?|h(?:ou)?rs?|h|days?)(?: and (?:a half|${NUMBER} ?min(?:ute)?s?))?`)) || (m = take('for (\\d+)(h) ?(\\d+)m?'))) {
    if (/^d/i.test(m[2])) days = Math.max(1, Math.round(number(m[1])));
    else mins = Math.round(number(m[1]) * (/^m/i.test(m[2]) ? 1 : 60)) + (m[3] ? number(m[3]) : / a half$/i.test(m[0]) ? 30 : 0);
  }

  /* ── which day ── */
  const soon = take(`in ${NUMBER} ?(min(?:ute)?s?|h(?:ou)?rs?)`);
  if (soon) {
    const at = new Date(now.getTime() + number(soon[1]) * (/^m/i.test(soon[2]) ? 6e4 : 36e5));
    out.day = dayOnly(at);
    out.from = Math.ceil((at.getHours() * 60 + at.getMinutes()) / 5) * 5;
  } else if ((m = take(`(?:from )?(?:the )?${NTH}${TO}${NTH}(?: of)? (${MONTH})${YEAR}`))) {
    out.day = inYear(month(m[3]), Number(m[1]), m[4]);
    out.lastDay = inYear(month(m[3]), Number(m[2]), m[4]);
  } else if ((m = take(`(?:from )?(${MONTH}) ${NTH}${TO}${NTH}${YEAR}`))) {
    out.day = inYear(month(m[1]), Number(m[2]), m[4]);
    out.lastDay = inYear(month(m[1]), Number(m[3]), m[4]);
  } else if ((m = take(`(?:from )?(${DAY})${TO}(${DAY})`))) {
    out.day = coming(m[1]);
    out.lastDay = plus(out.day, (weekday(m[2]) - weekday(m[1]) + 7) % 7 || 7);
  } else if ((m = take(`in ${NUMBER} ?(day|week|month)s?`))) {
    const n = Math.round(number(m[1])) || 1;
    out.day = /^m/i.test(m[2]) ? new Date(today.getFullYear(), today.getMonth() + n, today.getDate()) : plus(today, n * (/^w/i.test(m[2]) ? 7 : 1));
  } else if ((m = take(`(?:a )?week on (${DAY})`))) out.day = plus(coming(m[1]), 7);
  else if (take('next week')) out.day = plus(today, 7);
  else if (take('(?:this |at the |on the )?weekend')) { out.day = coming('sat'); out.lastDay = plus(out.day, 1); }
  else {
    const on = aDay('(?:on|from|by) ') ?? aDay('');
    if (on) {
      out.day = on;
      const last = aDay('(?:to|until|till|til|-|–) ');
      if (last && last > on) out.lastDay = last;
    }
  }
  if (out.lastDay && out.day && out.lastDay < out.day) out.lastDay = null;
  if (days && !out.lastDay) { out.day ??= today; if (days > 1) out.lastDay = plus(out.day, days - 1); out.allDay = true; }

  /* ── and when ── */
  if ((m = take('(tonight)'))) { out.day ??= today; part = 'night'; }
  else if ((m = take('(?:in the |this |at )?(morning|afternoon|evening|night)'))) { if (/this/i.test(m[0])) out.day ??= today; part = m[1].toLowerCase(); }
  const late = part === 'evening' || part === 'night' || part === 'afternoon';
  type Said = { h: number; m: number; half: 'am' | 'pm' | null };
  const clock = (h: string, mm?: string, half?: string): Said | null => {
    const [a, b] = [Number(h), Number(mm ?? 0)];
    const is = half && /^[ap]/i.test(half) ? (half[0].toLowerCase() === 'a' ? 'am' : 'pm') : null;
    // 06:40 is written on a clock of twenty-four hours.
    return a > 24 || (is && (a > 12 || !a)) ? null : { h: a, m: b, half: is ?? (h.length === 2 && h[0] === '0' ? 'am' : null) };
  };
  /** Of a clock with no morning or afternoon: 1 to 7 are after noon, and what is done in the evening is in the evening. */
  const minutes = ({ h, m: mm, half }: Said, like?: 'am' | 'pm' | null): number => {
    const as = half ?? like ?? (h > 12 || !h ? null : part === 'morning' ? 'am' : late || h < 8 || h === 12 || (h < 12 && EVENING.test(s)) ? 'pm' : 'am');
    return ((as === 'pm' && h < 12 ? h + 12 : as === 'am' && h === 12 ? 0 : h) % 24) * 60 + mm;
  };
  const range = new RegExp(`(?<=[\\s,;(])(from |at |between |@ ?)?${CLOCK}(?:${TO}|\\s+and\\s+)${CLOCK}(?=[\\s,;.!?)])`, 'i').exec(s);
  // "5 to 6 people" is not a time: one of them has to say it is.
  if (out.from === null && range && (range[1] || range[4] || range[7] || range[3] || range[6]) && !(!range[4] && !range[7] && /\band\b/i.test(range[0]) && !/between/i.test(range[1] ?? ''))) {
    const [a, b] = [clock(range[2], range[3], range[4]), clock(range[5], range[6], range[7])];
    if (a && b) {
      s = `${s.slice(0, range.index)} ${s.slice(range.index + range[0].length)}`;
      out.to = minutes(b, a.half && !b.half ? (b.h % 12 < a.h % 12 && a.half === 'am' ? 'pm' : a.half) : null);
      // "9 to 5pm" starts in the morning, "5 to 6pm" doesn't.
      out.from = minutes(a, b.half && !a.half ? (b.half === 'pm' && a.h % 12 > b.h % 12 ? 'am' : b.half) : null);
      if (!a.half && !b.half && out.to <= out.from && out.to + 720 < 1440) out.to += 720;
    }
  }
  if (out.from === null) {
    const one = take(`(?:at |by |from |@ ?)?(?:(noon|midday|midnight)|(\\d{1,2})(?:[:.]([0-5]\\d))? ?(am|pm|a\\.m\\.?|p\\.m\\.?|o[’']?clock)|((?:[01]?\\d|2[0-3])):([0-5]\\d))`) ?? take('(?:at|@|from|by) ()()()()(?:(\\d{1,2})(?:[:.]([0-5]\\d))?)(?! ?(?:people|persons?|guests|%|km|kg|rs|₹|\\$|€))');
    if (one) {
      const at = one[1] ? null : clock(one[2] || one[5], one[3] || one[6], one[4]);
      if (one[1]) out.from = /mid(?:night)/i.test(one[1]) ? 0 : 720;
      else if (at) out.from = minutes(at);
      // "At 9", said at ten in the morning, is tonight.
      if (at && !at.half && at.h < 12 && !out.day && !part && !out.repeat && out.from !== null && out.from < 720 && out.from <= now.getHours() * 60 + now.getMinutes() && out.from + 720 > now.getHours() * 60 + now.getMinutes()) out.from += 720;
    } else if (part && !out.lastDay) out.from = PARTS[part] * 60;
  }
  if (take('all[- ]day')) { out.allDay = true; out.from = out.to = null; }
  if (out.from !== null) {
    out.allDay = false;
    if (mins) out.to = out.from + mins;
    // Said without a day, it is the next time the clock says so; and one that comes again doesn't begin in the past.
    const over = out.from <= now.getHours() * 60 + now.getMinutes();
    if (!out.day) out.day = over ? plus(today, 1) : today;
    else if (over && out.repeat && +out.day === +today) out.day = plus(today, out.repeat === 'fortnightly' ? 14 : out.repeat === 'weekly' ? 7 : 1);
    while (out.repeat === 'weekdays' && out.day.getDay() % 6 === 0) out.day = plus(out.day, 1);
  } else if (out.day || out.lastDay) out.allDay = true;

  /* ── where ── */
  const place = /\s@\s?([^,;]+?)\s*$/.exec(s) ?? /(?<!\b(?:[Ll]ook|[Ll]ooking|[Ll]augh|[Aa]im|[Ss]hout|[Ss]tare|[Gg]ood|[Bb]ad|[Gg]reat|[Bb]etter|[Nn]ot))\sat\s((?:the\s)?(?:home|office|gym|school|shop|station|airport|hospital|church|temple|beach|park|\p{Lu}[^,;]{0,40}?))\s*$/u.exec(s);
  if (place) { out.location = place[1].trim(); s = `${s.slice(0, place.index)} `; }

  /* ── what is left is what it is ── */
  s = s.replace(/\s+/g, ' ').replace(/\s+([,;.!?])/g, '$1').trim();
  for (let was = ''; was !== s;) { was = s; s = s.replace(/^(?:on|at|from|by|,|;|-|–|and)\s+/i, '').replace(/[\s,;:–-]+$/, '').replace(/\s+(?:on|at|from|by|until|till|and|the|in|starting)$/i, '').trim(); }
  const doing = /^(?:primnox,?\s+)?((?:tell|give|write|send|show|find|read|get|make) me\s+(.+)|(?:summari[sz]e|research|look up)\s+(.+))$/i.exec(s);
  if (doing && !told) {
    out.ask = doing[1][0].toUpperCase() + doing[1].slice(1);
    s = doing[2] ?? doing[1];
  }
  // It comes again every year, and nobody says so.
  if (!out.repeat && out.day && out.allDay && !out.lastDay && /\b(?:birthday|bday|anniversary)\b/i.test(s)) out.repeat = 'yearly';
  out.title = s ? s[0].toUpperCase() + s.slice(1) : '';
  return out;
}
