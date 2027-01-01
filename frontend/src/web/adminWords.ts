/* What the admin dashboard (AdminView.tsx) says about people, money and changes, apart from the screen so it can be tested. */
import type { LogEntry, Person, Role } from './admin';

export const ROLE_NAME: Record<Role, string> = { admin: 'Admin', manager: 'Manager', beta_tester: 'Beta tester' };

export const usd = (n: number | null | undefined) => (n === null || n === undefined ? '—' : `$${n < 1 ? n.toFixed(3).replace(/0$/, '') : n.toFixed(2)}`);

export const when = (iso: string | null) => {
  if (!iso) return '—';
  const d = new Date(iso);
  const ago = Date.now() - d.getTime();
  if (ago < 60_000) return 'just now';
  if (ago < 3_600_000) return `${Math.round(ago / 60_000)} min ago`;
  if (ago < 86_400_000) return `${Math.round(ago / 3_600_000)} h ago`;
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
};

/** A model without its maker in front: two of them in a narrow table were printed over each other. */
export const shortModel = (m: string) => m.slice(m.lastIndexOf('/') + 1) || m;

/** Why a reply failed, for the codes that say it best (kernel/scheduler.py on a PC, web/backend.ts on the web). */
const WHY: Record<string, string> = {
  provider_auth: 'key refused',
  provider_quota: 'out of credit',
  provider_rate_limited: 'too many requests',
  provider_unreachable: 'no connection to the model',
  model_unavailable: 'model not available',
  no_pictures: 'the model can’t see pictures',
  usage_limit: 'limit reached, or paused',
  context_overflow: 'chat too long',
  empty_reply: 'the model sent nothing',
  reply_cut_off: 'cut off',
  internal: 'unexpected error',
};

/** How a reply ended. The bare code broke off in its narrow column: "failed (provider_un". */
export function howItEnded(t: { status: string; error_code: string | null }): string {
  if (t.status === 'completed') return 'Finished';
  if (t.status === 'cancelled') return 'Stopped by them';
  return t.error_code ? `Failed: ${WHY[t.error_code] ?? t.error_code.replace(/_/g, ' ')}` : 'Failed';
}

/** The last 14 days (UTC, as the server counts them), the ones without a reply too: left out, a week of nothing looked like none. */
export function everyDay(daily: { day: string; turns: number; failed: number }[], now = Date.now()) {
  const had = new Map(daily.map((d) => [d.day, d]));
  return Array.from({ length: 14 }, (_, i) => {
    const day = new Date(now - (13 - i) * 86_400_000).toISOString().slice(0, 10);
    return had.get(day) ?? { day, turns: 0, failed: 0 };
  });
}

/** A limit as typed: a dollar amount, or null for the default when the box is empty. What isn't one is said. "1,50" was sent
 *  as nothing, which is the default, and the page said "Their limits are saved." */
export function amount(typed: string): number | null {
  const t = typed.trim().replace(/^\$/, '').replace(',', '.');
  if (!t) return null;
  const n = Number(t);
  if (!Number.isFinite(n) || n < 0.01 || n > 100)
    throw new Error(`“${typed.trim()}” can’t be a limit. Type a dollar amount from 0.01 to 100, or leave the box empty for the default. To give them nothing, switch their AI credits off.`);
  return n;
}

/** The last time they used Primnox anywhere, and where they do. The sign-in alone said little: it lasts for months. */
export function lastUsed(p: Person): { at: string; where: string } | null {
  const seen = [
    { at: p.web_seen_at, where: 'web' },
    { at: p.pc_seen_at, where: 'PC' },
  ].filter((x): x is { at: string; where: string } => !!x.at);
  if (!seen.length) return p.last_sign_in_at ? { at: p.last_sign_in_at, where: '' } : null;
  seen.sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
  // A reply is use as well, and the check-in comes once a day.
  const at = p.last_turn_at && Date.parse(p.last_turn_at) > Date.parse(seen[0]!.at) ? p.last_turn_at : seen[0]!.at;
  return { at, where: seen.map((x) => x.where).join(' and ') };
}

const role = (x: unknown) => (typeof x === 'string' && x in ROLE_NAME ? ROLE_NAME[x as Role].toLowerCase() : 'no role');

/** One line of the log, after who did it: "changed the role from beta tester to manager". */
export function didWhat(l: Pick<LogEntry, 'action' | 'detail'>): string {
  const d = l.detail ?? {};
  switch (l.action) {
    case 'role.given':
      return `gave the role ${role(d.to)}`;
    case 'role.changed':
      return `changed the role from ${role(d.from)} to ${role(d.to)}`;
    case 'role.removed':
      return d.from ? `took away the role ${role(d.from)}` : 'took the role away';
    case 'credit.changed': {
      const limits = ([['five_hour_usd', '5 hours'], ['week_usd', '7 days'], ['month_usd', 'month']] as const)
        .filter(([k]) => k in d)
        .map(([k, name]) => `${name} ${d[k] === null ? 'default' : usd(Number(d[k]))}`);
      const said = [
        ...(d.paused === true ? ['paused the AI credits'] : d.paused === false ? ['switched the AI credits back on'] : []),
        ...(limits.length ? [`set the limits: ${limits.join(', ')}`] : []),
      ];
      return said.join(' and ') || 'changed the AI credits';
    }
    case 'credit.fresh_key':
      return 'gave a fresh key';
    case 'credit.approved':
      return d.kind === 'more' ? 'doubled the limits, as asked' : 'gave AI credits, as asked';
    case 'credit.declined':
      return d.kind === 'more' ? 'said no to more AI credits' : 'said no to AI credits';
    case 'invited':
      return `invited as ${role(d.role)}`;
    case 'share.taken_down':
      return 'took down a shared chat';
    case 'share.left':
      return 'looked at a reported chat and left it';
    case 'controls.changed': {
      const off = Array.isArray(d.off) ? (d.off as string[]) : [];
      return [typeof d.notice === 'string' ? `showed everybody “${d.notice}”` : 'showed no message', off.length ? `and paused ${off.map((p) => ({ sync: 'sync', credits: 'AI credits', files: 'making files on Primnox’s computer', pages: 'looking at web pages in web chats' })[p] ?? p).join(' and ')}` : 'and paused nothing'].join(', ');
    }
    case 'chats.opened':
      return 'opened their chats';
    default:
      return l.action;
  }
}
