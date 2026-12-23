/* A month cell is about 85px wide at the size the app opens. With the time first, an event said "10:30 PM D…". */
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { CalendarView, soon } from '../src/app/views/CalendarView';
import { api, type CalendarEvent } from '../src/lib/crs';

const event = (title: string, start: string, end: string, more: Partial<CalendarEvent> = {}) =>
  ({ id: title, title, start, end, all_day: false, source: 'primnox', ...more }) as CalendarEvent;

beforeEach(() => {
  vi.useFakeTimers({ now: new Date(2026, 11, 23, 15, 50), toFake: ['Date'] });
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width: 1100 } as DOMRect);
  vi.spyOn(api, 'calendarEvents').mockResolvedValue({
    events: [event('Supplier', '2026-12-23T11:00:00', '2026-12-23T12:00:00'), event('Dentist', '2026-12-23T16:30:00', '2026-12-23T17:00:00', { location: 'MG Road' }), event('Dinner with Meera', '2026-12-23T20:00:00', '2026-12-23T22:00:00')],
    google: { connected: false },
  });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers(); });

it('names an event in the month, and puts its time apart, where there is room for it', async () => {
  render(<PrimnoxFluentProvider><CalendarView /></PrimnoxFluentProvider>);
  const chip = (await screen.findAllByTitle(/^Dentist · /))[0];
  const time = chip.querySelector('span')!;
  expect(getComputedStyle(time).display).toBe('none');
  expect(chip.textContent!.replace(time.textContent!, '')).toBe('Dentist');
});

it('shows today’s next thing first of all, with how far off it is, and what is over as done', async () => {
  render(<PrimnoxFluentProvider><CalendarView /></PrimnoxFluentProvider>);
  const day = within(screen.getByRole('complementary', { name: 'Selected day' }));
  const next = await day.findByRole('button', { name: /Dentist/ });
  expect(next.textContent).toMatch(/In 40 minutes · Until 5:00/);
  expect(next.textContent).toContain('MG Road');
  expect(day.getByRole('button', { name: /Supplier/ }).textContent).toContain('Done');
  expect(day.getByRole('button', { name: /Dinner with Meera/ }).textContent).not.toMatch(/In \d|Primnox/);
});

it('says how far off in words', () => {
  const m = 60_000;
  expect([soon(0, 0), soon(m, 0), soon(40 * m, 0), soon(60 * m, 0), soon(150 * m, 0)]).toEqual(['Now', 'In 1 minute', 'In 40 minutes', 'In 1 hour', 'In 2 hr 30 min']);
});
