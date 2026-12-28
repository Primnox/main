/* Whether this tab is using one of the person's PCs, and which.
 *
 * Kept in localStorage with the account it belongs to, so it survives a
 * reload (switching in or out reloads the page: lib/platform.ts reads it once,
 * at load) and doesn't carry over to someone else signing in on this browser.
 * Nothing secret is kept: a PC is reached because this browser is signed in
 * to the same account, and each link makes its own keys. */

/** Read by lib/platform.ts at load: present means this tab shows a PC, not Primnox Web. */
export const USING = 'primnox.remote.use';

export type Using = { uid: string; device: string; name: string };

export function usingNow(): Using | null {
  try {
    const u = JSON.parse(localStorage.getItem(USING) ?? 'null') as Using | null;
    return u && typeof u.uid === 'string' && typeof u.device === 'string' ? { ...u, name: String(u.name ?? '') } : null;
  } catch {
    return null;
  }
}

/** Show this PC in this tab from the next load on (null: back to Primnox Web), and reload. */
export function switchTo(u: Using | null, reload = () => window.location.reload()): void {
  setSentOff(null);
  try {
    if (u) localStorage.setItem(USING, JSON.stringify(u));
    else localStorage.removeItem(USING);
  } catch {
    /* no storage (a private window): nothing to switch */
    return;
  }
  reload();
}

const SENT_OFF = 'primnox.remote.sent-off';

/** Whether somebody at this PC disconnected this tab. Kept for the tab, through a reload: a phone reloads a
 *  page it had put away, and that would have brought it back with nobody asking. */
export function sentOff(device: string): boolean {
  try {
    return sessionStorage.getItem(SENT_OFF) === device;
  } catch {
    return false;
  }
}

export function setSentOff(device: string | null): void {
  try {
    if (device) sessionStorage.setItem(SENT_OFF, device);
    else sessionStorage.removeItem(SENT_OFF);
  } catch {
    /* no storage: it holds until the reload */
  }
}

/** What the PC calls this browser while it is connected. */
export function browserLabel(ua = typeof navigator === 'undefined' ? '' : navigator.userAgent): string {
  const browser = /Edg\//.test(ua) ? 'Edge' : /OPR\//.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox'
    : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : 'A browser';
  const os = /Windows/.test(ua) ? 'Windows' : /Android/.test(ua) ? 'Android' : /iPhone|iPad/.test(ua) ? 'iOS'
    : /Mac OS X/.test(ua) ? 'macOS' : /Linux/.test(ua) ? 'Linux' : '';
  return os ? `${browser} on ${os}` : browser;
}
