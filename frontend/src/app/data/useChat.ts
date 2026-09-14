import { useCallback, useEffect, useRef, useState } from 'react';
import { CrsSocket, api, emptyState, reduce, turnsFromHistory, type ConversationState } from '../../lib/crs';

/* Real backend wiring for the chat and the conversation list.
 *
 * Protocol details (dedup, out-of-order buffering, append-only tokens) live
 * in lib/crs.ts and are reused unchanged — CrsSocket/reduce are the same fold
 * the old App.tsx trusted, not a reimplementation of it.
 *
 * Every mutation that changes the list (rename, pin, file, archive, delete,
 * folders) re-reads it from the backend afterwards rather than patching local
 * state: the server orders pinned rows, stamps updated_at and counts folder
 * members, and a local guess at any of those is a second source of truth
 * that drifts.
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
    return list as any[];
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
      return c.id as string;
    },
    [refreshList],
  );

  /* Throws on failure so the composer can hand the words (and attachments)
     back instead of clearing them into nothing. The list is re-read after a
     send because the backend retitles a "New Chat" from its first message. */
  const sendMessage = useCallback(
    async (text: string, assetIds: string[] = []) => {
      const id = stateRef.current.id;
      if (!id || !text.trim()) return;
      await api.send(id, text.trim(), assetIds);
      refreshList().catch(() => undefined);
    },
    [refreshList],
  );

  const cancelTurn = useCallback((turnId: string) => api.cancel(turnId), []);
  const retryTurn = useCallback((turnId: string) => api.retry(turnId), []);

  /* After the open conversation goes away (deleted, archived, or an incognito
     chat ended), land on the next one rather than on an empty id that the
     composer cannot send to. */
  const leave = useCallback(
    async (goneId: string) => {
      const list = await refreshList();
      if (stateRef.current.id !== goneId) return;
      const next = list.find((c) => c.id !== goneId);
      if (next) await openConversation(next.id);
      else await newChat();
    },
    [refreshList, openConversation, newChat],
  );

  const renameConversation = useCallback(
    async (id: string, title: string) => {
      await api.updateConversation(id, { title });
      await refreshList();
    },
    [refreshList],
  );

  const setPinned = useCallback(
    async (id: string, pinned: boolean) => {
      await api.updateConversation(id, { pinned });
      await refreshList();
    },
    [refreshList],
  );

  const moveToFolder = useCallback(
    async (id: string, folderId: string | null) => {
      await api.updateConversation(id, { folder_id: folderId });
      await refreshList();
    },
    [refreshList],
  );

  const archiveConversation = useCallback(
    async (id: string) => {
      await api.updateConversation(id, { archived: true });
      await leave(id);
    },
    [leave],
  );

  const deleteConversation = useCallback(
    async (id: string) => {
      await api.closeConversation(id);
      await leave(id);
    },
    [leave],
  );

  const createFolder = useCallback(
    async (name: string) => {
      const folder = await api.createFolder(name);
      await refreshList();
      return folder as { id: string; name: string };
    },
    [refreshList],
  );

  const renameFolder = useCallback(
    async (id: string, name: string) => {
      await api.renameFolder(id, name);
      await refreshList();
    },
    [refreshList],
  );

  const deleteFolder = useCallback(
    async (id: string) => {
      await api.deleteFolder(id);
      await refreshList();
    },
    [refreshList],
  );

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

  return {
    conversations,
    folders,
    conversationsLoaded,
    state,
    openConversation,
    newChat,
    sendMessage,
    cancelTurn,
    retryTurn,
    refreshList,
    renameConversation,
    setPinned,
    moveToFolder,
    archiveConversation,
    deleteConversation,
    createFolder,
    renameFolder,
    deleteFolder,
  };
}

export type ChatApi = ReturnType<typeof useChat>;
