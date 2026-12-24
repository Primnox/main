/* A thing to do can have a time: read out of what is typed, said beside it, and told when it comes. */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { EventReminder } from '../src/app/EventReminder';
import { showStyle } from '../src/app/appStyle';
import { byDue, dueSaid, isLate, readDue } from '../src/app/todo/due';
import { arrange } from '../src/app/desk/things';
import { TodoView } from '../src/app/views/TodoView';
import { api, type Todo } from '../src/lib/crs';

vi.mock('../src/app/liquid/engine', () => ({ SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => true, polish: () => true, thinking: () => true, liquid: () => ({ ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }) }));
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;

const NOW = new Date(2026, 11, 24, 10, 30); // a Thursday
beforeEach(() => { vi.useFakeTimers({ now: NOW, toFake: ['Date'] }); vi.spyOn(api, 'settings').mockResolvedValue({ stored: {} } as never); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers(); act(() => showStyle('flat')); localStorage.clear(); });
const at = (d: number, h = 0, m = 0) => new Date(2026, 11, d, h, m).getTime();
const make = (id: number, text: string, more: Partial<Todo> = {}): Todo => ({ id, text, state: 'open', why: null, conversation_id: null, created_at: 1, changed_at: 1, due: null, all_day: false, ...more });

describe('what is typed', () => {
  it.each([
    ['Book the van tomorrow 5pm', { text: 'Book the van', due: '2026-12-25T17:00' }],
    ['- [ ] Pay the rent 1 January', { text: 'Pay the rent', due: '2027-01-01' }],
    ['Call mum at 6', { text: 'Call mum', due: '2026-12-24T18:00' }],
    ['Meet Ravi at Ritz Friday', { text: 'Meet Ravi at Ritz', due: '2026-12-25' }],
    ['Buy boxes', { text: 'Buy boxes' }],
    // The calendar's: taken apart here, the rest of what was said would be gone.
    ['Water the plants every Tuesday', { text: 'Water the plants every Tuesday' }],
    ['Clean from 3 to 5pm', { text: 'Clean from 3 to 5pm' }],
    ['Friday 5pm', { text: 'Friday 5pm' }],
  ])('%s', (line, put) => expect(readDue(line, NOW)).toEqual(put));
});

it('says when in a few words, and when it is late', () => {
  const now = NOW.getTime();
  const say = (due: number, all_day = false) => dueSaid({ due, all_day }, now).replace(/\s/g, ' ');
  expect([say(at(24, 17)), say(at(25), true), say(at(28), true), say(new Date(2027, 0, 9).getTime(), true)]).toEqual(['Today, 5:00 PM', 'Tomorrow', 'Monday', 'Jan 9']);
  expect([say(at(24, 9)), say(at(23), true)]).toEqual(['Was due today, 9:00 AM', 'Was due yesterday']);
  // Due today is not late until the day is over.
  expect([isLate({ due: at(24), all_day: true }, now), say(at(24), true)]).toEqual([false, 'Today']);
  expect([make(3, 'c'), make(1, 'a'), make(2, 'b', { due: at(26) }), make(4, 'd', { due: at(25) })].sort(byDue).map((t) => t.text)).toEqual(['d', 'b', 'a', 'c']);
});

