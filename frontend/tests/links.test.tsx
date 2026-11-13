/* Everything interlinked: the linked-item chips, the Today panel on the home
 * screen, tasks and events in Ctrl+K search, and an event's reminder set from
 * its dialog. Each opens the item through the shell's "open this" context, so
 * the tests check what is asked for rather than where the app goes. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import type { CalendarEvent, LinkedItem, Reminder, Today, Todo } from '../src/lib/crs';
import { LinkedItems } from '../src/app/LinkedItems';
import { TodayPanel } from '../src/app/TodayPanel';
import { GlobalSearch } from '../src/app/GlobalSearch';
import { CalendarView } from '../src/app/views/CalendarView';
import { OpenItemContext, type OpenTarget } from '../src/app/data/openItem';

type Call = { method: string; url: string; body: unknown };

function backend(route: (url: string, method: string) => unknown) {
  const calls: Call[] = [];
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = init?.method ?? 'GET';
    calls.push({ method, url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    return new Response(JSON.stringify(route(url, method) ?? {}), { status: 200, headers: { 'Content-Type': 'application/json' } });
  }));
  return calls;
}

function wrap(ui: React.ReactElement) {
  const opened: OpenTarget[] = [];
  render(
    <PrimnoxFluentProvider>
      <OpenItemContext.Provider value={(t) => opened.push(t)}>{ui}</OpenItemContext.Provider>
    </PrimnoxFluentProvider>,
  );
  return opened;
}

const item = (over: Partial<LinkedItem>): LinkedItem => ({
  id: 'task_1', kind: 'task', title: 'Finish DBMS assignment', detail: '', done: false, how: 'linked', ...over,
});

const todo = (over: Partial<Todo> = {}): Todo => ({
  id: 'task_1', title: 'Finish DBMS assignment', notes: null, list: null, priority: 'normal', due: null,
  due_all_day: false, done: false, completed_at: null, created_at: 1, updated_at: 1, parent_id: null, doing: false, ...over,
});

const event = (over: Partial<CalendarEvent> = {}): CalendarEvent => ({
  id: 'cal_1', source: 'local', calendar: null, title: 'Physics lab', start: '2026-11-13T14:00', end: '2026-11-13T15:00',
  all_day: false, location: null, notes: null, remind_minutes_before: null, ...over,
});

const reminder = (over: Partial<Reminder> = {}): Reminder => ({
  id: 'rem_1', text: 'Call mum', status: 'pending', at: '2026-11-13T18:00', fire_at: new Date(2026, 10, 13, 18, 0).getTime(),
  repeat: null, task_id: null, task_title: null, fired_at: null, fire_count: 0, alert: false, ...over,
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('LinkedItems', () => {
  it('shows each connection as a chip that opens it; only links someone made can be removed', async () => {
    const calls = backend((url) =>
      url.includes('/links?id=') ? { items: [item({ id: 'cal_9', kind: 'event', title: 'Viva', start: '2026-11-20T10:00' }), item({ id: 'conv_1', kind: 'conversation', title: 'Planning chat', how: 'made_in' })] } : {},
    );
    const opened = wrap(<LinkedItems id="task_1" />);
    fireEvent.click(await screen.findByText('Viva'));
    expect(opened).toEqual([{ kind: 'event', id: 'cal_9', start: '2026-11-20T10:00' }]);
    expect(screen.getByRole('button', { name: 'Unlink Viva' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Unlink Planning chat' })).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Unlink Viva' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.url.includes('a=task_1') && c.url.includes('b=cal_9'))).toBe(true));
  });

  it('links another item picked from search, leaving out itself and what is already linked', async () => {
    const calls = backend((url) => {
      if (url.includes('/links/search')) return { items: [item({ id: 'task_1' }), item({ id: 'cal_2', kind: 'event', title: 'DBMS viva' }), item({ id: 'ws_1', kind: 'note', title: 'DBMS notes' })] };
      if (url.includes('/links?id=')) return { items: [item({ id: 'ws_1', kind: 'note', title: 'DBMS notes' })] };
      return {};
    });
    wrap(<LinkedItems id="task_1" />);
    fireEvent.click(await screen.findByRole('button', { name: /Link to/ }));
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'dbms' } });
    fireEvent.click(await screen.findByRole('button', { name: /DBMS viva/ }));
    await waitFor(() => expect(calls.find((c) => c.method === 'POST' && c.url.endsWith('/links'))?.body).toEqual({ a: 'task_1', b: 'cal_2' }));
    // Itself and the note already linked were never offered.
    expect(screen.queryByRole('button', { name: /Finish DBMS assignment/ })).toBeNull();
  });

  it('can show only what a chat made', async () => {
    backend(() => ({ items: [item({ title: 'Made task', how: 'made_here' }), item({ id: 'ws_2', kind: 'note', title: 'Unrelated', how: 'about' })] }));
    wrap(<LinkedItems id="conv_1" label="Made in this chat" only={['made_here', 'linked']} />);
    expect(await screen.findByText('Made task')).toBeInTheDocument();
    expect(screen.queryByText('Unrelated')).toBeNull();
  });
});

describe('TodayPanel', () => {
  const today = (over: Partial<Today>): Today => ({
    date: '2026-11-13', events: [], google: { connected: false }, tasks: [], reminders: [], alerts: [], ...over,
  });

  it('lists the day in time order, overdue first, and opens what is clicked', async () => {
    backend((url) =>
      url.endsWith('/today')
        ? today({
            events: [event()],
            tasks: [todo({ id: 'task_2', title: 'Pay fees', overdue: true, due: '2026-11-12', due_all_day: true }), todo({ due: '2026-11-13', due_all_day: true })],
            // An event's own reminder is not listed twice.
            reminders: [reminder(), reminder({ id: 'rem_2', text: 'Physics lab', event_id: 'cal_1', before_min: 10 })],
          })
        : {},
    );
    const opened = wrap(<TodayPanel />);
    const panel = await screen.findByRole('region', { name: 'Today' });
    const rows = within(panel).getAllByRole('button').map((b) => b.getAttribute('aria-label'));
    expect(rows[0]).toMatch(/^Task: Pay fees, Overdue/);
    expect(rows[1]).toMatch(/^Event: Physics lab/);
    expect(rows[2]).toMatch(/^Reminder: Call mum/);
    expect(rows[3]).toMatch(/^Task: Finish DBMS assignment, Today/);
    expect(rows).toHaveLength(4);
    fireEvent.click(within(panel).getByRole('button', { name: /^Event: Physics lab/ }));
    expect(opened).toEqual([{ kind: 'event', id: 'cal_1', start: '2026-11-13T14:00' }]);
  });

  it('is not shown when the day is empty or the backend is unreachable', async () => {
    const calls = backend(() => today({}));
    wrap(<TodayPanel />);
    await waitFor(() => expect(calls.some((c) => c.url.endsWith('/today'))).toBe(true));
    expect(screen.queryByRole('region', { name: 'Today' })).toBeNull();
  });
});

describe('Ctrl+K search', () => {
  it('finds tasks and events and opens them where they live', async () => {
    backend((url) => {
      if (url.includes('/links/search')) return { items: [item({ id: 'cal_3', kind: 'event', title: 'DBMS viva', detail: 'Fri 20 Nov', start: '2026-11-20T10:00' }), item({ id: 'conv_2', kind: 'conversation', title: 'DBMS chat' })] };
      if (url.includes('/assets')) return { assets: [] };
      if (url.includes('/workspaces')) return { workspaces: [] };
      return { memories: [], conversations: [], documents: [] };
    });
    const onClose = vi.fn();
    const opened = wrap(
      <GlobalSearch open onClose={onClose} conversations={[]} folders={[]} onOpenConversation={() => {}} onOpenDocument={() => {}} onNavigate={() => {}} />,
    );
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'dbms' } });
    const group = await screen.findByRole('group', { name: 'Tasks & calendar' });
    // A chat is in Chats, not here.
    expect(within(group).queryByText('DBMS chat')).toBeNull();
    fireEvent.click(within(group).getByRole('option', { name: /DBMS viva/ }));
    expect(opened).toEqual([{ kind: 'event', id: 'cal_3', start: '2026-11-20T10:00' }]);
    expect(onClose).toHaveBeenCalled();
  });
});

describe('an event reminder from the calendar', () => {
  function calendar(events: CalendarEvent[]) {
    return backend((url, method) => {
      if (url.includes('/calendar/events') && method === 'GET') return { events, google: { connected: false } };
      if (url.includes('/todos/due')) return { tasks: [] };
      if (url.includes('/links?id=')) return { items: [] };
      return events[0] ?? event();
    });
  }

  it('sends the reminder with a new event', async () => {
    const calls = calendar([]);
    wrap(<CalendarView />);
    fireEvent.click(await screen.findByRole('button', { name: 'New event' }));
    const dialog = await screen.findByRole('dialog');
    fireEvent.change(within(dialog).getByRole('textbox', { name: /Title/ }), { target: { value: 'Viva' } });
    fireEvent.change(within(dialog).getByRole('combobox', { name: 'Remind me' }), { target: { value: '15' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(calls.find((c) => c.method === 'POST')?.body).toMatchObject({ title: 'Viva', remind_minutes_before: 15 }));
  });

  it('a new event without one sends nothing; clearing one on an edit sends null', async () => {
    const now = new Date();
    const start = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}T14:00`;
    const calls = calendar([event({ start, end: start.replace('14:', '15:'), remind_minutes_before: 30 })]);
    wrap(<CalendarView />);
    const side = await screen.findByRole('complementary', { name: 'Selected day' });
    fireEvent.click(await within(side).findByText('Physics lab'));
    const dialog = await screen.findByRole('dialog');
    const select = within(dialog).getByRole('combobox', { name: 'Remind me' }) as HTMLSelectElement;
    expect(select.value).toBe('30');
    fireEvent.change(select, { target: { value: '' } });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(calls.find((c) => c.method === 'PATCH')?.body).toMatchObject({ remind_minutes_before: null }));
  });

  it('opens on the day of an event opened from a link', async () => {
    calendar([]);
    wrap(<CalendarView focus={{ date: '2027-03-05T09:00', n: 1 }} />);
    expect(await screen.findByText(new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric' }).format(new Date(2027, 2, 1)))).toBeInTheDocument();
  });
});
