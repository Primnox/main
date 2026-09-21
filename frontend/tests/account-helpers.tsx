import { useState, type ReactNode } from 'react';
import { render } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import type { Account } from '../src/lib/crs';
import { AccountContext } from '../src/app/account/context';

export function makeAccount(over: Partial<Account> = {}, backup: Partial<Account['backup']> = {}): Account {
  return {
    state: 'signed_in',
    user: { login: 'octo', name: 'Octo Cat', avatar_url: null },
    reauth_needed: false,
    credentials_saved: true,
    device: null,
    revoke_url: 'https://github.com/settings/apps/authorizations',
    ...over,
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

export const signedOut = (device: Account['device'] = null) =>
  makeAccount({ state: device?.status === 'pending' ? 'signing_in' : 'signed_out', user: null, device });

export const pendingDevice = (status: NonNullable<Account['device']>['status'] = 'pending'): NonNullable<Account['device']> => ({
  user_code: 'WDJB-MJHT',
  verification_uri: 'https://github.com/login/device',
  expires_at: '2026-09-21T13:15:00Z',
  status,
  error: null,
});

/** Renders `ui` inside the account context with real state, so a component's
    setAccount() re-renders it the way the gate would. */
export function renderWithAccount(ui: ReactNode, initial: Account) {
  const seen: Account[] = [];
  function Harness() {
    const [account, setAccount] = useState(initial);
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
  return { ...utils, seen };
}
