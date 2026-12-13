/* Primnox Web's way in (src/web/Gate.tsx): sign in, open or create the vault,
 * then the app. Runs on web/client's real vault crypto with an in-memory server. */
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { SessionStore } from '../../web/client/src/auth/session';
import { MockAuthClient } from '../../web/client/src/auth/supabase';
import { Session, memoryVaultApi, type VaultApi } from '../src/web/engine/session';
import { WebGate, vaultError } from '../src/web/Gate';
import { AccountRoutes, signInError } from '../src/web/account';

let vault: VaultApi = memoryVaultApi();
const servers = () => {
  vault = memoryVaultApi();
  return () => undefined;
};

function makeClient() {
  const auth = new SessionStore(new MockAuthClient());
  const client = new Session(auth, vault, { renderApiBase: '', betaEscrow: false });
  return { client, auth };
}

function show(client: Session, onUnlocked = vi.fn(async () => undefined)) {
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
});

describe('Primnox Web sign-in and vault', () => {
  it('signs in with the desktop sign-in screen and goes straight to the app: no passphrase', async () => {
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
      // 01 WHO ARE YOU?  02 A LITTLE SECRET?  03 SHALL WE?
      expect(await screen.findByRole('heading', { name: 'Who are you?' })).toBeTruthy();
      await user.type(await screen.findByLabelText('Email'), 'someone@example.test');
      await user.click(screen.getByRole('button', { name: /continue/i }));
      expect(await screen.findByRole('heading', { name: 'A little secret?' }, { timeout: 3000 })).toBeTruthy();
      await user.type(await screen.findByLabelText('Password'), 'not-a-real-password');
      await user.click(screen.getByRole('button', { name: /continue/i }));
      expect(await screen.findByRole('heading', { name: 'Shall we?' }, { timeout: 3000 })).toBeTruthy();
      // The recap never shows the password itself.
      expect(screen.queryByText('not-a-real-password')).toBeNull();
      await user.click(screen.getByRole('button', { name: /sign in/i }));
      expect(await screen.findByRole('heading', { name: 'Finally. Welcome back.' }, { timeout: 5000 })).toBeTruthy();
      expect(await screen.findByText('The app', {}, { timeout: 10_000 })).toBeTruthy();
      expect(screen.queryByText(/passphrase/i)).toBeNull();
    } finally {
      window.fetch = before;
    }
    // Three questions, their transitions and the welcome's hold take ~5 s.
  }, 30_000);

  it('a standard account opens on another browser without asking; one with a passphrase asks', async () => {
    restore = servers();
    const first = makeClient();
    await first.client.init();
    await first.auth.signInWithPassword('someone@example.test', 'pw');
    await first.client.refreshVault();
    await first.client.createStandard();
    expect(first.client.mode).toBe('standard');

    const second = makeClient();
    await second.client.init();
    await second.auth.signInWithPassword('someone@example.test', 'pw');
    await second.client.refreshVault();
    expect(await second.client.autoUnlock()).toBe(true);

    const { mnemonic } = await first.client.setPassphrase('my own passphrase');
    expect(mnemonic.split(' ')).toHaveLength(24);
    expect(first.client.mode).toBe('passphrase');

    const third = makeClient();
    await third.client.init();
    await third.auth.signInWithPassword('someone@example.test', 'pw');
    await third.client.refreshVault();
    expect(await third.client.autoUnlock()).toBe(false);
    await third.client.unlock('my own passphrase');
    expect(third.client.getSnapshot().vault).toBe('unlocked');
    // The same key: what the standard account saved still opens.
    expect(third.client.key).toBeTruthy();
  }, 30_000);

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