describe.each(['flat', 'liquid'] as const)('the list, in %s', (style) => {
  const open = async (list: Todo[]) => {
    vi.spyOn(api, 'settings').mockResolvedValue({ stored: { 'look.style': style } } as never);
    vi.spyOn(api, 'todos').mockResolvedValue({ open: list, settled: [] });
    act(() => showStyle(style));
    render(<PrimnoxFluentProvider><TodoView /></PrimnoxFluentProvider>);
    await screen.findByText(list[0].text);
  };
  it('shows what it read before it is kept, and keeps the words as they are when asked', async () => {
    await open([make(1, 'Buy boxes')]);
    const add = vi.spyOn(api, 'addTodos').mockResolvedValue({ open: [], settled: [], added: 1 });
    const box = screen.getByRole('textbox', { name: 'Something to do' });
    fireEvent.change(box, { target: { value: 'Book the van tomorrow 5pm' } });
    expect(screen.getByText(/^Book the van:/)).toHaveTextContent(/Tomorrow, 5:00\sPM/);
    fireEvent.click(screen.getByRole('button', { name: 'Keep the words as they are' }));
    expect(screen.queryByText(/^Book the van:/)).toBeNull();
    fireEvent.keyDown(box, { key: 'Enter' });
    await waitFor(() => expect(add).toHaveBeenLastCalledWith([{ text: 'Book the van tomorrow 5pm' }]));
    fireEvent.change(box, { target: { value: 'Pack\nCall the bank Monday\nPay Ravi 26 Dec' } });
    expect(screen.getByText('2 of these have a time. You will be told when it comes.')).toBeInTheDocument();
    fireEvent.keyDown(box, { key: 'Enter' });
    await waitFor(() => expect(add).toHaveBeenLastCalledWith([{ text: 'Pack' }, { text: 'Call the bank', due: '2026-12-28' }, { text: 'Pay Ravi', due: '2026-12-26' }]));
  });
  it('says when beside it', async () => {
    await open([make(2, 'Book the van', { due: at(24, 9) }), make(3, 'Pay the rent', { due: at(25), all_day: true }), make(1, 'Buy boxes')]);
    expect(screen.getByText(/Was due today, 9:00\sAM/)).toBeInTheDocument();
    expect(screen.getByText('Tomorrow')).toBeInTheDocument();
  });
  it('has its time taken away, and stays', async () => {
    const list = [make(2, 'Book the van', { due: at(25, 9) })];
    await open(list);
    const change = vi.spyOn(api, 'changeTodo').mockResolvedValue({ open: [make(2, 'Book the van')], settled: [] });
    fireEvent.click(screen.getByRole('button', { name: 'No time: Book the van' }));
    await waitFor(() => expect(screen.queryByText(/Tomorrow/)).toBeNull());
    expect(change).toHaveBeenCalledWith(2, { due: '' });
    expect(screen.getByText('Book the van')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^No time/ })).toBeNull();
  });
});

it('is told when it comes, and ticked from there', async () => {
  const due = { id: 'todo:7', source: 'todo', title: 'Book the van', all_day: false, location: null, for: at(24, 10, 29) };
  vi.spyOn(api, 'reminders').mockResolvedValue({ now: NOW.getTime(), next: null, due: [due], ready: [] } as never);
  const change = vi.spyOn(api, 'changeTodo').mockResolvedValue({ open: [], settled: [] });
  const settle = vi.spyOn(api, 'settleReminder').mockResolvedValue({ settled: true });
  const onOpenTodo = vi.fn();
  render(<PrimnoxFluentProvider><EventReminder onOpenTodo={onOpenTodo} /></PrimnoxFluentProvider>);
  const card = await screen.findByRole('article', { name: 'To do: Book the van' });
  fireEvent.click(within(card).getByRole('button', { name: 'Book the van: open your to-do list' }));
  expect(onOpenTodo).toHaveBeenCalled();
  fireEvent.click(within(card).getByRole('button', { name: 'Done' }));
  await waitFor(() => expect(change).toHaveBeenCalledWith(7, { state: 'done' }));
  expect(settle).not.toHaveBeenCalled();
  expect(screen.queryByRole('article')).toBeNull();
});

it('is on Home by name when it is due today, and among the rest when it isn’t', () => {
  const lying = (todos: Todo[]) => ({ chats: [], files: [], code: [], notes: [], events: [], todos });
  const tile = (todos: Todo[]) => arrange(lying(todos), () => '', { now: NOW }).find((t) => t.kind === 'todo')!;
  expect(tile([make(2, 'Book the van', { due: at(24, 17) }), make(1, 'Buy boxes')])).toMatchObject({ title: 'Book the van', line: expect.stringMatching(/^Today, 5:00\sPM, and 1 more to do$/) });
  expect(tile([make(2, 'Book the van', { due: at(26, 17) }), make(1, 'Buy boxes')]).title).toBe('2 things to do');
});
