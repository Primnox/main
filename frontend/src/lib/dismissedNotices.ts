/* Notices under a reply that were dismissed stay dismissed when the chat is
 * reopened. The report lists the opposite as a bug Claude had to fix. Kept in
 * this browser only, and capped so it cannot grow without end. */
const KEY = 'primnox.dismissedNotices';
const MAX = 500;

export function readDismissed(): Set<string> {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || '[]');
    return new Set(Array.isArray(raw) ? raw.filter((v): v is string => typeof v === 'string') : []);
  } catch {
    return new Set();
  }
}

export function rememberDismissed(id: string): Set<string> {
  const next = readDismissed();
  next.add(id);
  const kept = [...next].slice(-MAX);
  try {
    localStorage.setItem(KEY, JSON.stringify(kept));
  } catch {
    /* a full or blocked store only means it comes back next time */
  }
  return new Set(kept);
}
