/** What a server's refusal says, if it is something to show a person: a whole sentence.
 *  A proxy, an older server or a wrong address answers "not found" or "account_full", and those went
 *  straight into a red box in Settings. */
export function said(reply: unknown, otherwise: string): string {
  const r = (reply ?? {}) as { error?: unknown; message?: unknown };
  for (const t of [r.message, r.error]) if (typeof t === 'string' && /^\p{Lu}.*\s.*[.!?]$/su.test(t.trim())) return t.trim();
  return otherwise;
}
