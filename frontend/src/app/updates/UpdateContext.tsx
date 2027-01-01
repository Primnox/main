import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import {
  checkForUpdate,
  downloadUpdate,
  inTauri,
  installUpdate,
  updateInfo,
  type AvailableUpdate,
} from '../../lib/updates';

/* Updates, for the whole app — mounted above the sign-in gate, so a build
 * whose sign-in is broken can still receive the build that fixes it.
 *
 * Checks and downloads happen on their own; installing never does. Installing
 * stops the backend, and with it any reply in progress or window under
 * control, so it waits for the person to say when. */

/* Once the window is drawn. Asking takes a third of a second (measured 2027-01-01), and it was ten seconds and then every six hours, so a
 * version that came out in the morning was told of in the afternoon. Now every hour, and when the person comes back to Primnox or the
 * internet does, unless it was asked a moment ago. */
export const FIRST_CHECK_MS = 3_000;
export const CHECK_EVERY_MS = 60 * 60 * 1000;
export const CHECK_ON_RETURN_MS = 15 * 60 * 1000;
/* A download that failed is over 100 MB to try again, so that is not done every hour. */
export const DOWNLOAD_AGAIN_MS = 6 * 60 * 60 * 1000;
export const AUTO_CHECK_KEY = 'primnox.updates.auto';

export type UpdateStatus =
  | { kind: 'unsupported' }                       // a browser tab: no shell to update
  | { kind: 'off'; reason: string }               // a dev build, or one made without the key
  | { kind: 'idle' }
  | { kind: 'checking' }
  | { kind: 'current'; checkedAt: number }
  | { kind: 'downloading'; update: AvailableUpdate; downloaded: number; total: number | null }
  | { kind: 'ready'; update: AvailableUpdate }
  | { kind: 'installing'; update: AvailableUpdate }
  | { kind: 'failed'; message: string; update?: AvailableUpdate };

export interface Updates {
  status: UpdateStatus;
  currentVersion: string | null;
  auto: boolean;
  setAuto: (on: boolean) => void;
  check: () => Promise<void>;
  install: () => Promise<void>;
}

const UpdatesContext = createContext<Updates | null>(null);

function readAuto(): boolean {
  try {
    return window.localStorage.getItem(AUTO_CHECK_KEY) !== 'off';
  } catch {
    return true;
  }
}

export function UpdateProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<UpdateStatus>(() => (inTauri() ? { kind: 'idle' } : { kind: 'unsupported' }));
  const [currentVersion, setCurrentVersion] = useState<string | null>(null);
  const [auto, setAutoState] = useState(readAuto);
  const [ready, setReady] = useState(false);
  /* One check or download at a time, whoever asked. */
  const busy = useRef(false);
  const asked = useRef(-Infinity);
  const statusRef = useRef(status);
  statusRef.current = status;

  useEffect(() => {
    if (!inTauri()) return;
    let cancelled = false;
    updateInfo()
      .then((info) => {
        if (cancelled) return;
        setCurrentVersion(info.currentVersion);
        if (info.unavailable) setStatus({ kind: 'off', reason: info.unavailable });
        setReady(true);
      })
      .catch(() => {
        if (!cancelled) setStatus({ kind: 'off', reason: "This build can't report its version." });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const check = useCallback(async () => {
    const now = statusRef.current;
    if (busy.current || now.kind === 'unsupported' || now.kind === 'off' || now.kind === 'installing') return;
    busy.current = true;
    asked.current = Date.now();
    setStatus({ kind: 'checking' });
    let found: AvailableUpdate | null = null;
    try {
      found = await checkForUpdate();
      if (!found) {
        setStatus({ kind: 'current', checkedAt: Date.now() });
        return;
      }
      if (found.downloaded) {
        setStatus({ kind: 'ready', update: found });
        return;
      }
      const update = found;
      setStatus({ kind: 'downloading', update, downloaded: 0, total: null });
      await downloadUpdate((p) => {
        if (p.event === 'chunk') setStatus({ kind: 'downloading', update, downloaded: p.downloaded, total: p.total });
      });
      setStatus({ kind: 'ready', update: { ...update, downloaded: true } });
    } catch (e) {
      setStatus({ kind: 'failed', message: e instanceof Error ? e.message : String(e), update: found ?? undefined });
    } finally {
      busy.current = false;
    }
  }, []);

  useEffect(() => {
    if (!ready || !auto) return;
    const due = () => {
      const state = statusRef.current;
      if (state.kind === 'ready' || state.kind === 'installing') return;
      if (state.kind === 'failed' && state.update && Date.now() - asked.current < DOWNLOAD_AGAIN_MS) return;
      void check();
    };
    const back = () => {
      /* Before the first check there is nothing to come back from. */
      if (Number.isFinite(asked.current) && Date.now() - asked.current >= CHECK_ON_RETURN_MS) due();
    };
    const first = window.setTimeout(due, FIRST_CHECK_MS);
    const every = window.setInterval(due, CHECK_EVERY_MS);
    window.addEventListener('focus', back);
    window.addEventListener('online', back);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(every);
      window.removeEventListener('focus', back);
      window.removeEventListener('online', back);
    };
  }, [ready, auto, check]);

  const install = useCallback(async () => {
    const now = statusRef.current;
    if (now.kind !== 'ready') return;
    setStatus({ kind: 'installing', update: now.update });
    try {
      await installUpdate();
    } catch (e) {
      setStatus({ kind: 'failed', message: e instanceof Error ? e.message : String(e), update: now.update });
    }
  }, []);

  const setAuto = useCallback((on: boolean) => {
    setAutoState(on);
    try {
      window.localStorage.setItem(AUTO_CHECK_KEY, on ? 'on' : 'off');
    } catch {
      /* private storage: the choice lasts this run */
    }
  }, []);

  const value = useMemo(() => ({ status, currentVersion, auto, setAuto, check, install }), [status, currentVersion, auto, setAuto, check, install]);
  return <UpdatesContext.Provider value={value}>{children}</UpdatesContext.Provider>;
}

const NONE: Updates = {
  status: { kind: 'unsupported' },
  currentVersion: null,
  auto: false,
  setAuto: () => undefined,
  check: async () => undefined,
  install: async () => undefined,
};

/* Outside a provider (a component rendered on its own in a test) there are
   no updates, rather than a crash. */
export function useUpdates(): Updates {
  return useContext(UpdatesContext) ?? NONE;
}
