import { ApiError, friendlyError } from '../../lib/crs';

/* The Code tab's backend (primnox2/coding) answers a refused request with a
 * sentence meant for the person: "C:\x does not exist.", "fatal: 'origin'
 * does not appear to be a git repository". friendlyError replaces every 400
 * with a generic line, which hid exactly what to fix; here the backend's own
 * words are kept, and anything else goes through friendlyError as before. */
export function codeError(e: unknown): string {
  if (e instanceof ApiError && e.status === 400 && e.message && !/^\d{3}\s/.test(e.message)) {
    return e.message.replace(/^fatal:\s*/i, '').split('\n').filter(Boolean).slice(0, 3).join(' ');
  }
  return friendlyError(e);
}
