import { useCallback, useEffect, useRef, useState } from 'react';
import { CrsSocket, api, emptyState, friendlyError, reduce, turnsFromHistory, type ConversationState } from '../../lib/crs';

/* Why the screen has no chat to show, when it is because something failed.
   `id` is the chat that would not open; null means a new chat could not be
   made. Every failure here used to be swallowed, which left "Loading your
   chats…" or "Opening your chat…" spinning for ever with nothing to press. */
export type OpenError = { id: string | null; message: string };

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
/* A background task ("/task …", kernel/background.py) says when it needs the
   person or has finished, if Primnox is not the window in front. The browser's
   Notification API; nothing is shown if it was not allowed. */
const TASK_EVENTS: Record<string, string> = {
  'permission.request': 'A background task is waiting for your OK',
  'question.asked': 'A background task has a question for you',
  'turn.completed': 'A background task is done',
  'turn.failed': 'A background task stopped',
};

function isTaskText(text: string | undefined): boolean {
  return /^\s*\/(?:task|background|bg)\b/i.test(text ?? '');
}

export function askToNotify(): void {
  try {
    if (typeof Notification !== 'undefined' && Notification.permission === 'default') {
      void Notification.requestPermission();
    }
  } catch {
    /* no notifications here */
  }
}

function notifyTask(e: any, state: any): void {
  const title = TASK_EVENTS[e?.kind];
  if (!title || typeof document === 'undefined' || !document.hidden) return;
  const turn = state?.turns?.find((t: any) => t.id === e.turn_id);
  if (!turn || !isTaskText(turn.userText)) return;
  try {
    if (typeof Notification !== 'undefined' && Notification.permission === 'granted') {
      new Notification(title, { body: turn.userText.replace(/^\s*\/\w+\s*/, '').slice(0, 120) });
    }
  } catch {
    /* no notifications here */
  }
}

export const CONVERSATIONS_CHANGED = 'pnx-conversations-changed';

