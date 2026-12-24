/* When a thing to do has to be done by: read out of what is typed ("Book the van tomorrow 5pm"), and said in a few words
 * beside it. The reading is the calendar's (calendar/said.ts), kept to what a to-do can have: a day, and a time. */
import type { Todo } from '../../lib/crs';
import { dateKey } from '../calendar/dates';
import { readSaid } from '../calendar/said';

export type Put = { text: string; /** "2026-12-25T17:00", or a day alone. */ due?: string };

const pad = (n: number) => String(n).padStart(2, '0');

/** A line of the box as one thing to do. What comes again, lasts for days or is for Primnox to do is the calendar's, and
 *  its words are left as they are: taken apart here, "every Tuesday" would be gone without a trace. */
export function readDue(line: string, now: Date): Put {
  const text = line.replace(/^\s*(?:[-*•]\s+|\d+[.)]\s+)?(?:\[[ xX]?\]\s*)?/, '').trim();
  const it = readSaid(text, now);
  if (!it.day || !it.title || it.repeat || it.lastDay || it.ask || it.to !== null) return { text };
  const day = dateKey(it.day);
  return { text: `${it.title}${it.location ? ` at ${it.location}` : ''}`, due: it.from === null ? day : `${day}T${pad(Math.floor(it.from / 60) % 24)}:${pad(it.from % 60)}` };
}

const clock = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });
const weekday = new Intl.DateTimeFormat(undefined, { weekday: 'long' });
const date = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
const midnight = (t: number) => new Date(t).setHours(0, 0, 0, 0);

export const isLate = (t: Pick<Todo, 'due' | 'all_day'>, now: number) => !!t.due && (t.all_day ? midnight(now) > t.due : now >= t.due);
/** "Today, 5:00 PM", "Friday", "Jan 3"; "Was due yesterday" once it is late. */
export function dueSaid(t: Pick<Todo, 'due' | 'all_day'>, now: number): string {
  if (!t.due) return '';
  const days = Math.round((midnight(t.due) - midnight(now)) / 86_400_000);
  const day = days === 0 ? 'today' : days === 1 ? 'tomorrow' : days === -1 ? 'yesterday' : days > 1 && days < 7 ? weekday.format(t.due) : date.format(t.due);
  const said = `${day}${t.all_day ? '' : `, ${clock.format(t.due)}`}`;
  return isLate(t, now) ? `Was due ${said}` : said[0].toUpperCase() + said.slice(1);
}

/** What has a time first, by its time; the rest as they were put down. The service gives them in this order too. */
export const byDue = (a: Todo, b: Todo) => (a.due ?? Infinity) - (b.due ?? Infinity) || a.id - b.id;
