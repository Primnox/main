/* Primnox Web's way in (src/web/Gate.tsx): sign in, open or create the vault,
 * then the app. Runs on web/client's real vault crypto with an in-memory server. */
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { SessionStore } from '../../web/client/src/auth/session';
import { MockAuthClient } from '../../web/client/src/auth/supabase';
import { Session, memoryVaultApi, type VaultApi } from '../src/web/engine/session';
import { WebGate, readRecovery, vaultError, type Recovery } from '../src/web/Gate';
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
      // The desktop's sign-in, email and password on one form; then Welcome back.
      expect(await screen.findByRole('heading', { name: 'Sign in to Primnox' })).toBeTruthy();
      expect(document.body.textContent).toContain('Make slides from my notes');
      expect(screen.queryByRole('button', { name: /GitHub/ })).toBeNull();   // not set up for the web yet
      await user.type(await screen.findByLabelText('Email'), 'someone@example.test');
      await user.type(screen.getByLabelText('Password'), 'not-a-real-password');
      expect(screen.queryByText('not-a-real-password')).toBeNull();
      await user.click(screen.getByRole('button', { name: 'Sign in' }));
      expect(await screen.findByRole('heading', { name: 'Welcome back.' }, { timeout: 5000 })).toBeTruthy();
      expect(await screen.findByText('The app', {}, { timeout: 10_000 })).toBeTruthy();
      expect(screen.queryByText(/passphrase/i)).toBeNull();
    } finally {
      window.fetch = before;
    }
    // The welcome's hold and the push into the app take a few seconds.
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

  it('somebody who has forgotten both can still delete the account, and start over', async () => {
    restore = servers();
    const first = makeClient();
    await first.client.init();
    await first.auth.signInWithPassword('someone@example.test', 'pw');
    await first.client.refreshVault();
    await first.client.createVault('a passphrase nobody remembers');

    const { client, auth } = makeClient();
    await client.init();
    await auth.signInWithPassword('someone@example.test', 'pw');
    const onDelete = vi.fn(async () => undefined);
    render(
      <FluentProvider theme={webDarkTheme}>
        <WebGate client={client} onUnlocked={async () => undefined} onDelete={onDelete}>
          <p>The app</p>
        </WebGate>
      </FluentProvider>,
    );
    const user = userEvent.setup();
    await screen.findByLabelText('Passphrase');
    await user.click(screen.getByRole('button', { name: 'Delete account' }));
    await user.type(await screen.findByLabelText('Type someone@example.test to delete it'), 'someone@example.test');
    await user.click(screen.getByRole('button', { name: 'Delete my account' }));
    expect(onDelete).toHaveBeenCalledWith('someone@example.test');
  }, 30_000);

  it('says over the sign-in that an account is deleted', async () => {
    const { client } = makeClient();
    await client.init();
    render(
      <FluentProvider theme={webDarkTheme}>
        <WebGate client={client} onUnlocked={async () => undefined} said="Your account is deleted.">
          <p>The app</p>
        </WebGate>
      </FluentProvider>,
    );
    expect(await screen.findByText('Your account is deleted.')).toBeTruthy();
  });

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


describe('Forgot your password?', () => {
  function showWith(mock: MockAuthClient, recovery?: Recovery) {
    restore = servers();
    const auth = new SessionStore(mock);
    const client = new Session(auth, vault, { renderApiBase: '', betaEscrow: false });
    render(
      <FluentProvider theme={webDarkTheme}>
        <WebGate client={client} onUnlocked={async () => undefined} recovery={recovery}>
          <p>The app</p>
        </WebGate>
      </FluentProvider>,
    );
    return client;
  }

  it('reads a reset link, and one that failed', () => {
    expect(readRecovery({ search: '?reset=1', hash: '#access_token=x&type=recovery' })).toEqual({ active: true, expired: false });
    expect(readRecovery({ search: '?reset=1', hash: '#error=access_denied&error_code=otp_expired' })).toEqual({ active: true, expired: true });
    expect(readRecovery({ search: '', hash: '' })).toEqual({ active: false, expired: false });
  });

  it('asks for a reset email and says the same thing whether or not the account exists', async () => {
    const mock = new MockAuthClient();
    const client = showWith(mock);
    await client.init();
    const user = userEvent.setup();
    // Without an email first, it says what to do.
    await user.click(await screen.findByRole('button', { name: 'Forgot your password?' }));
    expect(await screen.findByText(/Type your email above first/)).toBeTruthy();
    expect(mock.resets).toEqual([]);
    await user.type(screen.getByLabelText('Email'), 'someone@example.test');
    await user.click(screen.getByRole('button', { name: 'Forgot your password?' }));
    expect(await screen.findByText(/^If there\u2019s a Primnox account for someone@example\.test,/)).toBeTruthy();
    expect(mock.resets).toEqual(['someone@example.test']);
    await user.click(screen.getByRole('button', { name: 'Send the link again' }));
    expect(await screen.findByText('Sent again.')).toBeTruthy();
  }, 15_000);

  it('back from the email: choose a new secret, then the app', async () => {
    const mock = new MockAuthClient({ userId: 'u1', email: 'me@example.test', accessToken: 't', expiresAt: Math.floor(Date.now() / 1000) + 3600 });
    const client = showWith(mock, { active: true, expired: false });
    await client.init();
    const user = userEvent.setup();
    expect(await screen.findByRole('heading', { name: 'Choose a new secret.' })).toBeTruthy();
    const box = await screen.findByLabelText('New password');
    await user.type(box, 'short');
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    expect(await screen.findByText(/Use at least 8 characters\./)).toBeTruthy();
    await user.type(box, '-but-longer-now');
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    expect(await screen.findByRole('heading', { name: 'Welcome back.' }, { timeout: 5000 })).toBeTruthy();
    expect(mock.passwords).toEqual(['short-but-longer-now']);
    expect(await screen.findByText('The app', {}, { timeout: 10_000 })).toBeTruthy();
  }, 30_000);

  it('a link that expired says so on the sign-in', async () => {
    const client = showWith(new MockAuthClient(), { active: true, expired: true });
    await client.init();
    expect(await screen.findByText(/That link has expired or was already used/)).toBeTruthy();
    expect(await screen.findByRole('heading', { name: 'Sign in to Primnox' })).toBeTruthy();
  }, 15_000);
});

describe('the web sign-in, laid out as the desktop one', () => {
  it('a wrong password and a missing account read the same, and the password is cleared', async () => {
    restore = servers();
    const { client } = makeClient();
    await client.init();
    vi.spyOn(client.auth, 'signInWithPassword').mockRejectedValue(new Error('Invalid login credentials'));
    show(client);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Email'), 'nobody@example.test');
    await user.type(screen.getByLabelText('Password'), 'guess');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText('That email and password don\u2019t match. Try again.')).toBeTruthy();
    expect((screen.getByLabelText('Password') as HTMLInputElement).value).toBe('');
  });

  it('making an account asks for 8 characters before sending anything', async () => {
    restore = servers();
    const { client } = makeClient();
    await client.init();
    const up = vi.spyOn(client.auth, 'signUpWithPassword');
    show(client);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Create an account' }));
    expect(screen.getByRole('heading', { name: 'Create your Primnox account' })).toBeTruthy();
    await user.type(screen.getByLabelText('Email'), 'new@example.test');
    await user.type(screen.getByLabelText(/^Password/), 'short');
    await user.click(screen.getByRole('button', { name: 'Create account' }));
    expect(await screen.findByText(/Use at least 8 characters/)).toBeTruthy();
    expect(up).not.toHaveBeenCalled();
  });
});
