import { friendlyError } from './crs';

/* A short line at the foot of the window for something that happened away
 * from where the person is looking. Made for the actions that swallowed their
 * failures (`.catch(() => undefined)`): deleting, pinning, moving or archiving
 * a chat that failed looked exactly like one that worked. */
export const NOTICE = 'pnx:notice';

export function notice(text: string): void {
  window.dispatchEvent(new CustomEvent<string>(NOTICE, { detail: text }));
}

/** For the `.catch` of something the person did: says it did not happen, and why. */
export const failed =
  (what: string) =>
  (e: unknown): void =>
    notice(`${what} ${friendlyError(e)}`);
