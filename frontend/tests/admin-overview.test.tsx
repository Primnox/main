import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { OverviewTab } from '../src/web/AdminOverview';
import { DayChart } from '../src/web/AdminCharts';
import type { Overview, Person, ServerHealth } from '../src/web/admin';
import { byDay, change, inFilter, kindOfAction, namedDays, needs, sorted, ticks, type Trends } from '../src/web/adminTrends';

const NOW = Date.parse('2027-01-10T12:00:00Z');
const overview = (paused = 0): Overview => ({
  people: { accounts: 9, confirmed: 8, signed_in_7d: 2, used_7d: 5, web_7d: 4, pc_7d: 3, chatting_7d: 2, admins: 1, managers: 0, testers: 2, waiting: 0, paused_now: paused },
  spend: { today_usd: 0, week_usd: 0, month_usd: 0 }, replies_7d: { turns: 0, failed: 0, first_token_ms: null, total_ms: null, input_tokens: 0, output_tokens: 0 }, models: [], daily: [{ day: new Date().toISOString().slice(0, 10), turns: 3, failed: 1 }],
});
const health = (over: Partial<ServerHealth> = {}): ServerHealth => ({ up_s: 1, memory_mb: 1, peak_mb: 1, database_ms: 4, waits_ms: 1, last_minutes: { minutes: 10, requests: 5, failed: 0, slow: 0 }, errors: [], runs: [], ...over });
const well = { health: health(), controls: { notice: null, off: [] }, reported: [] };
const asked = (state: 'pending' | 'approved') => ({ id: state, email: 'a@b.co', kind: 'first' as const, note: null, state, at: '', joined_at: null, answered_at: null, answered_by: null });

describe('what needs somebody', () => {
  it('is nothing when all is well, or nothing is known yet', () => {
    expect(needs({ asked: [asked('approved')], overview: overview(), server: well }, NOW)).toEqual([]);
    expect(needs({ asked: null, overview: null, server: null }, NOW)).toEqual([]);
  });
  it('has the worst first, and leads to where it is seen to', () => {
    const broke = (daysAgo: number) => ({ started_at: '', last_seen_at: new Date(NOW - daysAgo * 86_400_000).toISOString(), how: 'broke_off' as const, version: null, peak_mb: 1, requests: 1, failed: 0 });
    const got = needs({
      asked: [asked('pending')], overview: overview(3),
      server: { health: health({ database_ms: null, last_minutes: { minutes: 10, requests: 9, failed: 1, slow: 0 }, runs: [broke(2), broke(9)] }), controls: { notice: null, off: ['files', 'new-one'] }, reported: [{ id: 'x', key: null, reports: 1, reported_at: null }] },
    }, NOW);
    expect(got.map((n) => [n.words, n.to, n.filter ?? ''])).toEqual([
      ['The server can’t reach its database.', 'server', ''],
      ['1 request failed in the last 10 minutes.', 'server', ''],
      ['1 shared chat was reported.', 'server', ''],
      ['1 person is waiting for AI credits.', 'requests', ''],
      ['The server broke off once this week.', 'server', ''],
      ['Paused for everybody: making files on Primnox’s computer, new-one.', 'server', ''],
      ['3 people can’t use AI credits now: limit reached, or paused.', 'people', 'paused'],
    ]);
  });
});

describe('the reckoning', () => {
  it('says a change only where there is something to compare with', () => {
    expect([change(5, null), change(0, 0)]).toEqual([null, null]);
    expect([change(5, 4), change(3, 4), change(4, 4), change(4, 0), change(999, 1)].map((c) => c!.words)).toEqual(['25% more than before', '25% less than before', 'the same as before', 'none before', 'many times more']);
  });
  it('puts round numbers beside a chart, none of them half a person', () => {
    expect([0, 1, 2, 3, 7, 73, 1400].map((n) => ticks(n))).toEqual([[0, 1], [0, 1], [0, 1, 2], [0, 2, 4], [0, 5, 10], [0, 50, 100], [0, 1000, 2000]]);
    expect(ticks(0.16, false)).toEqual([0, 0.1, 0.2]);
  });
  it('names as many days as fit, today always', () => {
    expect([...namedDays(7, 480)]).toHaveLength(7);
    for (const [days, room] of [[30, 400], [90, 280], [90, 50]] as const) {
      const named = namedDays(days, room);
      expect(named.has(days - 1)).toBe(true);
      expect(named.size).toBeLessThanOrEqual(Math.max(2, Math.floor(room / 62)));
    }
  });
});

