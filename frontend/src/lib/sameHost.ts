/** Whether a key saved for address `was` may go to `now`: the same host, and not from https to something
 *  readable on the way. The backend decides by the same rule (settings/models.py `same_host`). */
export function sameHost(was: string, now: string): boolean {
  try {
    const [a, b] = [new URL(was.trim()), new URL(now.trim())];
    return a.hostname === b.hostname && !(a.protocol === 'https:' && b.protocol !== 'https:');
  } catch {
    return was.trim() === now.trim();
  }
}
