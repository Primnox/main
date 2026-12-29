/* Beta testers' model keys, paid from the operator's OpenRouter balance.

   Each listed tester gets their own OpenRouter key with a monthly dollar cap,
   so one person (or anyone who copies a key out of a browser) can spend at
   most their own share of the balance. The operator's management key stays on
   this server; it cannot call models itself, only create and switch off keys.

   The tester's key is returned once and kept in their encrypted vault, which
   follows them to other devices. This process stores only OpenRouter's hash
   for it, so it can be switched off later. Chats still go browser → OpenRouter
   directly: the server never sees them. */

const OPENROUTER_KEYS = 'https://openrouter.ai/api/v1/keys';
const REPLACEMENT_WINDOW_DAYS = 30;
const DAY_MS = 86_400_000;
/** An answer takes a second or two. Node waits five minutes by itself, and the sweep that stops people at their limits goes
 *  key by key. Saving somebody's limits asks three times in a row, and the desktop app gives up after 20 s
 *  (backend/primnox2/account/admin_proxy.py). */
const OPENROUTER_WAIT_MS = 6_000;

export interface OpenRouterKeys {
  create(name: string, limitUsd: number): Promise<{ key: string; hash: string }>;
  disable(hash: string): Promise<void>;
  /** The key's lifetime spend, what counts against its monthly limit, and that limit (tester-limits.ts). */
  usage(hash: string): Promise<{ usd: number; monthUsd: number | null; capUsd?: number | null }>;
  /** Pause or resume a key without retiring it. */
  setDisabled(hash: string, disabled: boolean): Promise<void>;
  /** Change a key's own monthly cap (an admin raised someone's month). */
  setLimit(hash: string, limitUsd: number): Promise<void>;
}

