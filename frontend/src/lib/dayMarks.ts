/* "Yesterday" between one day's messages and the next's, in a chat that ran over
 * several. A chat from a single day has none: its times already say so. */
const weekday = new Intl.DateTimeFormat(undefined, { weekday: 'long' });
const full = new Intl.DateTimeFormat(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
const withYear = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'long', year: 'numeric' });

const dayOf = (ms: number) => {
  const d = new Date(ms);
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
};

export function dayName(ms: number, now = new Date()): string {
  // Rounded: a day with a clock change is 23 or 25 hours long.
  const ago = Math.round((dayOf(now.getTime()) - dayOf(ms)) / 86_400_000);
  if (ago === 0) return 'Today';
  if (ago === 1) return 'Yesterday';
  if (ago > 1 && ago < 7) return weekday.format(ms);
  return new Date(ms).getFullYear() === now.getFullYear() ? full.format(ms) : withYear.format(ms);
}

/** The label to show above each of these messages, by id. */
export function dayMarks(turns: { id: string; createdAt: number }[], now = new Date()): Map<string, string> {
  const out = new Map<string, string>();
  let last: number | null = null;
  for (const t of turns) {
    if (!t.createdAt) continue;
    const day = dayOf(t.createdAt);
    if (day !== last) out.set(t.id, dayName(t.createdAt, now));
    last = day;
  }
  return out.size > 1 ? out : new Map();
}
