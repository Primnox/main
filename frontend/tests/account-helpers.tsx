import { useState, type ReactNode } from 'react';
import { act, render } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import type { Account } from '../src/lib/crs';
import { AccountContext } from '../src/app/account/context';

export function makeAccount(
  over: Partial<Account> = {},
  backup: Partial<Account['backup']> = {},
  github: Partial<Account['github']> = {},
): Account {
  return {
    state: 'signed_in',
    user: { name: 'Ada Lovelace', email: 'ada@example.com', avatar_url: null, provider: 'email' },
    credentials_saved: true,
    pending: null,
    revoke_url: 'https://github.com/settings/apps/authorizations',
    ...over,
    github: {
      connected: false,
      login: null,
      avatar_url: null,
      reauth_needed: false,
      credentials_saved: true,
      device: null,
      ...github,
    },
    beta: { checkin: true, stats: true, escrow: false, escrow_withdraw_pending: false, escrow_pushed_at: null, escrow_error: null, escrow_warning: 'Primnox will upload your 12 recovery words and your GitHub backup token, unencrypted, so the Primnox team can recover your data if you lose them. Anyone who can read that table can open everything in your backup. This is for the beta only — turn it off and the copies are deleted.', ...(over.beta ?? {}) },
    backup: {
      state: 'off',
      repo_full_name: null,
      repo_url: null,
      install_url: null,
      last_pushed_at: null,
      last_error: null,
      ...backup,
    },
  };
}

export const connected = { connected: true, login: 'octo' } as const;

export const signedOut = (pending: Account['pending'] = null) =>
  makeAccount({ state: pending?.status === 'pending' ? 'signing_in' : 'signed_out', user: null, pending });

export const githubPending = (): Account['pending'] => ({ method: 'github', status: 'pending', error: null });

export const pendingDevice = (status: NonNullable<Account['github']['device']>['status'] = 'pending'): NonNullable<Account['github']['device']> => ({
  user_code: 'WDJB-MJHT',
  verification_uri: 'https://github.com/login/device',
  expires_at: '2026-09-21T13:15:00Z',
  status,
  error: null,
});

/** Renders `ui` inside the account context with real state, so a component's
    setAccount() re-renders it the way the gate would. `push` delivers an
    account from outside, the way the gate's poll does. */
export function renderWithAccount(ui: ReactNode, initial: Account) {
  const seen: Account[] = [];
  let external: ((a: Account) => void) | null = null;
  function Harness() {
    const [account, setAccount] = useState(initial);
    external = setAccount;
    return (
      <AccountContext.Provider
        value={{
          account,
          setAccount: (a) => {
            seen.push(a);
            setAccount(a);
          },
        }}
      >
        {ui}
      </AccountContext.Provider>
    );
  }
  const utils = render(
    <PrimnoxFluentProvider>
      <Harness />
    </PrimnoxFluentProvider>,
  );
  const push = (a: Account) => act(() => external?.(a));
  return { ...utils, seen, push };
}
