/* What Admin › Overview works out from the days the server counted (web/server/src/trends.ts), and what in the whole of Admin needs somebody. Apart
 * from the screen, so it can be tested. */
import type { AdminRequest, Controls, Overview, Person, ReportedShare, ServerHealth } from './admin';

export const RANGES = [7, 30, 90] as const;
export type Range = (typeof RANGES)[number];
export type Totals = { replies: number; failed: number; people: number; joined: number; spend_usd: number | null };
export type Day = { day: string } & Totals;
export type Trends = { days: Range; daily: Day[]; now: Totals; before: Totals };

/** How much more or less than before. Null: there is nothing to compare with. */
export function change(now: number, before: number | null): { by: number; words: string } | null {
  if (before === null || (before === 0 && now === 0)) return null;
  if (before === 0) return { by: 1, words: 'none before' };
  const by = (now - before) / before;
  const pct = Math.round(Math.abs(by) * 100);
  if (pct === 0) return { by: 0, words: 'the same as before' };
  return { by, words: pct >= 1000 ? 'many times more' : `${pct}% ${by > 0 ? 'more' : 'less'} than before` };
}

/** Round numbers for the side of a chart: nothing, half and the top. */
export function ticks(most: number, whole = true): number[] {
  if (most <= 0) return [0, 1];
  const size = 10 ** Math.floor(Math.log10(most));
  const top = [1, 2, 4, 5, 10].map((m) => m * size).find((x) => x >= most) ?? most;
  if (whole && top < 2) return [0, Math.max(1, Math.ceil(top))];
  return [0, top / 2, top];
}

export const dayName = (day: string, long = false) =>
  new Date(`${day}T12:00:00Z`).toLocaleDateString(undefined, { timeZone: 'UTC', day: 'numeric', month: 'short', ...(long ? { weekday: 'long' } : {}) });

/** Which days are named under a chart: as many as fit, the last always. */
export function namedDays(count: number, room: number): Set<number> {
  const each = Math.max(1, Math.ceil(count / Math.max(2, Math.floor(room / 62))));
  const out = new Set<number>();
  for (let i = count - 1; i >= 0; i -= each) out.add(i);
  return out;
}

