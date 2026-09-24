import { createContext, useContext } from 'react';
import type { Account } from '../../lib/crs';

/* The one copy of the account the whole app reads. The gate owns it; Settings
 * writes back through `setAccount`, so signing out there puts the sign-in
 * screen up at once instead of on the next launch. */
export type AccountContextValue = {
  account: Account;
  setAccount: (next: Account) => void;
};

export const AccountContext = createContext<AccountContextValue | null>(null);

export function useAccount(): AccountContextValue {
  const value = useContext(AccountContext);
  if (!value) throw new Error('useAccount() outside <AccountGate>');
  return value;
}

/* While a sign-in or a backup is in flight the backend's state moves on its
 * own; this is how often the screen asks. Only then — idle, nothing polls. */
export const ACCOUNT_POLL_MS = 2000;

/* How long a Copy button says "Copied" before it goes back to its label. */
export const COPY_FEEDBACK_MS = 2000;

/* A browser sign-in, a GitHub connect, or a backup — each moves on the
 * backend's side while the screen waits. */
/* Optional all the way down: an account read that comes back partial (an older
 * backend, a proxy's error page parsed as JSON) must not take the whole app
 * down from inside the gate's effect — it simply means nothing is in flight. */
export const needsPolling = (a: Account) =>
  a?.pending?.status === 'pending' || a?.github?.device?.status === 'pending' || a?.backup?.state === 'running';
