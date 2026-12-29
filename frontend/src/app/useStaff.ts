/* Whether whoever is signed in is one of Primnox's admins or managers, who get Admin in the sidebar: in Primnox Web, and on
   the desktop, whose backend asks Primnox's server for it (account/admin_proxy.py). The server checks the role again on
   every call.

   It was asked once, when the app opened, and no answer counted as no. So an admin whose PC was up before its Wi-Fi, or who
   opened the page while the server started again, had no Admin until the next start, and neither had somebody who was made
   one while the app was open (2026-12-29). */
import { useEffect, useState } from 'react';
import { API } from '../lib/crs';
import { IS_WEB } from '../lib/platform';

const AGAIN_MS = [5_000, 15_000, 60_000];
/** An answer older than this is asked for again when the window is come back to. */
const FRESH_MS = 10 * 60_000;

export function useStaff(signedInAs: string | null): boolean {
  const [staff, setStaff] = useState(false);
  useEffect(() => {
    setStaff(false);
    if (!signedInAs && !IS_WEB) return;
    let live = true;
    let asking = false;
    let failed = 0;
    let answeredAt = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const ask = async () => {
      if (asking) return;
      asking = true;
      clearTimeout(timer);
      try {
        const r = await fetch(`${API}/web/admin/me`);
        if (!r.ok && r.status !== 401 && r.status !== 404) throw new Error(String(r.status));
        const role = r.ok ? ((await r.json()) as { role?: string }).role : null;
        failed = 0;
        answeredAt = Date.now();
        if (live) setStaff(role === 'admin' || role === 'manager');
      } catch {
        // Not a no: what was known stays.
        answeredAt = 0;
        if (live) timer = setTimeout(() => void ask(), AGAIN_MS[Math.min(failed++, AGAIN_MS.length - 1)]);
      } finally {
        asking = false;
      }
    };
    const back = () => {
      if (document.visibilityState === 'visible' && Date.now() - answeredAt > FRESH_MS) void ask();
    };
    void ask();
    window.addEventListener('focus', back);
    window.addEventListener('online', back);
    return () => {
      live = false;
      clearTimeout(timer);
      window.removeEventListener('focus', back);
      window.removeEventListener('online', back);
    };
  }, [signedInAs]);
  return staff;
}