describe('people and activity', () => {
  const h = (n: number) => new Date(NOW - n * 3_600_000).toISOString();
  const p = (email: string, over: Partial<Person>): Person => ({ email, role: null, joined_at: h(500), confirmed: true, last_sign_in_at: null, paused: false, limits: { five_hour_usd: null, week_usd: null, month_usd: null }, turns_7d: 0, last_turn_at: null, notice_seen: false, credit: null, ...over });
  const limit = { month_usd: 0.9, limit_usd: 1, paused_window: 'week' };
  const all = [
    p('b@x.co', { role: 'beta_tester', web_seen_at: h(2), turns_7d: 4, credit: { ...limit, paused_until: h(-1) } }), p('a@x.co', { role: 'admin', pc_seen_at: h(300), credit: { ...limit, month_usd: 0.1, paused_until: h(1) } }),
    p('c@x.co', { joined_at: null, role: 'manager', paused: true }),
  ];
  it('are found by what they are', () => {
    const who = (f: Parameters<typeof inFilter>[1]) => all.filter((x) => inFilter(x, f, NOW)).map((x) => x.email[0]).join('');
    expect([who('all'), who('week'), who('testers'), who('staff'), who('paused'), who('away')]).toEqual(['bac', 'b', 'b', 'ac', 'bc', 'c']);
  });
  it('stand from the most, names from A, and the other way round', () => {
    const order = (...a: Parameters<typeof sorted> extends [unknown, ...infer R] ? R : never) => sorted(all, ...a).map((x) => x.email[0]).join('');
    expect([order('email'), order('email', true), order('used'), order('spent'), order('replies')]).toEqual(['abc', 'cba', 'bac', 'bac', 'bac']);
  });
  it('the log stands under its days, and each change is of a kind', () => {
    const now = new Date(2027, 0, 10, 12);
    const at = (d: number, hour: number) => ({ at: new Date(2027, 0, d, hour).toISOString() });
    expect(byDay([at(10, 9), at(10, 1), at(9, 23), at(3, 5)], now).map(([name, l]) => [name.split(',')[0], l.length])).toEqual([['Today', 2], ['Yesterday', 1], [expect.stringMatching(/Sunday/), 1]]);
    expect(['role.given', 'invited', 'credit.approved', 'chats.opened', 'share.left', 'controls.changed'].map(kindOfAction)).toEqual(['roles', 'roles', 'credits', 'chats', 'chats', 'server']);
  });
});

describe('Overview', () => {
  const days = (n: number): Trends => ({
    days: n as 7, daily: Array.from({ length: n }, (_, i) => ({ day: new Date(NOW - (n - 1 - i) * 86_400_000).toISOString().slice(0, 10), replies: 10, failed: i === 0 ? 4 : 0, people: 2, joined: 0, spend_usd: i < n - 31 ? null : 0.01 })),
    now: { replies: 10 * n, failed: 4, people: 3, joined: 0, spend_usd: 0.3 }, before: { replies: 5 * n, failed: 0, people: 3, joined: 1, spend_usd: null },
  });
  const show = (answers: Record<string, unknown>) => {
    const go = vi.fn();
    const call = vi.fn(async (_m: string, path: string) => {
      if (!(path in answers)) throw new Error('There is nothing there.');
      return answers[path];
    });
    render(<PrimnoxFluentProvider><OverviewTab call={call as never} asked={[asked('pending')]} go={go} /></PrimnoxFluentProvider>);
    return { go, call };
  };

  it('leads to what needs somebody, and shows other days when asked', async () => {
    const { go, call } = show({ '/overview': overview(1), '/server': well, '/trends?days=30': days(30), '/trends?days=90': days(90) });
    await userEvent.click(await screen.findByRole('button', { name: /can’t use AI credits now.*See who/ }));
    expect(go).toHaveBeenCalledWith(expect.objectContaining({ to: 'people', filter: 'paused' }));
    const replies = await screen.findByRole('group', { name: 'Replies' });
    expect(replies).toHaveTextContent('300');
    expect(replies).toHaveTextContent('100% more than before');
    expect(screen.getByRole('group', { name: 'Spent on AI credits' })).toHaveTextContent('Nothing to compare with yet');
    await userEvent.click(screen.getByRole('button', { name: '90 days' }));
    expect(await screen.findByText('Known for the last 31 days')).toBeVisible();
    expect(call).toHaveBeenCalledWith('GET', '/trends?days=90');
    await userEvent.click(screen.getByRole('switch', { name: 'As tables' }));
    expect(within(screen.getByRole('table', { name: 'Spent a day' })).getAllByText('Not known')).toHaveLength(59);
  });
  it('a server from before it shows the days that one gives', async () => {
    show({ '/overview': overview(), '/server': well });
    expect(await screen.findByRole('group', { name: /Replies a day: 3 replies in 14 days/ })).toBeVisible();
    expect(screen.queryByRole('button', { name: '30 days' })).toBeNull();
  });
});

it('a chart is read day by day with the arrow keys', async () => {
  render(<PrimnoxFluentProvider><DayChart title="Replies a day" form="bars" one="replies" say={String} asTable={false} points={[{ day: '2027-01-08', value: 4, failed: 1 }, { day: '2027-01-09', value: null }, { day: '2027-01-10', value: 2 }]} /></PrimnoxFluentProvider>);
  const chart = screen.getByRole('group', { name: /Replies a day: 6 replies in 3 days/ });
  chart.focus();
  const said = () => within(chart).getByRole('status').textContent;
  await userEvent.keyboard('{ArrowLeft}');
  expect(said()).toMatch(/Sunday.*: 2 replies$/);
  await userEvent.keyboard('{ArrowLeft}');
  expect(said()).toMatch(/Saturday.*: not known$/);
  await userEvent.keyboard('{Home}');
  expect(said()).toMatch(/Friday.*: 4 replies, 1 failed$/);
  await userEvent.keyboard('{ArrowLeft}');
  expect(said()).toMatch(/Friday/);
});

/* jsdom lays nothing out, so this looks at how it is written: Admin stood in no frame that scrolls, and what didn't fit the window couldn't be reached. */
it('Admin is in the frame that scrolls', () => {
  const src = readFileSync(resolve(__dirname, '../src/web/AdminView.tsx'), 'utf8');
  const view = src.slice(src.indexOf('export function AdminView()'));
  expect(view.match(/<Page>/g)).toHaveLength(3);
  expect(view).toMatch(/className=\{s\.tabs\}/);
});
