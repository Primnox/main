/* The Tasks page and the reminder cards: what they read from /todos and
 * /reminders, what each control sends, and that a `reminder.fired` event makes
 * the card appear from the backend's state rather than from the event alone. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import type { Reminder, Todo } from '../src/lib/crs';
import { TasksView, bucketOf, columnOf, describeDue, nest } from '../src/app/views/TasksView';
import { ReminderAlerts } from '../src/app/ReminderAlerts';
import { emitReminderFired } from '../src/app/data/reminderEvents';

const todo = (over: Partial<Todo> = {}): Todo => ({
  id: 'task_1', title: 'Finish DBMS assignment', notes: null, list: 'College', priority: 'normal',
  due: null, due_all_day: false, done: false, completed_at: null, created_at: 1, updated_at: 1,
  parent_id: null, doing: false, ...over,
});

const reminder = (over: Partial<Reminder> = {}): Reminder => ({
  id: 'rem_1', text: 'Call mum', status: 'pending', at: '2026-11-13T18:00', fire_at: Date.now() + 3_600_000,
  repeat: null, task_id: null, task_title: null, fired_at: null, fire_count: 0, alert: false, ...over,
});

type Calls = { method: string; url: string; body: unknown }[];

function backend(state: { tasks?: Todo[]; pending?: Reminder[]; alerts?: Reminder[]; subtasks?: Todo[] }) {
  const calls: Calls = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? 'GET';
    calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const ok = (data: unknown) => new Response(JSON.stringify(data), { status: 200, headers: { 'Content-Type': 'application/json' } });
    if (url.includes('/subtasks')) return ok({ tasks: state.subtasks ?? [] });
    if (url.includes('/todos') && method === 'GET') return ok({ tasks: state.tasks ?? [], lists: [{ name: 'College', open: 1 }] });
    if (url.includes('/reminders?view=pending')) return ok({ reminders: state.pending ?? [] });
    if (url.includes('/reminders?view=alerts')) return ok({ reminders: state.alerts ?? [] });
    return ok({});
  });
  vi.stubGlobal('fetch', fetchMock);
  return calls;
}

const wrap = (ui: React.ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);

beforeEach(() => {
  vi.stubGlobal('Notification', undefined);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('date helpers', () => {
  const now = new Date(2026, 10, 13, 12, 0);   // Fri 13 Nov 2026, local
  it('names near days and keeps a due day timeless', () => {
    expect(describeDue(todo({ due: '2026-11-13', due_all_day: true }), now)).toBe('Today');
    expect(describeDue(todo({ due: '2026-11-14', due_all_day: true }), now)).toBe('Tomorrow');
    expect(describeDue(todo({ due: '2026-11-14T19:00' }), now)).toMatch(/^Tomorrow /);
  });
  it('buckets open tasks', () => {
    expect(bucketOf(todo({ due: '2026-11-12', due_all_day: true, overdue: true }), now)).toBe('Overdue');
    expect(bucketOf(todo({ due: '2026-11-13', due_all_day: true }), now)).toBe('Today');
    expect(bucketOf(todo({ due: '2026-11-18', due_all_day: true }), now)).toBe('Next 7 days');
    expect(bucketOf(todo({ due: '2026-12-25', due_all_day: true }), now)).toBe('Later');
    expect(bucketOf(todo(), now)).toBe('No date');
  });
});

describe('TasksView', () => {
  it('lists tasks and reminders from the backend', async () => {
    backend({ tasks: [todo()], pending: [reminder()] });
    wrap(<TasksView />);
    expect(await screen.findByText('Finish DBMS assignment')).toBeInTheDocument();
    expect(screen.getByText('Call mum')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'No date' })).toBeInTheDocument();
  });

  it('adds a task with its due day', async () => {
    const calls = backend({ tasks: [] });
    wrap(<TasksView />);
    await screen.findByText('No open tasks.');
    fireEvent.change(screen.getByPlaceholderText('e.g. Finish DBMS assignment'), { target: { value: 'Pay rent' } });
    fireEvent.change(screen.getByLabelText('Due'), { target: { value: '2026-12-01' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url.endsWith('/todos'))).toBe(true));
    const post = calls.find((c) => c.method === 'POST' && c.url.endsWith('/todos'))!;
    expect(post.body).toEqual({ title: 'Pay rent', due: '2026-12-01', list: null });
  });

  it('ticking a task marks it done', async () => {
    const calls = backend({ tasks: [todo()] });
    wrap(<TasksView />);
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Mark Finish DBMS assignment done' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true));
    const patch = calls.find((c) => c.method === 'PATCH')!;
    expect(patch.url).toContain('/todos/task_1');
    expect(patch.body).toEqual({ done: true });
  });

  it('deleting offers an undo that restores it', async () => {
    const calls = backend({ tasks: [todo()] });
    wrap(<TasksView />);
    await screen.findByText('Finish DBMS assignment');
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    fireEvent.click(await screen.findByText('Undo'));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith('/todos/task_1/restore'))).toBe(true));
    expect(calls.some((c) => c.method === 'DELETE' && c.url.endsWith('/todos/task_1'))).toBe(true);
  });

  it('a reminder going off re-reads the page', async () => {
    const calls = backend({ tasks: [] });
    wrap(<TasksView />);
    await screen.findByText('No open tasks.');
    const before = calls.filter((c) => c.url.includes('/todos')).length;
    act(() => emitReminderFired({
      reminder_id: 'rem_1', text: 'x', task_id: null, task_title: null, scheduled_at: 0, fired_at: Date.now(),
      late: false, repeat: null, next_at: null,
    }));
    await waitFor(() => expect(calls.filter((c) => c.url.includes('/todos')).length).toBeGreaterThan(before));
  });
});

describe('ReminderAlerts', () => {
  it('shows nothing when no reminder has gone off', async () => {
    const calls = backend({ alerts: [] });
    const { container } = wrap(<ReminderAlerts />);
    await waitFor(() => expect(calls.length).toBeGreaterThan(0));
    expect(container.querySelector('[role="alert"]')).toBeNull();
  });

  it('a fired reminder appears from the backend, and Dismiss and Snooze reach it', async () => {
    const state = { alerts: [] as Reminder[] };
    const calls = backend(state);
    wrap(<ReminderAlerts />);
    await waitFor(() => expect(calls.length).toBe(1));
    state.alerts = [reminder({ status: 'done', alert: true, fired_at: Date.now() })];
    act(() => emitReminderFired({
      reminder_id: 'rem_1', text: 'Call mum', task_id: null, task_title: null, scheduled_at: 0, fired_at: Date.now(),
      late: false, repeat: null, next_at: null,
    }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Call mum');
    fireEvent.click(screen.getByRole('button', { name: 'Snooze 10 min' }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith('/reminders/rem_1/snooze'))).toBe(true));
    expect(calls.find((c) => c.url.endsWith('/snooze'))!.body).toEqual({ minutes: 10 });
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss' }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith('/reminders/rem_1/dismiss'))).toBe(true));
  });

  it('a reminder about a task can finish the task', async () => {
    const calls = backend({ alerts: [reminder({ alert: true, fired_at: Date.now(), task_id: 'task_1', task_title: 'Essay' })] });
    wrap(<ReminderAlerts />);
    fireEvent.click(await screen.findByRole('button', { name: 'Mark task done' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH' && c.url.endsWith('/todos/task_1'))).toBe(true));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith('/reminders/rem_1/dismiss'))).toBe(true));
  });

  it('only a fresh firing asks the system for a notification', async () => {
    const shown: string[] = [];
    class FakeNotification {
      static permission = 'granted';
      constructor(_title: string, opts: { body: string }) {
        shown.push(opts.body);
      }
    }
    vi.stubGlobal('Notification', FakeNotification);
    backend({ alerts: [] });
    wrap(<ReminderAlerts />);
    const fire = (fired_at: number) => act(() => emitReminderFired({
      reminder_id: 'rem_1', text: 'Fresh', task_id: null, task_title: null, scheduled_at: 0, fired_at,
      late: false, repeat: null, next_at: null,
    }));
    const now = Date.now();
    fire(now - 60 * 60_000);   // replayed from an hour ago: history, not news
    fire(now);
    fire(now);                 // the same firing replayed: once only
    expect(shown).toEqual(['Fresh']);
  });
});


describe('subtasks and the board', () => {
  it('nests a subtask right after its parent', () => {
    const parent = todo({ id: 'p', title: 'Launch' });
    const other = todo({ id: 'o', title: 'Other' });
    const sub = todo({ id: 's', title: 'Record demo', parent_id: 'p' });
    const orphan = todo({ id: 'x', title: 'Orphan step', parent_id: 'gone' });
    expect(nest([sub, parent, other, orphan]).map((i) => `${i.child ? '  ' : ''}${i.task.id}`)).toEqual(['p', '  s', 'o', 'x']);
  });

  it('places tasks in columns', () => {
    expect(columnOf(todo())).toBe('todo');
    expect(columnOf(todo({ doing: true }))).toBe('doing');
    expect(columnOf(todo({ done: true }))).toBe('done');
  });

  it('shows subtasks under their parent with a step count', async () => {
    backend({ tasks: [todo({ id: 'p', title: 'Launch', subtasks: [1, 2] }), todo({ id: 's', title: 'Record demo', parent_id: 'p' })] });
    wrap(<TasksView />);
    expect(await screen.findByText('Record demo')).toBeInTheDocument();
    expect(screen.getByText('1/2 steps')).toBeInTheDocument();
  });

  it('the board moves a card with its buttons', async () => {
    const calls = backend({ tasks: [todo({ id: 'p', title: 'Launch' })] });
    wrap(<TasksView />);
    await screen.findByText('Launch');
    fireEvent.click(screen.getByRole('tab', { name: 'Board' }));
    await waitFor(() => expect(calls.some((c) => c.url.includes('/todos?view=all'))).toBe(true));
    const todoColumn = await screen.findByRole('region', { name: 'To do' });
    expect(todoColumn).toHaveTextContent('Launch');
    fireEvent.click(screen.getByRole('button', { name: 'Start' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true));
    expect(calls.find((c) => c.method === 'PATCH')!.body).toEqual({ doing: true });
  });

  it('a step added in the dialog is a subtask of that task', async () => {
    const calls = backend({ tasks: [todo({ id: 'p', title: 'Launch' })], subtasks: [] });
    wrap(<TasksView />);
    fireEvent.click(await screen.findByText('Launch'));
    fireEvent.change(await screen.findByLabelText('New step'), { target: { value: 'Record demo' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add step' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url.endsWith('/todos'))).toBe(true));
    expect(calls.find((c) => c.method === 'POST' && c.url.endsWith('/todos'))!.body).toEqual({ title: 'Record demo', parent_id: 'p' });
  });
});

describe('calendar drag and drop', async () => {
  const { CalendarView, shiftEvent, dueOn } = await import('../src/app/views/CalendarView');
  const event = (over: Record<string, unknown> = {}) => ({
    id: 'cal_1', source: 'local' as const, calendar: 'Primnox', title: 'Dentist', start: '2026-11-13T15:00',
    end: '2026-11-13T16:30', all_day: false, location: null, notes: null, ...over,
  });

  it('moves an event by whole days, keeping its times', () => {
    expect(shiftEvent(event(), 3)).toEqual({ start: '2026-11-16T15:00', end: '2026-11-16T16:30', all_day: false });
    expect(shiftEvent(event({ all_day: true, start: '2026-11-13', end: '2026-11-15' }), -2))
      .toEqual({ start: '2026-11-11', end: '2026-11-13', all_day: true });
  });

  it('moves a task due date, keeping its time', () => {
    const day = new Date(2026, 10, 20);
    expect(dueOn(todo({ due: '2026-11-14T19:00' }), day)).toBe('2026-11-20T19:00');
    expect(dueOn(todo({ due: '2026-11-14', due_all_day: true }), day)).toBe('2026-11-20');
  });

  it('dropping a task on another day changes its due date', async () => {
    const today = new Date();
    const pad = (n: number) => String(n).padStart(2, '0');
    const key = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    const target = new Date(today.getFullYear(), today.getMonth(), today.getDate() === 1 ? 2 : 1);
    const calls: { method: string; url: string; body: unknown }[] = [];
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push({ method: init?.method ?? 'GET', url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      const ok = (d: unknown) => new Response(JSON.stringify(d), { status: 200, headers: { 'Content-Type': 'application/json' } });
      if (url.includes('/todos/due')) return ok({ tasks: [todo({ id: 'task_9', title: 'Essay', due: key(today), due_all_day: true })] });
      if (url.includes('/calendar/events')) return ok({ events: [], google: { connected: false } });
      return ok({});
    }));
    wrap(<CalendarView />);
    const chip = await screen.findByTitle(/Task due: Essay/);
    const data = new Map<string, string>();
    const dataTransfer = { setData: (k: string, v: string) => data.set(k, v), getData: (k: string) => data.get(k) ?? '' };
    fireEvent.dragStart(chip, { dataTransfer });
    const cell = screen.getAllByRole('button').find((b) => b.getAttribute('aria-label')?.startsWith(
      new Intl.DateTimeFormat(undefined, { weekday: 'long', day: 'numeric', month: 'long' }).format(target)))!;
    fireEvent.dragOver(cell, { dataTransfer });
    fireEvent.drop(cell, { dataTransfer });
    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true));
    expect(calls.find((c) => c.method === 'PATCH')!).toMatchObject({ url: expect.stringContaining('/todos/task_9'), body: { due: key(target) } });
  });
});


describe('desktop notifications', () => {
  it('inside the desktop app a reminder goes through the shell command', async () => {
    const invoke = vi.fn(async () => undefined);
    vi.doMock('@tauri-apps/api/core', () => ({ invoke }));
    (window as any).__TAURI_INTERNALS__ = {};
    try {
      const { notifyDesktop } = await import('../src/lib/notify');
      expect(await notifyDesktop('Primnox reminder', 'Call mum')).toBe(true);
      expect(invoke).toHaveBeenCalledWith('notify', { title: 'Primnox reminder', body: 'Call mum' });
    } finally {
      delete (window as any).__TAURI_INTERNALS__;
      vi.doUnmock('@tauri-apps/api/core');
    }
  });

  it('in a browser without permission it reports that nothing was shown', async () => {
    vi.stubGlobal('Notification', Object.assign(function () {}, {
      permission: 'denied', requestPermission: async () => 'denied',
    }));
    const { notifyDesktop } = await import('../src/lib/notify');
    expect(await notifyDesktop('t', 'b')).toBe(false);
  });
});
