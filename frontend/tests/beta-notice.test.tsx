/* What comes with AI credits, on a PC (web/BetaNotice.tsx): said once, before anything about a reply is sent. */
import { afterEach, expect, it, vi } from 'vitest';
import { configure, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { act } from 'react';
import { CREDITS_USED } from '../src/app/account/credits';
import { BetaNotice } from '../src/web/BetaNotice';

/* In jsdom, which has no layout, Fluent can leave an open dialog aria-hidden when the machine is busy (as in admin-view.test.tsx). */
configure({ defaultHidden: true });

const reply = (body: unknown) => new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json' } });
let show = false;
const serve = () => {
  const f = vi.fn(async (_: any, init?: RequestInit) => {
    if (init?.method === 'POST') show = false;
    return reply({ show });
  });
  vi.stubGlobal('fetch', f);
  return f;
};
const told = (f: ReturnType<typeof serve>) => f.mock.calls.filter((c) => c[1]?.method === 'POST').length;
afterEach(() => vi.unstubAllGlobals());

it('comes up the moment AI credits are taken into use, says what is sent and that no words are, and is answered once', async () => {
  show = false;
  const f = serve();
  render(<BetaNotice />);
  await waitFor(() => expect(f).toHaveBeenCalledTimes(1));
  expect(screen.queryByRole('dialog')).toBeNull();
  show = true;
  act(() => void window.dispatchEvent(new Event(CREDITS_USED)));
  const box = await screen.findByRole('alertdialog');
  expect(box).toHaveTextContent('which model, how long it took, how many tokens, and whether it failed. Never what you wrote, and never the answer.');
  expect(box).not.toHaveTextContent('can read your chats'); // the web's condition: a PC's chats are never asked for
  expect(told(f)).toBe(0);
  await userEvent.click(screen.getByRole('button', { name: 'Got it' }));
  expect(told(f)).toBe(1);
  await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
});

it('leads to the switch', async () => {
  show = true;
  const f = serve();
  const onSettings = vi.fn();
  render(<BetaNotice onSettings={onSettings} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Account settings' }));
  expect(onSettings).toHaveBeenCalledOnce();
  expect(told(f)).toBe(1);
});
