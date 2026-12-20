/* Your own status line under the Code box (backend coding/status_line.py): a command in your
 * code_settings.json prints it. Asked again when a request ends and every 15 seconds while the
 * session is open; nothing at all when no command is set. */
import { useEffect, useState } from 'react';
import { api } from '../../lib/crs';

export const STATUS_EVERY_MS = 15_000;

export function useStatusLine(sessionId: string, settledCount: number): string | null {
  const [line, setLine] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    let timer: number | undefined;
    const ask = () => {
      api.codeStatusLine(sessionId)
        .then((r) => {
          if (!live) return;
          setLine(r.line ?? null);
          // No command set: stop asking until the session is opened again.
          if (r.line !== null || r.error) timer = window.setTimeout(ask, STATUS_EVERY_MS);
        })
        .catch(() => undefined);
    };
    ask();
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [sessionId, settledCount]);
  return line;
}
