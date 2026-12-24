/* Days and times as the calendar has them: the month and the day (views/CalendarView.tsx) and the week (WeekWave.tsx). */
import type { CalendarEvent } from '../../lib/crs';

export const DAY_MS = 86_400_000;
const pad = (n: number) => String(n).padStart(2, '0');
export const dateKey = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const timeKey = (d: Date) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
export const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
export const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

/** A date-only string is a local calendar day, not UTC midnight. */
export function parseWhen(value: string): Date {
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    const [y, m, d] = value.split('-').map(Number);
    return new Date(y, m - 1, d);
  }
  return new Date(value);
}

/** [start, end) in real time — an all-day event runs to the midnight after its last day. */
export function span(e: CalendarEvent): [number, number] {
  const start = parseWhen(e.start).getTime();
  const end = e.all_day ? addDays(parseWhen(e.end), 1).getTime() : parseWhen(e.end).getTime();
  return [start, Math.max(end, start + 1)];
}

export const timeFmt = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });
export const dayFmt = new Intl.DateTimeFormat(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
export const weekdayFmt = new Intl.DateTimeFormat(undefined, { weekday: 'long' });
export const monthDayFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'long' });
export const shortDayFmt = new Intl.DateTimeFormat(undefined, { weekday: 'short', day: 'numeric', month: 'short' });

export function describeWhen(e: CalendarEvent): string {
  const start = parseWhen(e.start);
  const end = parseWhen(e.end);
  if (e.all_day) {
    return dateKey(start) === dateKey(end) ? 'All day' : `${shortDayFmt.format(start)} – ${shortDayFmt.format(end)}`;
  }
  return dateKey(start) === dateKey(end)
    ? `${timeFmt.format(start)} – ${timeFmt.format(end)}`
    : `${shortDayFmt.format(start)} ${timeFmt.format(start)} – ${shortDayFmt.format(end)} ${timeFmt.format(end)}`;
}

/** How far off it is, in words: "In 40 minutes", "In 2 hr 30 min", "Now". */
export function soon(start: number, now: number): string {
  const mins = Math.ceil((start - now) / 60_000);
  if (mins <= 0) return 'Now';
  if (mins < 60) return `In ${mins} ${mins === 1 ? 'minute' : 'minutes'}`;
  const hours = Math.floor(mins / 60);
  const rest = mins % 60;
  return rest < 5 ? `In ${hours} ${hours === 1 ? 'hour' : 'hours'}` : `In ${hours} hr ${rest} min`;
}
