/* The admin dashboard's rules, apart from the database so they can be tested
   on their own (admin.ts uses them). */

export type Role = 'admin' | 'manager' | 'beta_tester';
const ROLES: Role[] = ['admin', 'manager', 'beta_tester'];
export const isRole = (x: unknown): x is Role => typeof x === 'string' && (ROLES as string[]).includes(x);

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
export const normEmail = (e: unknown): string | null => {
  const s = typeof e === 'string' ? e.trim().toLowerCase() : '';
  return EMAIL.test(s) && s.length <= 254 ? s : null;
};

/** Whether `actor` may move `target` from `current` to `next` (null = no role). A sentence when not. */
export function mayChange(
  actor: { email: string; role: Role | null },
  target: { email: string; current: Role | null },
  next: Role | null,
): { ok: true } | { ok: false; reason: string } {
  if (actor.role !== 'admin' && actor.role !== 'manager') return { ok: false, reason: 'Only admins and managers can change roles.' };
  if (target.current === next) return { ok: true };
  if (actor.role === 'manager') {
    const plain = (r: Role | null) => r === null || r === 'beta_tester';
    if (!plain(target.current) || !plain(next))
      return { ok: false, reason: 'Managers can add and remove beta testers. Ask an admin to change admins and managers.' };
    return { ok: true };
  }
  if (target.email === actor.email && next !== 'admin')
    return { ok: false, reason: 'You can’t remove your own admin role. Ask another admin to do it.' };
  return { ok: true };
}

/** Credit controls (pause, limits, a fresh key) and reading chats: admins only. */
export const isAdmin = (role: Role | null): boolean => role === 'admin';
export const isStaff = (role: Role | null): boolean => role === 'admin' || role === 'manager';

/** A limit an admin typed: a dollar amount up to 100, or null for the default. Not 0: a window with no limit is written
    that way (tester-limits.ts evaluate), so an admin's 0, meant as "nothing", would have let them spend without end. */
export function parseLimit(x: unknown): number | null | undefined {
  if (x === undefined) return undefined;
  if (x === null || x === '') return null;
  const n = typeof x === 'number' ? x : Number(x);
  const cents = Math.round(n * 100) / 100;
  if (!Number.isFinite(n) || cents <= 0 || n > 100)
    throw new Error('A limit is a dollar amount from 0.01 to 100. To give them nothing, switch their AI credits off instead.');
  return cents;
}

export interface TurnStat {
  model: string;
  input_tokens: number | null;
  output_tokens: number | null;
  first_token_ms: number | null;
  total_ms: number | null;
  status: 'completed' | 'failed' | 'cancelled';
  error_code: string | null;
  tier: 'free' | 'low' | 'medium' | null;
  rerouted: boolean;
  served_model: string | null;
  reason: string | null;
}

const count = (x: unknown, max: number): number | null =>
  typeof x === 'number' && Number.isFinite(x) && x >= 0 ? Math.min(Math.round(x), max) : null;

/** How one reply went, with no text in it. Null when the body isn't one. */
/** How one incognito reply went. Nothing in it says whose: the row it is added to is a day's total (0018_incognito_counts.sql). */
export interface IncognitoCount {
  place: 'pc' | 'web';
  model: string;
  status: 'completed' | 'failed' | 'cancelled';
  first_reply: boolean;
  first_token_ms: number | null;
  total_ms: number;
}

export function parseIncognito(b: unknown): IncognitoCount | null {
  const o = (b ?? {}) as Record<string, unknown>;
  if (o.place !== 'pc' && o.place !== 'web') return null;
  if (o.status !== 'completed' && o.status !== 'failed' && o.status !== 'cancelled') return null;
  // A model's public name, and not whatever somebody called theirs.
  const model = typeof o.model === 'string' && /^[a-z0-9][a-z0-9._:/-]{0,99}$/i.test(o.model) ? o.model : 'other';
  return {
    place: o.place,
    model,
    status: o.status,
    first_reply: o.first_reply === true,
    first_token_ms: count(o.first_token_ms, 3_600_000),
    total_ms: count(o.total_ms, 3_600_000) ?? 0,
  };
}

export function parseTurnStat(b: unknown): TurnStat | null {
  const o = (b ?? {}) as Record<string, unknown>;
  const model = typeof o.model === 'string' ? o.model.trim().slice(0, 200) : '';
  const status = o.status;
  if (!model || (status !== 'completed' && status !== 'failed' && status !== 'cancelled')) return null;
  const code = typeof o.error_code === 'string' ? o.error_code.replace(/[^a-z0-9_.-]/gi, '').slice(0, 64) : '';
  return {
    model,
    input_tokens: count(o.input_tokens, 10_000_000),
    output_tokens: count(o.output_tokens, 10_000_000),
    first_token_ms: count(o.first_token_ms, 3_600_000),
    total_ms: count(o.total_ms, 3_600_000),
    status,
    error_code: code || null,
    tier: o.tier === 'free' || o.tier === 'low' || o.tier === 'medium' ? o.tier : null,
    rerouted: o.rerouted === true,
    served_model: typeof o.served_model === 'string' && o.served_model.trim() ? o.served_model.trim().slice(0, 200) : null,
    reason: typeof o.reason === 'string' && o.reason.trim() ? o.reason.trim().slice(0, 80) : null,
  };
}
