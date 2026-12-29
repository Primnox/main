/* The admin dashboard (web/AdminView.tsx): one screen for the web and the desktop app, and one picture of a person. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { AdminView } from '../src/web/AdminView';
import type { Person, PersonDetail } from '../src/web/admin';
import { amount, didWhat, everyDay, lastUsed, shortModel } from '../src/web/adminWords';

const ago = (h: number) => new Date(Date.now() - h * 3_600_000).toISOString();
const PC = 'Primnox desktop 2.0.0-alpha.7 · Windows 11';
const sam: Person = {
  email: 'sam@example.com', role: 'beta_tester', joined_at: ago(2000), confirmed: true, last_sign_in_at: ago(1990), paused: false,
  limits: { five_hour_usd: null, week_usd: null, month_usd: null }, turns_7d: 12, last_turn_at: ago(30), notice_seen: true,
  places: ['desktop', 'web'], web_seen_at: ago(50), pc_seen_at: ago(3), pc: PC,
  credit: { month_usd: 0.4, limit_usd: 1, paused_until: null, paused_window: null },
};
const detail = (over: Partial<PersonDetail> = {}): PersonDetail => ({ person: sam, usage: null, turns: [], log: [], pcs: [{ label: PC, last_seen_at: ago(3) }], can_read_chats: false, ...over });

let asked: { key: string; body: any }[] = [];
let answers: Record<string, () => Response | Promise<Response>> = {};
const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
beforeEach(() => {
  asked = [];
  answers = {
    'GET /me': () => reply({ role: 'admin', email: 'boss@example.com' }),
    'GET /requests': () => reply({ requests: [] }),
    'GET /people': () => reply({ people: [sam] }),
    'GET /people/sam%40example.com': () => reply(detail()),
  };
  vi.stubGlobal('fetch', vi.fn(async (url: any, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${new URL(String(url), 'http://x').pathname.replace('/web/admin', '')}`;
    asked.push({ key, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    return answers[key]?.() ?? reply({ detail: 'nothing here' }, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

const open = async (tab?: string) => {
  render(<FluentProvider theme={webDarkTheme}><AdminView /></FluentProvider>);
  if (tab) await userEvent.click(await screen.findByRole('tab', { name: tab }));
};
const panel = async () => {
  await open('People');
  await userEvent.click(await screen.findByRole('button', { name: 'sam@example.com' }));
  return within(await screen.findByRole('dialog'));
};
const changes = () => asked.filter((a) => !a.key.startsWith('GET'));

describe('one picture of a person', () => {
  it('the list says when they last used it anywhere, and the panel each place', async () => {
    const p = await panel();
    expect(within(screen.getByRole('table', { name: 'People', hidden: true })).getByText('3 h ago')).toHaveTextContent('3 h ago · PC and web');
    expect(await p.findByText(new RegExp(`On a PC: ${PC}, last used 3 h ago`))).toBeVisible();
    expect(p.getByText(/On the web: last used .*, with AI credits/)).toBeVisible();
    expect(p.getByText(/What they write in the desktop app stays on their PC/)).toBeVisible();
  });

  it('Overview counts a person who uses both once, and says which versions run', async () => {
    answers['GET /overview'] = () => reply({
      people: { accounts: 9, confirmed: 9, signed_in_7d: 2, used_7d: 5, web_7d: 4, pc_7d: 3, chatting_7d: 2, admins: 1, managers: 0, testers: 2, waiting: 0, paused_now: 0 },
      spend: { today_usd: 0, week_usd: 0, month_usd: 0 }, replies_7d: { turns: 0, failed: 0, first_token_ms: null, total_ms: null, input_tokens: 0, output_tokens: 0 },
      models: [], daily: [], builds: [{ label: PC, pcs: 2 }],
    });
    await open();
    expect(await screen.findByText('4 on the web · 3 on a PC')).toBeVisible();
    expect(within(screen.getByRole('table', { name: /Versions on people/ })).getByText(PC)).toBeVisible();
    expect(document.body.textContent).not.toMatch(/beta credit/i);
  });

  it('a server from before this still has an Admin', async () => {
    const { places: _a, web_seen_at: _b, pc_seen_at: _c, pc: _d, ...old } = sam;
    answers['GET /people'] = () => reply({ people: [old] });
    answers['GET /people/sam%40example.com'] = () => reply({ ...detail(), pcs: undefined, person: old });
    const p = await panel();
    expect(await p.findByText(/last signed in/)).toBeVisible();
    expect(p.queryByText('Where they use it')).toBeNull();
  });
});

describe('changing something', () => {
  it('says that it is being done, beside the button, until it is', async () => {
    let done = (_: Response) => undefined as void;
    answers['PUT /people/sam%40example.com/credit'] = () => new Promise<Response>((r) => (done = r));
    const p = await panel();
    await userEvent.click(await p.findByRole('switch', { name: 'AI credits on' }));
    expect(await p.findByRole('status')).toHaveTextContent('Pausing them, on the web and on their PC…');
    expect(p.getByRole('button', { name: 'Save limits' })).toBeDisabled();
    done(reply({ ok: true }));
    expect(await p.findByText('Their AI credits are paused.')).toBeVisible();
    expect(p.queryByRole('status')).toBeNull();
  });

  it('a limit that isn’t one is refused, not saved as the default', async () => {
    answers['PUT /people/sam%40example.com/credit'] = () => reply({ ok: true });
    const p = await panel();
    const month = await p.findByRole('textbox', { name: 'Month' });
    await userEvent.type(month, 'two');
    await userEvent.click(p.getByRole('button', { name: 'Save limits' }));
    expect(await p.findByText(/“two” can’t be a limit/)).toBeVisible();
    expect(changes()).toEqual([]);
    await userEvent.clear(month);
    await userEvent.type(month, '1,50');
    await userEvent.click(p.getByRole('button', { name: 'Save limits' }));
    expect(await p.findByText('Their limits are saved.')).toBeVisible();
    expect(changes()[0]!.body).toEqual({ limits: { five_hour_usd: null, week_usd: null, month_usd: 1.5 } });
  });

  /* Two tests, not one: with the other suites beside it, both ways through the menu took 5.3 s and ran into the 5 s a test has. */
  const takeAway = async () => {
    answers['PUT /people/sam%40example.com'] = () => reply({ role: null });
    await open('People');
    await userEvent.click(await screen.findByRole('combobox', { name: 'Role for sam@example.com' }));
    await userEvent.click(await screen.findByRole('option', { name: 'No role' }));
    return within(await screen.findByRole('dialog', { name: 'Take their role away?' }));
  };
  it('taking a role away asks first, and Cancel changes nothing', async () => {
    await userEvent.click((await takeAway()).getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(changes()).toEqual([]);
  });
  it('and a yes takes it, and says what else went', async () => {
    await userEvent.click((await takeAway()).getByRole('button', { name: 'Take it away' }));
    expect(await screen.findByText(/has no role now. Their AI credits are switched off/)).toBeVisible();
    expect(changes()).toEqual([{ key: 'PUT /people/sam%40example.com', body: { role: null } }]);
  });

  it('is read again when the window is come back to', async () => {
    await open('People');
    await screen.findByRole('button', { name: 'sam@example.com' });
    const before = asked.filter((a) => a.key === 'GET /people').length;
    window.dispatchEvent(new Event('focus'));
    await waitFor(() => expect(asked.filter((a) => a.key === 'GET /people').length).toBe(before + 1));
  });
});

