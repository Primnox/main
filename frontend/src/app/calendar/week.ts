/* A week worked out from what is in the calendar: which seven days, how many pills a day shows, what is written on each,
 * and what is said over them. Only what the events say: a day is "free" when nothing is on it, and nobody is told so while
 * one of their calendars couldn't be read. Drawn by WeekWave.tsx. */
import type { CalendarEvent } from '../../lib/crs';
import { DAY_MS, addDays, dateKey, parseWhen, soon, span, startOfDay, timeFmt, weekdayFmt } from './dates';

/** The month starts its rows on a Sunday, so the week does. */
export const FIRST_DAY = 0;
export const weekStart = (day: Date, first = FIRST_DAY) => addDays(day, -((day.getDay() - first + 7) % 7));
/** By the calendar and not by the clock: a week in which the clocks change is an hour short, or long. */
export const weeksBetween = (from: Date, to: Date) => Math.round((weekStart(to).getTime() - weekStart(from).getTime()) / (7 * DAY_MS));

/* Older than the type list this project is built with, and in every window the app opens in. */
const rangeFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' });
/** "Dec 20 – 26, 2026", and with both years where it crosses from one to the next. */
export const weekLabel = (start: Date) => (rangeFmt as Intl.DateTimeFormat & { formatRange: (a: Date, b: Date) => string }).formatRange(start, addDays(start, 6));

const LINES = 5;
/** What a day has room for: all of it up to five, and past that the first four and a line for the rest. */
export const shown = (events: CalendarEvent[]): [CalendarEvent[], number] =>
  events.length <= LINES ? [events, 0] : [events.slice(0, LINES - 1), events.length - LINES + 1];

/** The time on a pill, on this day of it: when it begins, or for what began on an earlier day when it ends. Nothing
 *  for a day it takes up whole. */
export function pillTime(e: CalendarEvent, day: Date): string {
  if (e.all_day) return '';
  const [start, end] = span(e);
  if (start >= day.getTime()) return timeFmt.format(start);
  return end < addDays(day, 1).getTime() ? `until ${timeFmt.format(end)}` : '';
}
/** Of one that is on several days, which of them this is. */
export function dayOf(e: CalendarEvent, day: Date): string {
  const [start, end] = span(e);
  const from = startOfDay(new Date(start));
  const last = startOfDay(new Date(end - 1));
  if (!e.all_day || dateKey(from) === dateKey(last)) return '';
  const days = (a: Date, b: Date) => Math.round((b.getTime() - a.getTime()) / DAY_MS) + 1;
  return `day ${days(from, day)} of ${days(from, last)}`;
}

const NUMBERS = ['Nothing', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve'];
const many = (n: number) => NUMBERS[n] ?? String(n);
const things = (n: number) => (n === 0 ? 'Nothing' : `${many(n)} ${n === 1 ? 'thing' : 'things'}`);
const list = (names: string[]) => (names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`);

export type Said = { /** How soon, over the name of what is next. */ over?: string; head: string; rest: string };
export type WeekDay = { date: Date; events: CalendarEvent[] };
/** This many on the fullest day before anybody calls it the big one. */
const BIG = 3;
const SOON = 60 * 60_000;

export function weekSays(week: WeekDay[], now: number, whole = true): Said {
  const today = startOfDay(new Date(now));
  const at = week.findIndex((d) => dateKey(d.date) === dateKey(today));
  const counts = week.map((d) => d.events.length);
  const total = new Set(week.flatMap((d) => d.events.map((e) => e.id))).size;
  const off = weeksBetween(today, week[0].date);
  const when = off === 0 ? 'this week' : off === 1 ? 'next week' : off === -1 ? 'last week' : 'that week';
  const name = (i: number) => (at >= 0 && i === at + 1 ? 'Tomorrow' : weekdayFmt.format(week[i].date));

  const most = Math.max(...counts);
  const big = whole && most >= BIG && counts.filter((n) => n === most).length === 1 ? counts.indexOf(most) : -1;

  const free = (): string => {
    if (!whole) return 'One of your calendars couldn’t be read, so there may be more.';
    if (off < 0) return '';
    const ahead = counts.map((_, i) => i).filter((i) => i > at);
    const none = ahead.filter((i) => counts[i] === 0);
    if (!none.length) return '';
    if (at >= 0 && none.length === ahead.length) return none.length === 1 ? `${name(none[0])} is free.` : 'The rest of the week is free.';
    if (none.length > 3) return `${many(none.length)} ${at >= 0 ? 'other days' : 'days'} are free.`;
    return `${list(none.map(name))} ${none.length === 1 ? 'is' : 'are'} free.`;
  };
  const say = (head: string, ...rest: string[]): Said => ({ head, rest: rest.filter(Boolean).join(' ') });

  if (total === 0) return whole ? say(`Nothing ${when}.`) : say(`Nothing here ${when}.`, free());
  if (at < 0) {
    const all = `${things(total)} ${when}.`;
    return big < 0 ? say(all, free()) : say(`${name(big)} ${off < 0 ? 'was' : 'is'} the busiest day.`, all, free());
  }

  const mine = week[at].events;
  const done = mine.length > 0 && mine.every((e) => span(e)[1] <= now);
  const todays = mine.length === 0 && !whole ? 'Nothing here today.' : `${things(mine.length)} today${done ? ', all done' : ''}.`;
  const next = mine.filter((e) => !e.all_day && span(e)[0] > now && span(e)[0] - now <= SOON && dateKey(parseWhen(e.start)) === dateKey(today))[0];
  if (next) return { over: soon(span(next)[0], now), ...say(next.title, todays, free()) };
  if (big === at && !done) return say('Today is the busiest day.', todays, free());
  return say(todays, big > at ? `${name(big)} is the busiest day, with ${many(counts[big]).toLowerCase()} things.` : '', free());
}
