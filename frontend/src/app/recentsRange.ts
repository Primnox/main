/* How far back the sidebar's plain chat list goes: everything, the last week or
 * the last day. Pinned chats and projects are always shown. Remembered here. */
export type RecentsRange = 'all' | 'week' | 'day';

const KEY = 'primnox.recentsRange';
const DAY_MS = 24 * 60 * 60 * 1000;

export const RANGE_LABEL: Record<RecentsRange, string> = {
  all: 'All chats',
  week: 'Last 7 days',
  day: 'Last day',
};

export function readRecentsRange(): RecentsRange {
  try {
    const v = window.localStorage.getItem(KEY);
    return v === 'week' || v === 'day' ? v : 'all';
  } catch {
    return 'all';
  }
}

export function writeRecentsRange(range: RecentsRange) {
  try {
    if (range === 'all') window.localStorage.removeItem(KEY);
    else window.localStorage.setItem(KEY, range);
  } catch {
    /* storage blocked: it holds until a reload */
  }
}

export function withinRange(updatedAt: number | string, range: RecentsRange, now = Date.now()): boolean {
  if (range === 'all') return true;
  const at = typeof updatedAt === 'number' ? updatedAt : Date.parse(updatedAt);
  // A time that cannot be read is kept rather than hidden.
  if (!Number.isFinite(at)) return true;
  return now - at <= (range === 'day' ? DAY_MS : 7 * DAY_MS);
}
