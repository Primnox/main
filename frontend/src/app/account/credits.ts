/* AI credits from Primnox, wherever they are asked for or shown: Settings › Account (web/BetaCreditSection.tsx) and the
 * first screen (ChooseModel.tsx). The web's engine answers these itself; on a PC the backend asks Primnox's server
 * (account/admin_proxy.py). No amounts anywhere: nobody is shown what they have used or what is left. */
import { useCallback, useEffect, useState } from 'react';
import { API, friendlyError, json } from '../../lib/crs';

export type AiCredits = {
  has: boolean;
  paused_until: number | null;
  request: { state: 'pending' | 'approved' | 'declined'; at: string; answered_at: string | null } | null;
  can_ask: boolean;
  /** Replies here are on them. Always so on the web. */
  in_use: boolean;
};

const post = (path: string, body: unknown = {}): Promise<AiCredits> =>
  fetch(`${API}/web/beta-credit/${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(json);

export function useAiCredits(everyMs = 60_000) {
  const [credits, setCredits] = useState<AiCredits | null>(null);
  const [busy, setBusy] = useState<'ask' | 'use' | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    const load = () =>
      fetch(`${API}/web/beta-credit`)
        .then((r) => (r.ok ? (r.json() as Promise<AiCredits>) : null))
        .then((v) => live && setCredits(v), () => undefined);
    void load();
    // A break ends, and an answer comes, on their own.
    const t = setInterval(load, everyMs);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, [everyMs]);

  const act = useCallback(async (what: 'ask' | 'use', run: () => Promise<AiCredits>): Promise<boolean> => {
    setBusy(what);
    setError(null);
    try {
      setCredits(await run());
      return true;
    } catch (e) {
      setError(friendlyError(e, 'That didn’t go through. Try again.'));
      return false;
    } finally {
      setBusy(null);
    }
  }, []);

  return {
    credits,
    busy,
    error,
    ask: (note: string) => act('ask', () => post('request', { note })),
    /** `instead`: another PC has them; it stops, and this one goes on. */
    use: (instead = false) => act('use', () => post('use', { replace: instead })),
  };
}

/** The two things a second PC may be told: said by the backend, and asked about here. */
export const onAnotherPc = (error: string | null) => !!error && error.includes('another PC');
