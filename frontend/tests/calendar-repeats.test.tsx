/* "Class every Tuesday" was one Tuesday. */
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { CalendarView, reminderChoices } from '../src/app/views/CalendarView';
import { api, type CalendarEvent } from '../src/lib/crs';

const today = new Date();
const day = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
const event = (more: Partial<CalendarEvent> = {}): CalendarEvent => ({
  id: 'cal_1', source: 'local', calendar: 'Primnox', title: 'Class', start: `${day}T18:00`, end: `${day}T19:00`, all_day: false, location: null, notes: null, remind_minutes: 10, repeat: null, repeat_until: null, ...more,
});
const show = async (e?: CalendarEvent) => {
  vi.spyOn(api, 'calendarEvents').mockResolvedValue({ events: e ? [e] : [], google: { connected: false } });
  render(<PrimnoxFluentProvider><CalendarView /></PrimnoxFluentProvider>);
  if (e) fireEvent.click(await within(screen.getByRole('complementary', { name: 'Selected day' })).findByRole('button', { name: new RegExp(e.title) }));
  else fireEvent.click(screen.getByRole('button', { name: 'New event' }));
  const box = await screen.findByRole('dialog');
  if (!e) fireEvent.click(screen.getByRole('button', { name: 'Change the details' }));
  return box;
};
const pick = async (label: string, option: string) => {
  fireEvent.click(screen.getByRole('combobox', { name: label }));
  fireEvent.click(await screen.findByRole('option', { name: option }));
};
let create: ReturnType<typeof vi.spyOn>, update: ReturnType<typeof vi.spyOn>, remove: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width: 1100 } as DOMRect);
  create = vi.spyOn(api, 'createEvent').mockResolvedValue(event());
  update = vi.spyOn(api, 'updateEvent').mockResolvedValue(event());
  remove = vi.spyOn(api, 'deleteEvent').mockResolvedValue(event());
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('makes one that comes every week, with a reminder without being asked', async () => {
  await show();
  fireEvent.change(screen.getByRole('textbox', { name: /Title/ }), { target: { value: 'Class' } });
  await pick('Repeats', 'Every week');
  expect(screen.getByLabelText('Until')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(create).toHaveBeenCalledWith(expect.objectContaining({ title: 'Class', repeat: 'weekly', repeat_until: '', remind_minutes: 10 })));
});

it('asks which when one day of many is changed or deleted, and does as told', async () => {
  const one = event({ id: `cal_1@${day}`, repeat: 'weekly' });
  await show(one);
  fireEvent.change(screen.getByRole('textbox', { name: 'Location' }), { target: { value: 'Room 5' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(update).not.toHaveBeenCalled();
  fireEvent.click(await screen.findByRole('button', { name: 'Only this one' }));
  await waitFor(() => expect(update).toHaveBeenCalledWith(one.id, expect.objectContaining({ location: 'Room 5', all: false })));
});

it('deletes all of them only when told to', async () => {
  const one = event({ id: `cal_1@${day}`, repeat: 'weekly' });
  await show(one);
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
  expect(remove).not.toHaveBeenCalled();
  fireEvent.click(await screen.findByRole('button', { name: 'All of them' }));
  await waitFor(() => expect(remove).toHaveBeenCalledWith(one.id, true));
});

it('does not ask when it is the repeating that changed', async () => {
  const one = event({ id: `cal_1@${day}`, repeat: 'weekly' });
  await show(one);
  await pick('Repeats', 'Every month');
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(update).toHaveBeenCalledWith(one.id, expect.objectContaining({ repeat: 'monthly', all: true })));
});

it('says in the day that it repeats, and asks nothing of one that does not', async () => {
  await show(event());
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(update).toHaveBeenCalledWith('cal_1', expect.objectContaining({ all: false, remind_minutes: 10 })));
});

it('has Primnox do something then, instead of reminding of it', async () => {
  await show();
  fireEvent.change(screen.getByRole('textbox', { name: /Title/ }), { target: { value: 'Morning news' } });
  fireEvent.change(screen.getByRole('textbox', { name: 'Have Primnox do something then' }), { target: { value: 'What is in the news?' } });
  expect(screen.queryByRole('combobox', { name: 'Remind me' })).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(create).toHaveBeenCalledWith(expect.objectContaining({ ask: 'What is in the news?', remind_minutes: -1 })));
});

it('keeps a reminder a model chose among the choices', () => {
  expect(reminderChoices(false, 45).map(([, said]) => said)).toEqual(['When it starts', '5 minutes before', '10 minutes before', '30 minutes before', '45 minutes before', '1 hour before', 'The day before', 'No reminder']);
  expect(reminderChoices(true, 2880)[2]).toEqual([2880, '2 days before']);
  expect(reminderChoices(false, -1)).toHaveLength(7);
});
