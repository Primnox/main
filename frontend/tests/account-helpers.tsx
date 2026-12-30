import { useState, type ReactNode } from 'react';
import { act, render } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import type { Account } from '../src/lib/crs';
import { AccountContext } from '../src/app/account/context';

export function makeAccount(over: Partial<Account> = {}): Account {
  return {
    state: 'signed_in',
    user: { name: 'Ada Lovelace', email: 'ada@example.com', avatar_url: null, provider: 'email' },
    credentials_saved: true,
    pending: null,
    former_backup: null,
    ...over,
    beta: { checkin: true, stats: true, escrow: false, escrow_withdraw_pending: false, escrow_pushed_at: null, escrow_error: null, escrow_warning: 'Primnox will upload your 12 recovery words, unencrypted, so the Primnox team can recover your data if you lose them. Anyone who can read that table can open your data. This is for the beta only — turn it off and the copies are deleted.', ...(over.beta ?? {}) },
  };
}

export const signedOut = (pending: Account['pending'] = null) =>
  makeAccount({ state: pending?.status === 'pending' ? 'signing_in' : 'signed_out', user: null, pending });

export const githubPending = (): Account['pending'] => ({ method: 'github', status: 'pending', error: null });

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
