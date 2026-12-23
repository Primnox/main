/* Connecting Google asked for a client id and secret. A link does it. */
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { CalendarView } from '../src/app/views/CalendarView';
import { api, type CalendarEvent, type CalendarLink } from '../src/lib/crs';

const now = new Date();
const day = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
const ravi: CalendarLink = { id: 'l1', name: 'Ravi', host: 'calendar.google.com', error: null, fetched_at: 1 };
const dentist = { id: 'link:l1:0@x', source: 'link', calendar: 'Ravi', title: 'Dentist', start: `${day}T16:00`, end: `${day}T17:00`, all_day: false, location: null, notes: null } as CalendarEvent;
let links: CalendarLink[];
beforeEach(() => {
  links = [];
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width: 1100 } as DOMRect);
  vi.spyOn(api, 'calendarEvents').mockImplementation(async () => ({ events: links.length ? [dentist] : [], google: { connected: false }, links }));
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });
const open = async (name: string) => {
  render(<PrimnoxFluentProvider><CalendarView /></PrimnoxFluentProvider>);
  fireEvent.click(await screen.findByRole('button', { name }));
  return screen.findByRole('dialog');
};

it('adds one by its link, shows it, and takes it away', async () => {
  const add = vi.spyOn(api, 'addCalendar').mockImplementation(async () => { links = [ravi]; return ravi; });
  const remove = vi.spyOn(api, 'removeCalendar').mockImplementation(async () => { links = []; return { removed: true }; });
  await open('Show that calendar here');
  const box = screen.getByRole('textbox', { name: "Your calendar's link" }) as HTMLInputElement;
  fireEvent.change(box, { target: { value: ' https://calendar.google.com/x/basic.ics ' } });
  fireEvent.keyDown(box, { key: 'Enter' });
  await waitFor(() => expect(add).toHaveBeenCalledWith({ url: 'https://calendar.google.com/x/basic.ics' }));
  expect(await screen.findByText('Read from calendar.google.com')).toBeInTheDocument();
  expect(box.value).toBe('');
  fireEvent.click(screen.getByRole('button', { name: 'Remove Ravi' }));
  await waitFor(() => expect(remove).toHaveBeenCalledWith('l1'));
  await waitFor(() => expect(screen.queryByText('Read from calendar.google.com')).toBeNull());
});

it('says what went wrong, and keeps the link to put right', async () => {
  vi.spyOn(api, 'addCalendar').mockRejectedValue(new Error("That link doesn't lead to a calendar."));
  await open('Show that calendar here');
  const box = screen.getByRole('textbox', { name: "Your calendar's link" }) as HTMLInputElement;
  fireEvent.change(box, { target: { value: 'https://example.com' } });
  fireEvent.click(screen.getByRole('button', { name: 'Add' }));
  expect(await screen.findByText(/doesn't lead to a calendar/)).toBeInTheDocument();
  expect(box.value).toBe('https://example.com');
});

it('takes a calendar file', async () => {
  const add = vi.spyOn(api, 'addCalendar').mockResolvedValue({ ...ravi, host: null });
  await open('Show that calendar here');
  fireEvent.change(screen.getByLabelText('Calendar file'), { target: { files: [new File(['BEGIN:VCALENDAR'], 'School term.ics')] } });
  await waitFor(() => expect(add).toHaveBeenCalledWith({ text: 'BEGIN:VCALENDAR', name: 'School term' }));
});

it('shows such an event to read, not to change, and says when a calendar is out of date', async () => {
  links = [{ ...ravi, error: 'calendar.google.com did not answer.' }];
  render(<PrimnoxFluentProvider><CalendarView /></PrimnoxFluentProvider>);
  expect(await screen.findByText(/Ravi may be out of date\. calendar\.google\.com did not answer\./)).toBeInTheDocument();
  fireEvent.click((await screen.findAllByRole('button', { name: /Dentist/ })).at(-1)!);
  expect(await screen.findByText(/only reads this calendar/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull();
});
