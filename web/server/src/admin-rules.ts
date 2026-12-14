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
