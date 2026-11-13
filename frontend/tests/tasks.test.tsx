/* The Tasks page and the reminder cards: what they read from /todos and
 * /reminders, what each control sends, and that a `reminder.fired` event makes
 * the card appear from the backend's state rather than from the event alone. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import type { Reminder, Todo } from '../src/lib/crs';
import { TasksView, bucketOf, describeDue } from '../src/app/views/TasksView';
import { ReminderAlerts } from '../src/app/ReminderAlerts';
import { emitReminderFired } from '../src/app/data/reminderEvents';

const todo = (over: Partial<Todo> = {}): Todo => ({
  id: 'task_1', title: 'Finish DBMS assignment', notes: null, list: 'College', priority: 'normal',
  due: null, due_all_day: false, done: false, completed_at: null, created_at: 1, updated_at: 1, ...over,
});

const reminder = (over: Partial<Reminder> = {}): Reminder => ({
  id: 'rem_1', text: 'Call mum', status: 'pending', at: '2026-11-13T18:00', fire_at: Date.now() + 3_600_000,
  repeat: null, task_id: null, task_title: null, fired_at: null, fire_count: 0, alert: false, ...over,
});

type Calls = { method: string; url: string; body: unknown }[];

function backend(state: { tasks?: Todo[]; pending?: Reminder[]; alerts?: Reminder[] }) {
  const calls: Calls = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? 'GET';
    calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const ok = (data: unknown) => new Response(JSON.stringify(data), { status: 200, headers: { 'Content-Type': 'application/json' } });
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
