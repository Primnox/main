/* The beta condition and reply stats, on Primnox's server (web/server/src/admin.ts).
 *
 * The condition (BetaNotice.tsx): people on beta credit are told, once and
 * plainly, that the Primnox team can read their chats during the beta. Until
 * they've been shown it, no admin can open their chats.
 *
 * Reply stats: for replies on beta credit only, how it went, never what was
 * said (model, tokens, time to first word, total time, how it ended). */
import { fetchTesterStatus } from '../../../web/client/src/model/testerCredit';
import type { FreeQuota } from '../../../web/client/src/model/jev';

export const NOTICE_VERSION = 1;

export function httpNotice(base: string, accessToken: () => Promise<string>) {
  const auth = async () => ({ authorization: `Bearer ${await accessToken()}` });
  return {
    async needed(): Promise<boolean> {
      // Only for people who have beta credit (any role).
      const status = await fetchTesterStatus({ base, accessToken });
      if (!status?.eligible) return false;
      const r = await fetch(`${base}/beta/notice`, { headers: await auth() });
      if (!r.ok) return false;
      const j = (await r.json()) as { version?: number; current?: number };
      return (j.version ?? 0) < (j.current ?? NOTICE_VERSION);
    },
    async seen(): Promise<void> {
      await fetch(`${base}/beta/notice`, {
        method: 'POST',
        headers: { ...(await auth()), 'content-type': 'application/json' },
        body: JSON.stringify({ version: NOTICE_VERSION }),
      });
    },
  };
}

/** The local mock: shown once per page load. */
export function memoryNotice() {
  let seen = false;
  return {
    needed: async () => !seen,
    seen: async () => {
      seen = true;
    },
  };
}

/** The free requests every tester shares, for Jev. Null when the server doesn't say. */
export async function fetchJevStatus(base: string, accessToken: () => Promise<string>): Promise<FreeQuota | null> {
  try {
    const r = await fetch(`${base}/jev/status`, { headers: { authorization: `Bearer ${await accessToken()}` } });
    if (r.status !== 200) return null;
    const j = (await r.json()) as Partial<FreeQuota>;
    return typeof j.today === 'number' && typeof j.dayLimit === 'number' && typeof j.lastMinute === 'number' && typeof j.minuteLimit === 'number'
      ? (j as FreeQuota)
      : null;
  } catch {
    return null;
  }
}

export async function sendTurnStat(base: string, accessToken: () => Promise<string>, stat: unknown): Promise<void> {
  try {
    await fetch(`${base}/telemetry/turn`, {
      method: 'POST',
      headers: { authorization: `Bearer ${await accessToken()}`, 'content-type': 'application/json' },
      body: JSON.stringify(stat),
      keepalive: true,
    });
  } catch {
    /* a stat that can't be sent changes nothing for the person */
  }
}