export function useChat() {
  const [conversations, setConversations] = useState<any[]>([]);
  const [folders, setFolders] = useState<any[]>([]);
  const [conversationsLoaded, setConversationsLoaded] = useState(false);
  const [listError, setListError] = useState<string | null>(null);
  const [openError, setOpenError] = useState<OpenError | null>(null);
  const listRef = useRef<any[]>([]);
  listRef.current = conversations;
  const [state, setState] = useState<ConversationState>(emptyState());
  const stateRef = useRef(state);
  stateRef.current = state;
  const socketRef = useRef<CrsSocket | null>(null);
  /* Which open the screen is waiting on. Clicking A then B quickly used to let
     A's slower history land last and replace B — the rail said B, the
     transcript was A. Only the latest request may apply. */
  const openSeq = useRef(0);

  const refreshList = useCallback(async () => {
    try {
      const { conversations: list, folders: fl } = await api.listConversations();
      setConversations(list);
      setFolders(fl ?? []);
      setConversationsLoaded(true);
      setListError(null);
      return list as any[];
    } catch (e) {
      setListError(friendlyError(e));
      throw e;
    }
  }, []);
  /* The socket is set up once; it reaches the current refreshList through this. */
  const refreshListRef = useRef(refreshList);
  refreshListRef.current = refreshList;

  /* Leaving an incognito chat ends it. It used to stay in the rail, survive a
     reload, and be offered back by "Pick up where you left off" — with the
     name, email and phone number in it — until someone found "End incognito
     chat" in a menu. */
  const endIncognitoIfLeaving = useCallback((nextId: string | null) => {
    const current = stateRef.current;
    if (current.incognito && current.id && current.id !== nextId) {
      api.closeConversation(current.id).catch(() => undefined);
    }
  }, []);

  /* Something outside the chat screen added conversations (an import from
     Settings). It has no handle on this hook, so it says so on the window. */
  useEffect(() => {
    const refresh = () => {
      refreshList().catch(() => undefined);
    };
    window.addEventListener(CONVERSATIONS_CHANGED, refresh);
    return () => window.removeEventListener(CONVERSATIONS_CHANGED, refresh);
  }, [refreshList]);

  const openConversation = useCallback(async (id: string) => {
    endIncognitoIfLeaving(id);
    const mine = ++openSeq.current;
    let history;
    try {
      history = await api.history(id);
    } catch (e) {
      if (mine === openSeq.current) setOpenError({ id, message: friendlyError(e) });
      throw e;
    }
    const { turns, head, incognito, gone } = history;
    if (mine !== openSeq.current) return;          // a later open won
    setOpenError(null);
    setState((s) => ({
      ...s,
      id,
      turns: turnsFromHistory(turns),
      cursor: Math.max(s.cursor, head),
      incognito: !!incognito,
      gone: !!gone,
    }));
    socketRef.current?.resubscribe([id]);
  }, []);

  const newChat = useCallback(
    async (incognito = false) => {
      /* Already on a chat nobody has written in: that IS a new chat. Making
         another left a trail of empty "New Chat" rows, one per click. */
      const current = stateRef.current;
      if (!incognito && current.id && !current.incognito && !current.gone && current.turns.length === 0) {
        return current.id;
      }
      /* Nor while another chat nobody has written in is sitting in the list:
         go back to that one. Otherwise each New chat pressed from a chat with
         something in it left one more empty row behind. */
      const spare = !incognito && listRef.current.find((c) => !c.incognito && (c.turn_count ?? 0) === 0 && c.id !== current.id);
      if (spare) {
        await openConversation(spare.id);
        return spare.id as string;
      }
      endIncognitoIfLeaving(null);
      const mine = ++openSeq.current;                 // nothing still loading may land over it
      let c;
      try {
        c = await api.createConversation(incognito ? 'Incognito' : 'New Chat', incognito);
      } catch (e) {
        if (mine === openSeq.current) setOpenError({ id: null, message: friendlyError(e) });
        throw e;
      }
      setOpenError(null);
      await refreshList();
      setState((s) => ({ ...s, id: c.id, turns: [], incognito, gone: false }));
      socketRef.current?.resubscribe([c.id]);
      return c.id as string;
    },
    [refreshList, openConversation, endIncognitoIfLeaving],
  );

  /* Throws on failure so the composer can hand the words (and attachments)
     back instead of clearing them into nothing. The list is re-read after a
     send because the backend retitles a "New Chat" from its first message. */
  const sendMessage = useCallback(
    async (text: string, assetIds: string[] = []) => {
      const id = stateRef.current.id;
      if (!id || !text.trim()) return;
      if (isTaskText(text)) askToNotify();
      await api.send(id, text.trim(), assetIds);
      refreshList().catch(() => undefined);
    },
    [refreshList],
  );

  const cancelTurn = useCallback((turnId: string) => api.cancel(turnId), []);
  const retryTurn = useCallback((turnId: string) => api.retry(turnId), []);
  const retryFocusedTurn = useCallback((turnId: string) => api.retryFocused(turnId), []);
  const regenerateTurn = useCallback((turnId: string) => api.regenerate(turnId), []);
  const editTurn = useCallback((turnId: string, text: string) => api.editTurn(turnId, text), []);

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
      onEvent: (e) => {
        setState((s) => reduce(s, e));
        // A chat filed itself into a project (chat/autofile.py): the sidebar's
        // folders changed under it.
        if (e.kind === 'turn.notice' && e.payload?.code === 'auto_filed') {
          refreshListRef.current?.().catch(() => undefined);
        }
        notifyTask(e, stateRef.current);
      },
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
    /* An incognito chat still listed at startup was left open when the window
       closed or reloaded. Nothing will ever return to it, and "nothing is
       saved" means it should not be sitting in the rail. */
    refreshList()
      .then(async (list) => {
        const leftovers = list.filter((c) => c.incognito);
        if (leftovers.length === 0) return;
        await Promise.all(leftovers.map((c) => api.closeConversation(c.id).catch(() => undefined)));
        await refreshList();
      })
      .catch(() => undefined);

    /* Another window may have archived, renamed or deleted a chat. Re-read
       the list when this one comes back to the front, so it does not keep
       sending into a conversation it can no longer see. */
    const onFocus = () => {
      if (document.visibilityState === 'visible') refreshList().catch(() => undefined);
    };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);

    return () => {
      socket.close();
      window.removeEventListener('focus', onFocus);
      document.removeEventListener('visibilitychange', onFocus);
    };
    // Intentionally once on mount — openConversation/refreshList are stable
    // (useCallback, no deps that change), and the socket must not reconnect
    // every time either of them is called.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return {
    conversations,
    folders,
    conversationsLoaded,
    listError,
    openError,
    dismissOpenError: () => setOpenError(null),
    state,
    openConversation,
    newChat,
    sendMessage,
    cancelTurn,
    retryTurn,
    retryFocusedTurn,
    regenerateTurn,
    editTurn,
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
