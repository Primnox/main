import { useCallback, useEffect, useRef, useState } from 'react';
import { CrsSocket, api, friendlyError, type CodeSessionRow } from '../../lib/crs';
import { emptyCode, foldCode, mergeHistory, type CodeState } from './codeFold';

/* The list of Code sessions and the recent project folders. */
export function useCodeSessions() {
  const [sessions, setSessions] = useState<CodeSessionRow[]>([]);
  const [recentFolders, setRecentFolders] = useState<string[]>([]);
  const [editors, setEditors] = useState<{ vscode: boolean }>({ vscode: false });
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const data = await api.codeSessions();
      setSessions(data.sessions ?? []);
      setRecentFolders(data.recent_folders ?? []);
      setEditors(data.editors ?? { vscode: false });
      setError(null);
    } catch (e) {
      setError(friendlyError(e));
    } finally {
      setLoaded(true);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const create = useCallback(
    async (folder: string) => {
      const row = await api.createCodeSession(folder);
      await refresh();
      return row;
    },
    [refresh],
  );

  /* A session is a conversation, so rename, pin and archive are the
     conversation's own PATCH; the list is read again after each. */
  const update = useCallback(
    async (id: string, patch: { title?: string; pinned?: boolean; archived?: boolean }) => {
      await api.updateConversation(id, patch);
      await refresh();
    },
    [refresh],
  );

  return { sessions, recentFolders, editors, loaded, error, refresh, create, update };
}

/* One open session: everything it has done so far, then live.
 *
 * Opening reads the stored events (GET /code/sessions/{id}/events, every step
 * with its diff and output) and the history (for turns whose events are gone),
 * then follows the same /ws stream the chat folds, from the head that read
 * returned, so nothing between the read and the subscription is lost. */
export function useCodeSession(id: string | null, onTurnSettled?: () => void) {
  const [state, setState] = useState<CodeState>(emptyCode());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [connected, setConnected] = useState(false);
  const cursor = useRef(0);
  const settled = useRef(onTurnSettled);
  settled.current = onTurnSettled;

  const load = useCallback(async (sid: string) => {
    setLoading(true);
    try {
      const [ev, hist] = await Promise.all([api.codeEvents(sid), api.history(sid)]);
      let next = emptyCode();
      for (const e of ev.events ?? []) next = foldCode(next, e);
      next = mergeHistory(next, hist.turns ?? []);
      cursor.current = Math.max(ev.head ?? 0, hist.head ?? 0, next.cursor);
      setState({ ...next, cursor: cursor.current });
      setError(null);
    } catch (e) {
      setError(friendlyError(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setState(emptyCode());
    cursor.current = 0;
    if (!id) return undefined;
    let socket: CrsSocket | null = null;
    let alive = true;
    load(id).then(() => {
      if (!alive) return;
      socket = new CrsSocket({
        onEvent: (e) => {
          if (e.sequence != null && e.sequence > cursor.current) cursor.current = e.sequence;
          if (e.conversation_id !== id) return;
          setState((s) => foldCode(s, e));
          if (e.kind === 'turn.completed' || e.kind === 'turn.failed' || e.kind === 'turn.cancelled') {
            settled.current?.();
          }
        },
        onStatus: ({ connected: c }) => setConnected(c),
        getCursor: () => cursor.current,
        getConversations: () => [id],
        onResyncRequired: () => {
          load(id);
        },
      });
      socket.connect();
    });
    return () => {
      alive = false;
      socket?.close();
    };
  }, [id, load]);

  const send = useCallback(
    async (text: string) => {
      if (!id || !text.trim()) return;
      await api.send(id, text.trim());
    },
    [id],
  );
  const cancel = useCallback((turnId: string) => api.cancel(turnId), []);
  const retry = useCallback((turnId: string) => api.retry(turnId), []);
  const answer = useCallback((jobId: string, choice: string) => api.resolvePermission(jobId, choice), []);

  return { state, loading, error, connected, send, cancel, retry, answer };
}