describe('the words', () => {
  it('a limit: an amount, empty for the default, and nothing else', () => {
    expect([amount(''), amount(' 0.3 '), amount('$2'), amount('1,5'), amount('100')]).toEqual([null, 0.3, 2, 1.5, 100]);
    for (const no of ['0', '0.001', '-1', '101', 'lots', '1,000.5']) expect(() => amount(no)).toThrow(/can’t be a limit/);
  });

  it('a day without a reply is a day too', () => {
    const days = everyDay([{ day: '2026-12-25', turns: 3, failed: 1 }], Date.UTC(2026, 11, 29, 7));
    expect([days.length, days[0]!.day, days[13]!.day]).toEqual([14, '2026-12-16', '2026-12-29']);
    expect(days.filter((d) => d.turns)).toEqual([{ day: '2026-12-25', turns: 3, failed: 1 }]);
    expect([shortModel('deepseek/some-flash'), shortModel('llama3:8b')]).toEqual(['some-flash', 'llama3:8b']);
  });

  it('last used is the latest of any place, a reply included', () => {
    expect(lastUsed(sam)).toEqual({ at: sam.pc_seen_at, where: 'PC and web' });
    expect(lastUsed({ ...sam, last_turn_at: ago(1) })!.where).toBe('PC and web');
    expect(lastUsed({ ...sam, web_seen_at: null, pc_seen_at: null })).toEqual({ at: sam.last_sign_in_at, where: '' });
    expect(lastUsed({ ...sam, web_seen_at: null, pc_seen_at: null, last_sign_in_at: null })).toBeNull();
  });

  it('the log says what was changed, not only that something was', () => {
    const said = (action: string, d: Record<string, unknown> | null = null) => didWhat({ action, detail: d });
    expect(said('role.changed', { from: 'beta_tester', to: 'manager' })).toBe('changed the role from beta tester to manager');
    expect(said('role.removed', { from: 'manager' })).toBe('took away the role manager');
    expect(said('credit.changed', { paused: true })).toBe('paused the AI credits');
    expect(said('credit.changed', { five_hour_usd: 0.3, week_usd: null, month_usd: 2 })).toBe('set the limits: 5 hours $0.30, 7 days default, month $2.00');
    expect(said('invited', { role: 'admin' })).toBe('invited as admin');
    expect(said('credit.approved', { kind: 'more' })).toBe('doubled the limits, as asked');
    expect(said('something.new')).toBe('something.new');
  });
});
