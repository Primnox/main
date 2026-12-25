/* What is due on the to-do list stands on its day in the calendar, and is ticked there (app/calendar/due.ts). */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { showStyle } from '../src/app/appStyle';
import { UndoBar } from '../src/app/undo';
import { CalendarView } from '../src/app/views/CalendarView';
import { api, type Todo } from '../src/lib/crs';

vi.mock('../src/app/liquid/engine', () => ({ SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => true, polish: () => true, liquid: () => ({ ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }) }));
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;

const make = (id: number, text: string, due: Date | null, all_day = false): Todo => ({ id, text, state: 'open', why: null, conversation_id: null, created_at: 1, changed_at: 1, due: due?.getTime() ?? null, all_day });
let list: Todo[];
beforeEach(() => {
  vi.useFakeTimers({ now: new Date(2026, 11, 24, 8, 0), toFake: ['Date'] });
  list = [make(1, 'Book the van', new Date(2026, 11, 24, 17)), make(2, 'Pay the rent', new Date(2026, 11, 24), true), make(3, 'Buy boxes', null), make(4, 'Tell Ravi', new Date(2026, 11, 24, 7))];
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width: 1100 } as DOMRect);
  vi.spyOn(api, 'settings').mockRejectedValue(new Error('no'));
  vi.spyOn(api, 'calendarEvents').mockResolvedValue({ events: [{ id: 'e1', source: 'local', calendar: 'Primnox', title: 'Dentist', start: '2026-12-24T16:00', end: '2026-12-24T16:30', all_day: false, location: null, notes: null }], google: { connected: false } });
  vi.spyOn(api, 'todos').mockImplementation(async () => ({ open: list, settled: [] }));
});
afterEach(() => { cleanup(); act(() => showStyle('flat')); vi.restoreAllMocks(); vi.useRealTimers(); localStorage.clear(); });
const open = async (style: 'flat' | 'poured') => {
  act(() => showStyle(style));
  await act(async () => { render(<PrimnoxFluentProvider><CalendarView /><UndoBar /></PrimnoxFluentProvider>); });
};
const day = () => within(screen.getByRole('complementary', { name: 'Selected day' }));

it('is on its day with the events, by its time, and what has none is not', async () => {
  await open('flat');
  expect(screen.getByRole('button', { name: /December 24, 4 events$/ })).toBeInTheDocument();
  expect(day().getAllByText(/^(Pay the rent|Tell Ravi|Dentist|Book the van)$/).map((e) => e.textContent)).toEqual(['Pay the rent', 'Tell Ravi', 'Dentist', 'Book the van']);
  expect(screen.queryByText('Buy boxes')).toBeNull();
  // The next event is large, and says how soon. One that is late says so.
  expect(day().getByText(/In 8 hours/)).toBeInTheDocument();
  expect(day().getByText(/^Was due today, 7:00\sAM$/)).toBeInTheDocument();
});

it('is ticked there, with a way back, and opens as no event', async () => {
  const change = vi.spyOn(api, 'changeTodo').mockImplementation((async (id: number, { state }: { state: Todo['state'] }) => { list = list.map((t) => (t.id === id ? { ...t, state } : t)).filter((t) => t.state === 'open' || t.id !== id); return { open: list, settled: [] }; }) as never);
  await open('flat');
  fireEvent.click(screen.getByTitle('To do: Pay the rent'));
  expect(screen.queryByRole('dialog')).toBeNull();
  fireEvent.click(day().getByRole('button', { name: 'Done: Book the van' }));
  await waitFor(() => expect(change).toHaveBeenCalledWith(1, { state: 'done' }));
  expect(day().queryByText('Book the van')).toBeNull();
  fireEvent.click(await screen.findByRole('button', { name: 'Undo' }));
  await waitFor(() => expect(change).toHaveBeenLastCalledWith(1, { state: 'open' }));
});

it('is a pill of its own kind in the week, which goes to its day', async () => {
  await open('poured');
  const pill = screen.getByRole('button', { name: /^To do: Book the van, 5:00\sPM$/ });
  expect(pill.dataset.kind).toBe('todo');
  fireEvent.click(pill);
  expect(screen.queryByRole('dialog')).toBeNull();
  expect(day().getByRole('button', { name: 'Done: Book the van' })).toBeInTheDocument();
});

it('is still a calendar when the list can’t be read', async () => {
  vi.mocked(api.todos).mockRejectedValue(new Error('no'));
  await open('flat');
  expect(day().getByText('Dentist')).toBeInTheDocument();
});
