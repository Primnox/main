/** What a server's refusal says, if it is something to show a person: a whole sentence.
 *  A proxy, an older server or a wrong address answers "not found" or "account_full", and those went
 *  straight into a red box in Settings. */
export function said(reply: unknown, otherwise: string): string {
  const r = (reply ?? {}) as { error?: unknown; message?: unknown };
  for (const t of [r.message, r.error]) if (typeof t === 'string' && /^\p{Lu}.*\s.*[.!?]$/su.test(t.trim())) return t.trim();
  return otherwise;
}

/** How long a server may take. A browser waits five minutes by itself, and "Loading…" stood there for as long. Saving limits
 *  waits for OpenRouter three times. */
const WAIT_MS = 30_000;
export const inTime = (): AbortSignal => AbortSignal.timeout(WAIT_MS);

/** Why a call never got an answer: the browser's own words for it ("Failed to fetch") say nothing to a person, and somebody
 *  whose sign-in had ended was told to check their connection. */
export function unanswered(e: unknown): { status: number; words: string } {
  return e instanceof Error && /^(not authenticated|session expired)$/.test(e.message)
    ? { status: 401, words: 'Your sign-in has ended. Sign in again.' }
    : { status: 503, words: 'Primnox’s server didn’t answer. Check your connection, then try again.' };
}
