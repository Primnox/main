/* Deleting the Primnox account, for the web: Settings › Account, and the screen that asks for a passphrase nobody remembers.
 *
 * Primnox's server does it (web/server/src/erase.ts), except for attached files in Supabase Storage: those only their owner
 * may delete, so this browser does, and before the rest, since afterwards there is no owner. The server is asked
 * first whether it would delete the account at all, or somebody who may not would lose their files and keep the rest. */
import type { FileBlobs } from './files';
import { said } from './said';

export class DeleteError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export interface AccountDeletion {
  /** Throws a DeleteError with why not. Deletes nothing. */
  check(email: string): Promise<void>;
  go(email: string): Promise<void>;
}

/** Every table, every file and the AI credits keys at OpenRouter, one after the other. */
const WAIT_MS = 120_000;

export function httpAccountDeletion(base: string, accessToken: () => Promise<string>, f: typeof fetch = (...a) => fetch(...a)): AccountDeletion {
  const ask = async (body: { email: string; check?: true }) => {
    const res = await f(`${base}/account/delete`, {
      method: 'POST',
      signal: AbortSignal.timeout(WAIT_MS),
      headers: { authorization: `Bearer ${await accessToken()}`, 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new DeleteError(res.status, said(await res.json().catch(() => ({})), 'Primnox’s server couldn’t delete your account just now. Try again in a minute.'));
  };
  return { check: (email) => ask({ email, check: true }), go: (email) => ask({ email }) };
}

/** The local mock: `mine` is who is signed in. */
export function memoryAccountDeletion(mine: () => string | null): AccountDeletion {
  const check = async (email: string) => {
    if (email.trim().toLowerCase() !== mine()?.toLowerCase()) throw new DeleteError(400, 'That isn’t this account’s email address, so nothing was deleted. Type it as you sign in with it.');
  };
  return { check, go: check };
}

export async function eraseAccount(email: string, api: AccountDeletion, files: Pick<FileBlobs, 'empty'>): Promise<void> {
  await api.check(email);
  try {
    await files.empty();
  } catch {
    throw new DeleteError(503, 'Some of your files couldn’t be deleted, so your account is still here. Try again in a minute.');
  }
  await api.go(email);
}

/** What this browser keeps outside the account that says what somebody did in it: open tabs, pinned chats, notes on
    replies. Not how the app looks, which says nothing. */
const ABOUT_THEM = ['pnx.tabs', 'pnx.proposal', 'pnx.remarks', 'pnx.models-lately', 'primnox.deskPins', 'primnox.deskColours', 'primnox.projectColours', 'primnox.marks', 'primnox.dismissedNotices', 'primnox.study.lastLesson'];
export function forgetThem(store: Pick<Storage, 'removeItem'>): void {
  for (const k of ABOUT_THEM) store.removeItem(k);
}

/* The page starts again as they are signed out, and says there that it is done. Not in the address: a link anybody could
   send would say so too. */
const DONE = 'primnox.deleted';
export function sayDeleted(): void {
  sessionStorage.setItem(DONE, '1');
}
export function wasDeleted(): string | undefined {
  try {
    if (!sessionStorage.getItem(DONE)) return undefined;
    sessionStorage.removeItem(DONE);
  } catch {
    return undefined; // no storage in some private windows
  }
  return 'Your account is deleted, with everything Primnox’s server kept of it.';
}
