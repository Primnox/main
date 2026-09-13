import { useCallback, useEffect, useRef, useState } from 'react';
import { CrsSocket, api, emptyState, reduce, turnsFromHistory, type ConversationState } from '../../lib/crs';

/* Real backend wiring for the rewrite — scoped to what the new UI actually
 * needs (list + one active conversation's live state), not a port of every
 * one of App.tsx's ~20 state variables. Folder/pin/drag mutations, canvas,
 * asset viewers, and model switching stay out of this hook; they're
 * unrelated to "does the new chat UI work against real data" and can be
 * added when the screens that need them get wired next.
 *
 * Protocol details (dedup, out-of-order buffering, append-only tokens) live
 * in lib/crs.ts and are reused unchanged — CrsSocket/reduce are the same
 * fold the existing App.tsx already trusts, not a reimplementation of it.
 */
export function useChat() {
  const [conversations, setConversations] = useState<any[]>([]);
  const [folders, setFolders] = useState<any[]>([]);
  const [conversationsLoaded, setConversationsLoaded] = useState(false);
  const [state, setState] = useState<ConversationState>(emptyState());
  const stateRef = useRef(state);
  stateRef.current = state;
  const socketRef = useRef<CrsSocket | null>(null);

  const refreshList = useCallback(async () => {
    const { conversations: list, folders: fl } = await api.listConversations();
    setConversations(list);
    setFolders(fl ?? []);
    setConversationsLoaded(true);
    return list;
  }, []);

  const openConversation = useCallback(async (id: string) => {
    const { turns, head, incognito, gone } = await api.history(id);
    setState((s) => ({
      ...s,
      id,
      turns: turnsFromHistory(turns),
      cursor: Math.max(s.cursor, head),
      incognito: !!incognito,
      gone: !!gone,
    }));
    socketRef.current?.resubscribe();
  }, []);

  const newChat = useCallback(
    async (incognito = false) => {
      const c = await api.createConversation(incognito ? 'Incognito' : 'New Chat', incognito);
      await refreshList();
      setState((s) => ({ ...s, id: c.id, turns: [], incognito, gone: false }));
      socketRef.current?.resubscribe();
    },
    [refreshList],
  );

  const sendMessage = useCallback(async (text: string) => {
    const id = stateRef.current.id;
    if (!id || !text.trim()) return;
    await api.send(id, text.trim());
  }, []);

  useEffect(() => {
    const socket = new CrsSocket({
      onEvent: (e) => setState((s) => reduce(s, e)),
      onStatus: ({ connected, synced }) => setState((s) => ({ ...s, connected, synced })),
      getCursor: () => stateRef.current.cursor,
      getConversations: () => (stateRef.current.id ? [stateRef.current.id] : []),
      onResyncRequired: () => {
        const id = stateRef.current.id;
        if (id) openConversation(id);
      },
    });
    socketRef.current = socket;
    socket.connect();
    refreshList();

    return () => socket.close();
    // Intentionally once on mount — openConversation/refreshList are stable
    // (useCallback, no deps that change), and the socket must not reconnect
    // every time either of them is called.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return { conversations, folders, conversationsLoaded, state, openConversation, newChat, sendMessage, refreshList };
}
