/* A new event is one line, and what was understood is shown before it is kept (app/calendar/EventSaid.tsx). */
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { CalendarView } from '../src/app/views/CalendarView';
import { api } from '../src/lib/crs';

beforeEach(() => {
  vi.useFakeTimers({ now: new Date(2026, 11, 24, 10, 30), toFake: ['Date'] });
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width: 1100 } as DOMRect);
  vi.spyOn(api, 'calendarEvents').mockResolvedValue({ events: [], google: { connected: false } } as never);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers(); });
const open = async () => {
  const kept = vi.spyOn(api, 'createEvent').mockResolvedValue({} as never);
  await act(async () => { render(<PrimnoxFluentProvider><CalendarView /></PrimnoxFluentProvider>); });
  fireEvent.click(screen.getByRole('button', { name: 'New event' }));
  await screen.findByRole('dialog');
  return kept;
};
const line = () => screen.getByRole('textbox', { name: 'What and when' });
const say = (value: string) => fireEvent.change(line(), { target: { value } });
const seen = () => screen.getByRole('dialog').querySelector('.pnx-event-seen')!.textContent;

it('is kept from one line and Enter, with nothing else asked', async () => {
  const kept = await open();
  expect(screen.queryByLabelText('Starts')).toBeNull();
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
  say('Dinner at Ritz Friday 8pm');
  expect(seen()).toMatch(/^DinnerFriday, December 25, 8:00\sPM – 9:00\sPMRitzReminder: 10 minutes before$/);
  fireEvent.keyDown(line(), { key: 'Enter' });
  await waitFor(() => expect(kept).toHaveBeenCalledWith(expect.objectContaining({ title: 'Dinner', location: 'Ritz', start: '2026-12-25T20:00', end: '2026-12-25T21:00', all_day: false, remind_minutes: 10, repeat: 'never', ask: '' })));
});

it('makes up no time: without one it is on that day', async () => {
  const kept = await open();
  say('Rent due 1 January');
  expect(seen()).toMatch(/^Rent dueFriday, January 1, all day/);
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(kept).toHaveBeenCalledWith(expect.objectContaining({ all_day: true, start: '2027-01-01', end: '2027-01-01', remind_minutes: 0 })));
});

it('ends the day after when it goes past midnight', async () => {
  const kept = await open();
  say('Party 31 December 9pm to 1am');
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(kept).toHaveBeenCalledWith(expect.objectContaining({ start: '2026-12-31T21:00', end: '2027-01-01T01:00' })));
});

it('has Primnox do it when that is what was said, and reminds of nothing', async () => {
  const kept = await open();
  say('Tell me the news every morning at 8');
  expect(seen()).toMatch(/^The newsFriday, December 25, 8:00\sAMPrimnox: Tell me the newsEvery day$/);
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(kept).toHaveBeenCalledWith(expect.objectContaining({ ask: 'Tell me the news', repeat: 'daily', remind_minutes: -1, start: '2026-12-25T08:00' })));
});

it('fills in the boxes, and leaves alone the one that was changed by hand', async () => {
  const kept = await open();
  say('Dentist tomorrow 4pm');
  fireEvent.click(screen.getByRole('button', { name: 'Change the details' }));
  const title = screen.getByRole('textbox', { name: /Title/ }) as HTMLInputElement;
  expect([title.value, (screen.getByLabelText('Starts') as HTMLInputElement).value]).toEqual(['Dentist', '2026-12-25']);
  fireEvent.change(title, { target: { value: 'Dr Pinto' } });
  say('Dentist tomorrow 5pm');
  expect(title.value).toBe('Dr Pinto');
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(kept).toHaveBeenCalledWith(expect.objectContaining({ title: 'Dr Pinto', start: '2026-12-25T17:00', end: '2026-12-25T18:00' })));
});

it('asks what it is when only the time was said', async () => {
  await open();
  say('Friday 8pm');
  expect(seen()).toMatch(/^What is it\?Friday, December 25/);
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
});
