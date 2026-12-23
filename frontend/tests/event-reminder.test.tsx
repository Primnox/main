/* "Remind me" used to be a silent entry in the calendar. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { EventReminder, standing } from '../src/app/EventReminder';
import * as over from '../src/lib/callOver';
import { api, type EventReminder as Reminder, type TaskReady } from '../src/lib/crs';

const NOW = new Date(2026, 11, 23, 15, 50).getTime();
const MIN = 60_000;
const one = (title: string, mins = 10, more: Partial<Reminder> = {}): Reminder => ({
  id: `cal_${title}`, source: 'local', calendar: 'Primnox', title, start: '', end: '', all_day: false, location: null, notes: null, for: NOW + mins * MIN, ...more,
});
let due: Reminder[];
let ready: TaskReady[];
let settle: ReturnType<typeof vi.spyOn>;
let chime: ReturnType<typeof vi.spyOn>;
let callOver: ReturnType<typeof vi.spyOn>;
const show = async (open = vi.fn()) => {
  render(<PrimnoxFluentProvider><EventReminder onOpenCalendar={open} /></PrimnoxFluentProvider>);
  await act(() => vi.advanceTimersByTimeAsync(1));
  return open;
};
const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

beforeEach(() => {
  vi.useFakeTimers({ now: NOW });
  due = [];
  ready = [];
  vi.spyOn(api, 'reminders').mockImplementation(async () => ({ now: Date.now(), next: null, due, ready }));
  settle = vi.spyOn(api, 'settleReminder').mockImplementation(async (r: Reminder) => { due = due.filter((x) => x.id !== r.id); return { settled: true }; });
  chime = vi.spyOn(over, 'chime').mockImplementation(() => undefined);
  callOver = vi.spyOn(over, 'callOver').mockImplementation(() => undefined);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers(); });

describe('a reminder', () => {
  it('shows what, when and where, calls once, and stays until it is answered', async () => {
    due = [one('Dentist', 10, { location: 'MG Road' })];
    await show();
    const card = screen.getByRole('article', { name: 'Reminder: Dentist' });
    expect(card.textContent).toMatch(/In 10 minutes4:00.*DentistMG Road/);
    await wait(5 * MIN);
    expect(card).toBeInTheDocument();
    expect(card.textContent).toContain('In 5 minutes');
    expect(chime).toHaveBeenCalledTimes(1);
    expect(callOver).toHaveBeenCalledWith('Dentist', expect.stringMatching(/^In 10 minutes, at 4:00.*, MG Road$/), expect.any(String));
    fireEvent.click(screen.getByRole('button', { name: 'OK' }));
    expect(screen.queryByRole('article')).toBeNull();
    await wait(MIN);
    expect(settle).toHaveBeenCalledWith(expect.objectContaining({ id: 'cal_Dentist' }), undefined);
    expect(screen.queryByRole('article')).toBeNull();
  });

  it('comes back in ten minutes when asked to, and is heard again', async () => {
    const r = one('Dentist');
    due = [r];
    await show();
    fireEvent.click(screen.getByRole('button', { name: 'Again in 10 minutes' }));
    await wait(10 * MIN);
    expect(settle).toHaveBeenCalledWith(r, 10);
    due = [r];
    await wait(20_000);
    expect(screen.getByRole('article').textContent).toContain('Now');
    expect(chime).toHaveBeenCalledTimes(2);
  });

  it('comes back when the answer was not heard', async () => {
    due = [one('Dentist')];
    settle.mockRejectedValueOnce(new Error('offline'));
    await show();
    fireEvent.click(screen.getByRole('button', { name: 'OK' }));
    await wait(20_000);
    expect(screen.getByRole('article', { name: 'Reminder: Dentist' })).toBeInTheDocument();
  });

  it('goes when another window has answered it', async () => {
    due = [one('Dentist')];
    await show();
    due = [];
    await wait(20_000);
    expect(screen.queryByRole('article')).toBeNull();
  });

  it('shows three of many, says how many more, and makes one sound', async () => {
    due = ['A', 'B', 'C', 'D', 'E'].map((t) => one(t));
    await show();
    expect(screen.getAllByRole('article')).toHaveLength(3);
    expect(screen.getByText('and 2 more')).toBeInTheDocument();
    expect(chime).toHaveBeenCalledTimes(1);
    expect(callOver).toHaveBeenCalledWith('A and 4 more', expect.any(String), expect.any(String));
  });

  it('opens the calendar when pressed', async () => {
    due = [one('Dentist')];
    const open = await show();
    fireEvent.click(screen.getByRole('button', { name: 'Dentist: open the calendar' }));
    expect(open).toHaveBeenCalled();
  });

  it('looks to the second when one is near', async () => {
    vi.mocked(api.reminders).mockResolvedValueOnce({ now: NOW, next: NOW + 4000, due: [] });
    await show();
    due = [one('Dentist')];
    await wait(3000);
    expect(screen.queryByRole('article')).toBeNull();
    await wait(1200);
    expect(screen.getByRole('article')).toBeInTheDocument();
  });

  it('keeps quiet while the service is not answering', async () => {
    vi.mocked(api.reminders).mockRejectedValueOnce(new Error('starting'));
    await show();
    due = [one('Dentist')];
    await wait(16_000);
    expect(screen.getByRole('article')).toBeInTheDocument();
  });
});

describe('something the calendar had Primnox do', () => {
  const news: TaskReady = { event_id: 'cal_n', title: 'Morning news', conversation_id: 'c1', turn_id: 't1', state: 'done', for: NOW };
  const at = async (open: string | null, onOpenChat = vi.fn(), onReady = vi.fn()) => {
    vi.spyOn(api, 'settleReady').mockImplementation(async () => { ready = []; return { settled: true }; });
    render(<PrimnoxFluentProvider><EventReminder openChat={open} onOpenChat={onOpenChat} onReady={onReady} /></PrimnoxFluentProvider>);
    await act(() => vi.advanceTimersByTimeAsync(1));
    return { onOpenChat, onReady };
  };

  it('says it is ready, and opens the chat it is in', async () => {
    ready = [news];
    const { onOpenChat, onReady } = await at(null);
    expect(screen.getByRole('article', { name: 'Morning news: Ready' })).toBeInTheDocument();
    expect(callOver).toHaveBeenCalledWith('Morning news', 'Ready', expect.any(String));
    expect(onReady).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: 'Read it' }));
    expect(onOpenChat).toHaveBeenCalledWith('c1');
    await wait(20_000);
    expect(screen.queryByRole('article')).toBeNull();
    expect(chime).toHaveBeenCalledTimes(1);
  });

  it('says nothing to someone reading that chat', async () => {
    vi.spyOn(document, 'hasFocus').mockReturnValue(true);
    ready = [news];
    await at('c1');
    expect(screen.queryByRole('article')).toBeNull();
    expect(api.settleReady).toHaveBeenCalledWith(news);
    expect(chime).not.toHaveBeenCalled();
  });

  it('says so when it failed, or stopped to ask, and can be put off', async () => {
    ready = [{ ...news, state: 'failed' }, { ...news, turn_id: 't2', title: 'Tickets', state: 'waiting' }];
    const { onOpenChat } = await at('elsewhere');
    expect(screen.getByRole('article', { name: 'Morning news: Couldn’t be done' })).toBeInTheDocument();
    expect(screen.getByRole('article', { name: 'Tickets: Needs your answer' })).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole('button', { name: 'Not now' })[0]);
    expect(onOpenChat).not.toHaveBeenCalled();
  });
});

it('says how it stands to now', () => {
  const at = (mins: number, all_day = false) => standing({ for: NOW + mins * MIN, all_day }, NOW);
  expect([at(10), at(1), at(0), at(-20), at(-120), at(60), at(2880)]).toEqual(['In 10 minutes', 'In 1 minute', 'Now', '20 minutes ago', '2 hours ago', 'In 1 hour', 'In 2 days']);
  const day = (n: number) => standing({ for: new Date(2026, 11, 23 + n).getTime(), all_day: true }, NOW);
  expect([day(0), day(1), day(-1), day(7)]).toEqual(['Today', 'Tomorrow', 'Yesterday', 'In 7 days']);
});
