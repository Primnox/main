/* Primnox Web's way in (src/web/Gate.tsx): sign in, open or create the vault,
 * then the app. Runs on web/client's real vault crypto with an in-memory server. */
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { SessionStore } from '../../web/client/src/auth/session';
import { MockAuthClient } from '../../web/client/src/auth/supabase';
import { Session, memoryVaultApi, type VaultApi } from '../src/web/engine/session';
import { WebGate, readRecovery, startOverError, vaultError, type Recovery } from '../src/web/Gate';
import { AccountRoutes, signInError } from '../src/web/account';

let vault: VaultApi = memoryVaultApi();
const servers = () => {
  vault = memoryVaultApi();
  return () => undefined;
};

function makeClient(more: Partial<ConstructorParameters<typeof Session>[2]> = {}) {
  const auth = new SessionStore(new MockAuthClient());
  const client = new Session(auth, vault, { renderApiBase: '', betaEscrow: false, ...more });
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
    // jsdom has no layout, so a quarter of a second in, Fluent takes the open window for one nobody sees, and hides it.
    await user.click(screen.getByRole('button', { name: 'Delete my account', hidden: true }));
    expect(onDelete).toHaveBeenCalledWith('someone@example.test');
  }, 30_000);

  it('a window opened as the locked screen appears keeps the focus', async () => {
    restore = servers();
    const first = makeClient();
    await first.client.init();
    await first.auth.signInWithPassword('someone@example.test', 'pw');
    await first.client.refreshVault();
    await first.client.createVault('a passphrase nobody remembers');
    const { client, auth } = makeClient();
    await client.init();
    await auth.signInWithPassword('someone@example.test', 'pw');
    render(
      <FluentProvider theme={webDarkTheme}>
        <WebGate client={client} onUnlocked={async () => undefined} onDelete={async () => undefined}>
          <p>The app</p>
        </WebGate>
      </FluentProvider>,
    );
    await screen.findByLabelText('Passphrase');
    fireEvent.click(screen.getByRole('button', { name: 'Delete account' }));
    // The passphrase box takes the focus a quarter of a second after it appears.
    await new Promise((r) => setTimeout(r, 500));
    expect(document.activeElement?.closest('[role="dialog"]')).toBeTruthy();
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

describe('starting over, with the passphrase and the words both lost', () => {
  async function locked(more?: Parameters<typeof makeClient>[0]) {
    restore = servers();
    const first = makeClient();
    await first.client.init();
    await first.auth.signInWithPassword('someone@example.test', 'pw');
    await first.client.refreshVault();
    await first.client.createVault('a passphrase nobody knows any more');
    const second = makeClient(more);
    await second.client.init();
    await second.auth.signInWithPassword('someone@example.test', 'pw');
    return { first: first.client, client: second.client };
  }
  const toTheCard = async (user: ReturnType<typeof userEvent.setup>) => {
    await user.click(await screen.findByRole('button', { name: 'Use your recovery words' }));
    await user.click(screen.getByRole('button', { name: 'I’ve lost both' }));
  };

  it('deletes only once it is typed, then opens an empty account without a passphrase', async () => {
    const order: string[] = [];
    const { first, client } = await locked({ emptyFiles: async () => void order.push('files'), forgetHere: async (uid) => void order.push(`here ${uid}`) });
    const all = vi.spyOn(vault, 'deleteAll');
    const onUnlocked = show(client);
    const user = userEvent.setup();
    await toTheCard(user);
    expect(screen.getByRole('heading', { name: 'Start over.' })).toBeTruthy();
    expect(document.body.textContent).toMatch(/deletes every chat, project, artifact, file and memory in Primnox Web.*can’t be undone/);
    const go = screen.getByRole('button', { name: 'Delete everything' }) as HTMLButtonElement;
    expect(go.disabled).toBe(true);
    const field = screen.getByLabelText(/Type “start over”/);
    await user.type(field, 'start{Enter}');
    expect(all).not.toHaveBeenCalled();
    await user.type(field, ' Over');
    await user.click(go);
    expect(await screen.findByText('The app', {}, { timeout: 10_000 })).toBeTruthy();
    expect(onUnlocked).toHaveBeenCalledTimes(1);
    expect(all).toHaveBeenCalledTimes(1);
    expect(order).toEqual(['files', `here ${client.userId}`]);
    expect(client.mode).toBe('standard');
    // The browser where it is still open finds out; this one, and any that signs in now, is on the new vault.
    expect(await first.startedOver()).toBe(true);
    expect(await client.startedOver()).toBe(false);
  }, 30_000);

  it('says what went wrong, keeps the account, and can be asked again', async () => {
    let broken = true;
    const { client } = await locked({ emptyFiles: async () => { if (broken) throw new Error('storage list 500'); } });
    const all = vi.spyOn(vault, 'deleteAll');
    show(client);
    const user = userEvent.setup();
    await toTheCard(user);
    await user.type(screen.getByLabelText(/Type “start over”/), 'start over');
    await user.click(screen.getByRole('button', { name: 'Delete everything' }));
    expect(await screen.findByText(/That didn’t finish, so some of it is still there/)).toBeTruthy();
    expect(all).not.toHaveBeenCalled();
    expect(client.getSnapshot().vault).toBe('locked');
    broken = false;
    await user.click(screen.getByRole('button', { name: 'Delete everything' }));
    expect(await screen.findByText('The app', {}, { timeout: 10_000 })).toBeTruthy();
  }, 30_000);

  it('can be left again, and the server’s own sentence is said as it is', async () => {
    const { client } = await locked();
    show(client);
    const user = userEvent.setup();
    await toTheCard(user);
    await user.click(screen.getByRole('button', { name: 'Go back' }));
    expect(screen.getByRole('button', { name: 'I’ve lost both' })).toBeTruthy();
    const said = 'Some of your data couldn’t be deleted, so your vault is still here. Try again in a minute.';
    expect(startOverError(new Error(said))).toBe(said);
    expect(startOverError(new TypeError('Failed to fetch'))).toMatch(/Check your connection/);
  }, 30_000);

  it('a passphrase that was only changed is no start over', async () => {
    const { first, client } = await locked();
    await client.refreshVault();
    await client.unlock('a passphrase nobody knows any more');
    expect(await first.startedOver()).toBe(false);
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
    expect(await screen.findByRole('heading', { name: 'Choose a new password.' })).toBeTruthy();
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