export type Place = 'requests' | 'people' | 'server';
export type Need = { id: string; words: string; go: string; to: Place; filter?: PeopleFilter; urgent?: boolean };
const many = (n: number, one: string, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;
const WEEK = 7 * 86_400_000;

/** What somebody has to see to, the worst first. */
export function needs(d: { asked: AdminRequest[] | null; overview: Overview | null; server: { health: ServerHealth | null; controls: Controls; reported?: ReportedShare[] } | null }, now = Date.now()): Need[] {
  const out: Need[] = [];
  const h = d.server?.health;
  const broke = h?.runs.filter((r) => r.how === 'broke_off' && now - Date.parse(r.last_seen_at) < WEEK).length ?? 0;
  if (h && h.database_ms === null) out.push({ id: 'database', words: 'The server can’t reach its database.', go: 'See the server', to: 'server', urgent: true });
  if (h && h.last_minutes.failed > 0) out.push({ id: 'failing', words: `${many(h.last_minutes.failed, 'request')} failed in the last ${h.last_minutes.minutes} minutes.`, go: 'See what', to: 'server', urgent: true });
  const reported = d.server?.reported?.length ?? 0;
  if (reported) out.push({ id: 'reported', words: `${many(reported, 'shared chat')} ${reported === 1 ? 'was' : 'were'} reported.`, go: 'Look at it', to: 'server', urgent: true });
  const waiting = d.asked?.filter((q) => q.state === 'pending').length ?? 0;
  if (waiting) out.push({ id: 'requests', words: `${many(waiting, 'person', 'people')} ${waiting === 1 ? 'is' : 'are'} waiting for AI credits.`, go: 'Answer', to: 'requests' });
  if (broke) out.push({ id: 'broke', words: `The server broke off ${broke === 1 ? 'once' : `${broke} times`} this week.`, go: 'See why', to: 'server' });
  const off = d.server?.controls.off ?? [];
  const PART: Record<string, string> = { sync: 'chats going between PCs and the web', credits: 'AI credits', files: 'making files on Primnox’s computer', pages: 'looking at web pages in web chats' };
  if (off.length) out.push({ id: 'off', words: `Paused for everybody: ${off.map((p) => PART[p] ?? p).join(', ')}.`, go: 'Change it', to: 'server' });
  const paused = d.overview?.people.paused_now ?? 0;
  if (paused) out.push({ id: 'paused', words: `${many(paused, 'person', 'people')} can’t use AI credits now: limit reached, or paused.`, go: 'See who', to: 'people', filter: 'paused' });
  return out;
}

// ── People ──────────────────────────────────────────────────────────────────
export const PEOPLE_FILTERS = [
  ['all', 'Everybody'], ['week', 'Used it this week'], ['testers', 'Beta testers'], ['staff', 'Admins and managers'], ['paused', 'Paused'], ['away', 'Hasn’t signed up'],
] as const;
export type PeopleFilter = (typeof PEOPLE_FILTERS)[number][0];
export type SortBy = 'email' | 'joined' | 'used' | 'spent' | 'replies';
const at = (iso: string | null | undefined) => (iso ? Date.parse(iso) : 0);
export const lastSeen = (p: Person) => Math.max(at(p.web_seen_at), at(p.pc_seen_at), at(p.last_turn_at), p.web_seen_at || p.pc_seen_at ? 0 : at(p.last_sign_in_at));
export const isPaused = (p: Person, now = Date.now()) => p.paused || at(p.credit?.paused_until) > now;

export function inFilter(p: Person, f: PeopleFilter, now = Date.now()): boolean {
  switch (f) {
    case 'week':
      return now - lastSeen(p) < WEEK;
    case 'testers':
      return p.role === 'beta_tester';
    case 'staff':
      return p.role === 'admin' || p.role === 'manager';
    case 'paused':
      return isPaused(p, now);
    case 'away':
      return !p.joined_at;
    default:
      return true;
  }
}

const WORTH: Record<Exclude<SortBy, 'email'>, (p: Person) => number> = { joined: (p) => at(p.joined_at), used: lastSeen, spent: (p) => p.credit?.month_usd ?? -1, replies: (p) => p.turns_7d };
/** Names from A, everything else from the most. `back` turns it round. */
export function sorted(people: Person[], by: SortBy, back = false): Person[] {
  const out = [...people].sort((a, b) => (by === 'email' ? a.email.localeCompare(b.email) : WORTH[by](b) - WORTH[by](a) || a.email.localeCompare(b.email)));
  return back ? out.reverse() : out;
}

// ── Activity ────────────────────────────────────────────────────────────────
export const KINDS = [['all', 'Everything'], ['roles', 'Roles and invitations'], ['credits', 'AI credits'], ['chats', 'Chats'], ['server', 'For everybody']] as const;
export type Kind = (typeof KINDS)[number][0];
export const kindOfAction = (action: string): Exclude<Kind, 'all'> =>
  /^(role\.|invited)/.test(action) ? 'roles' : /^credit\./.test(action) ? 'credits' : /^(chats\.|share\.)/.test(action) ? 'chats' : 'server';

/** Under the day it was, in the reader's own days. */
export function byDay<T extends { at: string }>(list: T[], now = new Date()): [string, T[]][] {
  const key = (d: Date) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  const out = new Map<string, [string, T[]]>();
  for (const x of list) {
    const d = new Date(x.at);
    const k = key(d);
    const name = k === key(now) ? 'Today' : k === key(yesterday) ? 'Yesterday' : d.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', ...(d.getFullYear() === now.getFullYear() ? {} : { year: 'numeric' }) });
    if (!out.has(k)) out.set(k, [name, []]);
    out.get(k)![1].push(x);
  }
  return [...out.values()];
}