export function openRouterKeys(managementKey: string, fetchImpl: typeof fetch = fetch): OpenRouterKeys {
  const call = async (url: string, method: string, body: unknown): Promise<unknown> => {
    const res = await fetchImpl(url, {
      method,
      headers: { authorization: `Bearer ${managementKey}`, 'content-type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(OPENROUTER_WAIT_MS),
    });
    // OpenRouter's own words go in the log: every beta key on the live site failed here,
    // with nothing to say why (2026-12-15). Its error bodies never echo the key.
    if (!res.ok) {
      const said = (await res.text().catch(() => '')).replace(/\s+/g, ' ').slice(0, 300);
      throw new Error(`OpenRouter keys API ${method} returned ${res.status}${said ? `: ${said}` : ''}`);
    }
    return res.json();
  };
  return {
    async create(name, limitUsd) {
      const out = (await call(OPENROUTER_KEYS, 'POST', {
        name,
        limit: limitUsd,
        limit_reset: 'monthly',
        include_byok_in_limit: true,
      })) as { key?: string; data?: { hash?: string } };
      if (!out.key || !out.data?.hash) throw new Error('OpenRouter keys API returned no key');
      return { key: out.key, hash: out.data.hash };
    },
    async disable(hash) {
      await call(`${OPENROUTER_KEYS}/${encodeURIComponent(hash)}`, 'PATCH', { disabled: true });
    },
    async usage(hash) {
      const out = (await call(`${OPENROUTER_KEYS}/${encodeURIComponent(hash)}`, 'GET', undefined)) as {
        data?: { usage?: unknown; limit?: unknown; limit_remaining?: unknown };
      };
      const usd = Number(out.data?.usage);
      if (!Number.isFinite(usd)) throw new Error('OpenRouter keys API returned no usage');
      const limit = Number(out.data?.limit);
      const left = Number(out.data?.limit_remaining);
      const monthUsd =
        out.data?.limit != null && out.data?.limit_remaining != null && Number.isFinite(limit) && Number.isFinite(left)
          ? Math.max(0, limit - left)
          : null;
      return { usd, monthUsd, capUsd: out.data?.limit != null && Number.isFinite(limit) ? limit : null };
    },
    async setDisabled(hash, disabled) {
      await call(`${OPENROUTER_KEYS}/${encodeURIComponent(hash)}`, 'PATCH', { disabled });
    },
    async setLimit(hash, limitUsd) {
      await call(`${OPENROUTER_KEYS}/${encodeURIComponent(hash)}`, 'PATCH', { limit: limitUsd });
    },
  };
}

export interface IssuedRow {
  id: string;
  userId: string;
  keyHash: string;
  limitUsd: number;
  createdAt: Date;
  disabledAt: Date | null;
}

/** Where a key is used. One each: the web's is in a vault the desktop app can't open (migration 0014). Both spend from
 *  the same person's limits (tester-limits-db.ts). */
export type Place = 'web' | 'desktop';
export const placeOf = (x: unknown): Place => (x === 'desktop' ? 'desktop' : 'web');

export interface TesterKeyDeps {
  managementKey: string;
  monthlyLimitUsd: number;
  reissuesPer30d: number;
  now(): Date;
  isTester(email: string): Promise<boolean>;
  activeKey(userId: string, place: Place): Promise<IssuedRow | null>;
  issuedSince(userId: string, since: Date, place: Place): Promise<number>;
  /** Throws if the person already has an active key in that place (a unique index). */
  saveKey(row: { userId: string; keyHash: string; limitUsd: number; place: Place }): Promise<void>;
  /** `usd`: all the key ever spent, read once it was off; null when that couldn't be read. */
  markDisabled(id: string, usd: number | null): Promise<void>;
  /** This person's monthly cap, where an admin raised it (roles.month_usd); default otherwise. */
  monthLimitFor?(userId: string): Promise<number>;
  /** Paused by an admin, or a window spent (tester-limits-db.ts): no new key until that is over. Throws when
   *  OpenRouter doesn't say what was spent: then there is no new key either. */
  creditIsOff?(userId: string): Promise<boolean>;
  openrouter: OpenRouterKeys;
}

export interface Who {
  userId: string;
  email?: string;
}

export type IssueResult =
  | { ok: true; key: string; limitUsd: number }
  | {
      ok: false;
      code: 'not_configured' | 'not_a_tester' | 'already_issued' | 'too_many_replacements' | 'limit_reached' | 'openrouter_failed';
      /** What OpenRouter said, for the server log only. */
      detail?: string;
    };

/** What a key has spent in all, or null when OpenRouter doesn't say. */
export const spentBy = (openrouter: Pick<OpenRouterKeys, 'usage'>, hash: string): Promise<number | null> =>
  openrouter.usage(hash).then((u) => u.usd, () => null);

const eligible = async (deps: TesterKeyDeps, who: Who): Promise<boolean> =>
  !!who.email && (await deps.isTester(who.email.trim().toLowerCase()));

export async function testerKeyStatus(
  deps: TesterKeyDeps,
  who: Who,
  place: Place = 'web',
): Promise<{ eligible: boolean; issued: boolean; limitUsd: number }> {
  const ok = await eligible(deps, who);
  const issued = ok ? !!(await deps.activeKey(who.userId, place)) : false;
  return { eligible: ok, issued, limitUsd: deps.monthlyLimitUsd };
}

export async function issueTesterKey(deps: TesterKeyDeps, who: Who, opts: { replace: boolean; place?: Place }): Promise<IssueResult> {
  const place = opts.place ?? 'web';
  if (!deps.managementKey) return { ok: false, code: 'not_configured' };
  if (!(await eligible(deps, who))) return { ok: false, code: 'not_a_tester' };

  const active = await deps.activeKey(who.userId, place);
  if (active && !opts.replace) return { ok: false, code: 'already_issued' };
  // A new key would otherwise be a way round a spent window or an admin's pause. Whichever place it is for: only a
  // replacement was asked about, so somebody paused on the web got a key for the desktop that worked (2026-12-28).
  try {
    if (await deps.creditIsOff?.(who.userId)) return { ok: false, code: 'limit_reached' };
  } catch (e) {
    return { ok: false, code: 'openrouter_failed', detail: e instanceof Error ? e.message : String(e) };
  }

  // Every fresh key starts a fresh monthly cap, so replacements are rationed. With none active there is nothing of
  // theirs to replace: it is their first, or an admin took the last one back (admin.ts retireKey), and an admin's third
  // fresh key in a month never arrived (2026-12-29).
  const since = new Date(deps.now().getTime() - REPLACEMENT_WINDOW_DAYS * DAY_MS);
  if (active && (await deps.issuedSince(who.userId, since, place)) >= 1 + deps.reissuesPer30d) {
    return { ok: false, code: 'too_many_replacements' };
  }

  // The old key goes off before a new one exists, so two never spend at once.
  if (active) {
    try {
      await deps.openrouter.disable(active.keyHash);
    } catch (e) {
      return { ok: false, code: 'openrouter_failed', detail: e instanceof Error ? e.message : String(e) };
    }
    // Read after it is off, so that nothing is spent behind this figure.
    await deps.markDisabled(active.id, await spentBy(deps.openrouter, active.keyHash));
  }

  // Never below the default; above it where an admin raised this person's month.
  const cap = Math.max(deps.monthlyLimitUsd, (await deps.monthLimitFor?.(who.userId).catch(() => 0)) ?? 0);
  let made: { key: string; hash: string };
  try {
    made = await deps.openrouter.create(`Primnox tester ${who.userId.slice(0, 8)}`, cap);
  } catch (e) {
    return { ok: false, code: 'openrouter_failed', detail: e instanceof Error ? e.message : String(e) };
  }

  try {
    await deps.saveKey({ userId: who.userId, keyHash: made.hash, limitUsd: cap, place });
  } catch {
    // Another request won the race; don't leave a second key able to spend.
    await deps.openrouter.disable(made.hash).catch(() => undefined);
    return { ok: false, code: 'already_issued' };
  }
  // Making a key takes a second or so. Somebody whose role went in the meantime had no key yet to switch off, and
  // kept this one. Asked after it is saved: from here on, whoever removes the role finds it (admin.ts retireKey).
  if (!(await eligible(deps, who))) {
    const mine = await deps.activeKey(who.userId, place);
    const off = await deps.openrouter.disable(made.hash).then(() => true, () => false);
    if (off && mine?.keyHash === made.hash) await deps.markDisabled(mine.id, await spentBy(deps.openrouter, made.hash));
    return { ok: false, code: 'not_a_tester' };
  }
  return { ok: true, key: made.key, limitUsd: cap };
}
