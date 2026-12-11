/* Whether Primnox says a reply is ready (or failed, or needs approval) while it
 * is in the background: a system notification when allowed, and a mark in the
 * window title. On unless the person turned it off in Settings > General. */
const KEY = 'primnox.notifyWhenReady';

export function readNotifyWhenReady(): boolean {
  try {
    return window.localStorage.getItem(KEY) !== 'off';
  } catch {
    return true;
  }
}

export function setNotifyWhenReady(on: boolean) {
  try {
    if (on) window.localStorage.removeItem(KEY);
    else window.localStorage.setItem(KEY, 'off');
  } catch {
    /* storage blocked: it holds until a reload */
  }
}
