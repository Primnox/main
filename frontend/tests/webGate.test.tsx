/* Primnox Web's way in (src/web/Gate.tsx): sign in, open or create the vault,
 * then the app. Runs on web/client's real vault crypto with an in-memory server. */
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PrimnoxClient } from '../../web/client/src/client';
import { SessionStore } from '../../web/client/src/auth/session';
import { MockAuthClient } from '../../web/client/src/auth/supabase';
import { MockTransport } from '../../web/client/src/runtime/transport';
import { MockRealtimeSource } from '../../web/client/src/runtime/realtime';
import { LocalStore } from '../../web/client/src/storage/idb';
import { WebGate, vaultError } from '../src/web/Gate';
import { AccountRoutes, signInError } from '../src/web/account';

let vault: unknown = null;
function servers() {
  const realFetch = window.fetch;
  window.fetch = (async (url: RequestInfo | URL, init?: RequestInit) => {
    const u = String(url);
    const method = init?.method ?? 'GET';
    if (u.endsWith('/vault') && method === 'GET') return new Response(JSON.stringify(vault), { status: 200 });
    if (u.endsWith('/vault') && method === 'POST') {
      vault = JSON.parse(init!.body as string);
      return new Response('{}', { status: 200 });
    }
    return new Response('{}', { status: 404 });
  }) as typeof fetch;
  return () => (window.fetch = realFetch);
}

function makeClient() {
  const transport = new MockTransport();
  const realtime = new MockRealtimeSource();
  transport.pipeTo(realtime);
  const auth = new SessionStore(new MockAuthClient());
  const client = new PrimnoxClient({
    config: { renderApiBase: 'https://render.test', githubAppSlug: 'primnox-data', systemPrompt: 'sys' },
    auth,
    transport,
    realtime,
    store: new LocalStore(),
  });
  return { client, auth };
}

function show(client: PrimnoxClient, onUnlocked = vi.fn(async () => undefined)) {
  render(
    <FluentProvider theme={webDarkTheme}>
      <WebGate client={client} onUnlocked={onUnlocked}>
        <p>The app</p>
      </WebGate>
    </FluentProvider>,
  );
  return onUnlocked;
}

let restore: (() => void) | null = null;
afterEach(() => {
  restore?.();
  restore = null;
  vault = null;
});

describe('Primnox Web sign-in and vault', () => {
  it('signs in with the desktop sign-in screen, then asks for a new passphrase', async () => {
    restore = servers();
    const { client, auth } = makeClient();
    const before = window.fetch;
    // Under vitest the interface's API address isn't the web build's, so hand
    // its /account requests to the sign-in routes directly.
    const routes = new AccountRoutes(auth);
    window.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), window.location.href);
      if (!url.pathname.startsWith('/account')) return before(input, init);
      const { status, json } = await routes.handle(init?.method ?? 'GET', url, init?.body ? JSON.parse(String(init.body)) : undefined);
      return new Response(JSON.stringify(json), { status, headers: { 'Content-Type': 'application/json' } });
    }) as typeof fetch;
    try {
      await client.init();
      show(client);
      const user = userEvent.setup();
      await user.type(await screen.findByLabelText('Email'), 'someone@example.test');
      await user.type(screen.getByLabelText('Password'), 'not-a-real-password');
      await user.click(screen.getByRole('button', { name: 'Sign in' }));
      expect(await screen.findByText('Lock your chats with a passphrase')).toBeTruthy();
    } finally {
      window.fetch = before;
    }
  });

  it('creating a vault shows the 24 recovery words before the app', async () => {
    restore = servers();
    const { client, auth } = makeClient();
    await client.init();
    await auth.signInWithPassword('someone@example.test', 'pw');
    const onUnlocked = show(client);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/^Passphrase/), 'a long passphrase');
    await user.type(screen.getByLabelText(/^Type it again/), 'a long passphrase');
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    expect(await screen.findByText('Write down these 24 words now', {}, { timeout: 10_000 })).toBeTruthy();
    expect(screen.getAllByRole('listitem')).toHaveLength(24);
    expect(onUnlocked).not.toHaveBeenCalled();
  }, 20_000);

  it('a wrong passphrase says so; the right one opens the app', async () => {
    restore = servers();
    const first = makeClient();
    await first.client.init();
    await first.auth.signInWithPassword('someone@example.test', 'pw');
    await first.client.refreshVault();
    await first.client.createVault('the right passphrase');

    const { client, auth } = makeClient();
    await client.init();
    await auth.signInWithPassword('someone@example.test', 'pw');
    const onUnlocked = show(client);
    const user = userEvent.setup();
    const field = await screen.findByLabelText('Passphrase');
    await user.type(field, 'not it');
    await user.click(screen.getByRole('button', { name: 'Unlock' }));
    expect(await screen.findByText(/doesn’t unlock this account/, {}, { timeout: 10_000 })).toBeTruthy();

    await user.clear(field);
    await user.type(field, 'the right passphrase');
    await user.click(screen.getByRole('button', { name: 'Unlock' }));
    expect(await screen.findByText('The app', {}, { timeout: 10_000 })).toBeTruthy();
    expect(onUnlocked).toHaveBeenCalledTimes(1);
  }, 30_000);
});

describe('sentences', () => {
  it('turns Supabase and vault failures into something to act on', () => {
    expect(signInError(new Error('Invalid login credentials'))).toMatch(/don’t match an account/);
    expect(signInError(new TypeError('Failed to fetch'))).toMatch(/couldn’t reach the sign-in service/);
    expect(vaultError(new DOMException('', 'OperationError'))).toMatch(/doesn’t unlock this account/);
    expect(vaultError(new TypeError('Failed to fetch'))).toMatch(/couldn’t reach its server/);
  });
});
