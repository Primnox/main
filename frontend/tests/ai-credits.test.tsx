/* Asking for AI credits in Settings (web/BetaCreditSection.tsx), and answering in Admin (web/AdminView.tsx). */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { AdminView } from '../src/web/AdminView';
import { BetaCreditSection } from '../src/web/BetaCreditSection';
import { makeAccount, renderWithAccount } from './account-helpers';

const credits = (over: object = {}) => ({ has: false, paused_until: null, request: null, can_ask: false, in_use: false, ...over });
const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
/** Answers by "METHOD path-ending"; the last one given for a key stays. */
const serve = (routes: Record<string, (body: any) => Response>) => {
  const f = vi.fn(async (url: any, init?: RequestInit) => {
    const key = `${init?.method ?? 'GET'} ${new URL(String(url), 'http://x').pathname}`;
    const hit = Object.keys(routes).find((k) => key.endsWith(k.split(' ')[1]!) && key.startsWith(k.split(' ')[0]!));
    return hit ? routes[hit]!(init?.body ? JSON.parse(String(init.body)) : undefined) : reply({ detail: 'nothing here' }, 404);
  });
  vi.stubGlobal('fetch', f);
  return f;
};
afterEach(() => vi.unstubAllGlobals());

describe('AI credits in Settings', () => {
  it('are asked for with a note, and then waited for', async () => {
    let asked: unknown;
    serve({
      'GET /web/beta-credit': () => reply(credits({ can_ask: true })),
      'POST /web/beta-credit/request': (b) => {
        asked = b;
        return reply(credits({ request: { state: 'pending', at: '2026-12-28T10:00:00Z', answered_at: null } }));
      },
    });
    renderWithAccount(<BetaCreditSection />, makeAccount());
    await userEvent.type(await screen.findByLabelText(/What would you use them for/), 'My thesis');
    await userEvent.click(screen.getByRole('button', { name: 'Ask for AI credits' }));
    expect(await screen.findByText(/You asked on .*The answer will appear here/)).toBeVisible();
    expect(asked).toEqual({ note: 'My thesis' });
    expect(screen.queryByRole('button', { name: /Ask for/ })).toBeNull();
  });

  it('on a break say until when, offer to ask for more, and never an amount', async () => {
    serve({ 'GET /web/beta-credit': () => reply(credits({ has: true, in_use: true, can_ask: true, paused_until: Date.now() + 3_600_000 })) });
    renderWithAccount(<BetaCreditSection />, makeAccount());
    expect(await screen.findByText(/are paused/)).toHaveTextContent(/use them again (\w+ )?\d/);   // with the day, when an hour from now is tomorrow
    expect(screen.getByRole('button', { name: 'Ask for more' })).toBeEnabled();
    expect(document.body.textContent).not.toContain('$');
  });

  it('an admin’s own break has no made-up date', async () => {
    serve({ 'GET /web/beta-credit': () => reply(credits({ has: true, in_use: true, paused_until: Date.UTC(3000, 0, 1) })) });
    renderWithAccount(<BetaCreditSection />, makeAccount());
    expect(await screen.findByText(/The Primnox team will turn them back on/)).toBeVisible();
    expect(document.body.textContent).not.toContain('3000');
  });

  it('show nothing when Primnox’s server has nothing to say', async () => {
    const f = serve({ 'GET /web/beta-credit': () => reply(credits()) });
    renderWithAccount(<BetaCreditSection />, makeAccount());
    await waitFor(() => expect(f).toHaveBeenCalled());
    expect(screen.queryByText('AI credits')).toBeNull();
  });
});

describe('answering in Admin', () => {
  const row = (over: object) => ({ id: 'a', email: 'sam@example.com', kind: 'first', note: 'My thesis', state: 'pending', at: new Date().toISOString(), joined_at: null, answered_at: null, answered_by: null, ...over });
  const open = async (role: string, rows: object[], answered: (b: any) => Response) => {
    const list = [...rows] as any[];
    serve({
      'GET /web/admin/me': () => reply({ role, email: 'boss@example.com' }),
      'GET /web/admin/requests': () => reply({ requests: list }),
      'POST /web/admin/requests/a': (b) => {
        const r = answered(b);
        if (r.ok) Object.assign(list[0], { state: b.approve ? 'approved' : 'declined', answered_by: 'boss@example.com', answered_at: new Date().toISOString() });
        return r;
      },
    });
    renderWithAccount(<AdminView />, makeAccount());
    await userEvent.click(await screen.findByRole('tab', { name: /Requests/ }));
  };

  it('counts who is waiting, and one press gives credits', async () => {
    const said: unknown[] = [];
    await open('admin', [row({})], (b) => (said.push(b), reply({ ok: true })));
    expect(screen.getByRole('tab', { name: 'Requests (1)' })).toBeVisible();
    const card = screen.getByRole('group', { name: 'Request from sam@example.com' });
    expect(within(card).getByText('My thesis')).toBeVisible();
    await userEvent.click(within(card).getByRole('button', { name: 'Yes, give credits' }));
    expect(await screen.findByText(/sam@example.com: yes, by boss@example.com/)).toBeVisible();
    expect(screen.getByText('Nobody is waiting.')).toBeVisible();
    expect(said).toEqual([{ approve: true }]);
  });

  it('a manager can say no to “more”, and only an admin yes', async () => {
    await open('manager', [row({ kind: 'more' })], () => reply({ ok: true }));
    const card = await screen.findByRole('group', { name: 'Request from sam@example.com' });
    expect(within(card).getByRole('button', { name: 'Yes, double their limits' })).toBeDisabled();
    expect(within(card).getByRole('button', { name: 'No' })).toBeEnabled();
    expect(within(card).getByText(/only admins can give more/)).toBeVisible();
  });

  it('an answer that did not go through is said, and they are still waiting', async () => {
    await open('admin', [row({})], () => reply({ detail: 'They couldn’t be given just now, so the request is still open. Try again in a minute.' }, 502));
    await userEvent.click(screen.getByRole('button', { name: 'Yes, give credits' }));
    expect(await screen.findByText(/still open/)).toBeVisible();
    expect(screen.getByRole('tab', { name: 'Requests (1)' })).toBeVisible();
  });
});
