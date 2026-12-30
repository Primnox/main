/* Poured and Liquid open the calendar on the week as a wave; flat has the month alone, as before. */
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { showStyle } from '../src/app/appStyle';
import { addDays } from '../src/app/calendar/dates';
import { pillTime, shown, weekSays, weekStart, type WeekDay } from '../src/app/calendar/week';
import { CalendarView } from '../src/app/views/CalendarView';
import { api, type CalendarEvent } from '../src/lib/crs';

vi.mock('../src/app/liquid/engine', () => ({ SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => true, polish: () => true, liquid: () => ({ ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }) }));
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;

const event = (title: string, start: string, end: string, more: Partial<CalendarEvent> = {}) => ({ id: title, title, start, end, all_day: false, source: 'local', ...more }) as CalendarEvent;
const at = (day: number, n: number) => Array.from({ length: n }, (_, i) => event(`${day} no ${i + 1}`, `2026-12-${day}T1${i % 10}:00:00`, `2026-12-${day}T1${i % 10}:30:00`));
const now = new Date(2026, 11, 24, 8, 0);
const weekOf = (events: Record<number, CalendarEvent[]>, start = new Date(2026, 11, 20)): WeekDay[] => Array.from({ length: 7 }, (_, i) => ({ date: addDays(start, i), events: events[addDays(start, i).getDate()] ?? [] }));

beforeEach(() => {
  vi.useFakeTimers({ now, toFake: ['Date'] });
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width: 1100 } as DOMRect);
  vi.spyOn(api, 'settings').mockRejectedValue(new Error('no'));
});
afterEach(() => { cleanup(); act(() => showStyle('flat')); vi.restoreAllMocks(); vi.useRealTimers(); localStorage.clear(); });
const open = async (events: CalendarEvent[] | Error, style: 'flat' | 'poured' = 'poured') => {
  const asked = vi.spyOn(api, 'calendarEvents');
  if (events instanceof Error) asked.mockRejectedValue(events); else asked.mockResolvedValue({ events, google: { connected: false } });
  act(() => showStyle(style));
  await act(async () => { render(<PrimnoxFluentProvider><CalendarView /></PrimnoxFluentProvider>); });
};

it('is the month alone where things are flat', async () => {
  await open(at(24, 3), 'flat');
  expect(screen.queryByRole('tab', { name: 'Week' })).toBeNull();
  expect(screen.getByText('December 2026')).toBeInTheDocument();
});
it('shows a day of 25 by its first few and the way to the rest, and opens an event', async () => {
  await open(at(24, 25));
  expect(screen.getByRole('heading', { name: 'Today is the busiest day.' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: /^21 more on/ }));
  expect(within(screen.getByRole('complementary', { name: 'Selected day' })).getAllByText(/^24 no/)).toHaveLength(25);
  fireEvent.click(screen.getByRole('button', { name: /^24 no 1,/ }));
  expect(await screen.findByRole('dialog')).toBeInTheDocument();
});
it('is the short week in a narrow window, and does not take the page down on the way there', async () => {
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width: 300 } as DOMRect);
  const wrong = vi.spyOn(console, 'error').mockImplementation(() => undefined);
  await open(at(24, 3));
  expect(wrong.mock.calls.flat().filter((w) => /Maximum update depth/.test(String(w)))).toEqual([]);
  expect(screen.getByRole('button', { name: /today, 3 events/ })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^24 no 1,.*at$/ })).toBeNull();
});
it('remembers the month', async () => {
  await open([]);
  fireEvent.click(screen.getByRole('tab', { name: 'Month' }));
  expect(localStorage.getItem('primnox.calendarView')).toBe('month');
  expect(screen.getByText('December 2026')).toBeInTheDocument();
});
it('says nothing about a week it could not read', async () => {
  await open(new Error('It did not answer.'));
  expect(screen.getByRole('heading', { name: 'Your week' })).toBeInTheDocument();
  expect(screen.queryByText(/free|Nothing/)).toBeNull();
});
it('says only what the events say', () => {
  const say = (events: Record<number, CalendarEvent[]>, whole = true) => { const s = weekSays(weekOf(events), now.getTime(), whole); return `${s.head} ${s.rest}`.trim(); };
  expect(say({})).toBe('Nothing this week.');
  expect(say({ 24: at(24, 3), 25: at(25, 1) })).toBe('Today is the busiest day. Three things today. Saturday is free.');
  expect(say({ 24: at(24, 1) })).toBe('One thing today. The rest of the week is free.');
  expect(say({}, false)).toMatch(/^Nothing here this week\. One of your calendars/);
});
it('keeps to the calendar over midnight, a year and a change of clocks', () => {
  expect(weekStart(new Date(2027, 0, 1))).toEqual(new Date(2026, 11, 27));
  expect(weekStart(new Date(2026, 2, 31), 1)).toEqual(new Date(2026, 2, 30));
  const party = event('Party', '2026-12-31T21:00:00', '2027-01-01T01:00:00');
  expect(pillTime(party, new Date(2026, 11, 31))).toMatch(/^9:00/);
  expect(pillTime(party, new Date(2027, 0, 1))).toMatch(/^until 1:00/);
  expect(shown(at(24, 5))[1]).toBe(0);
});
