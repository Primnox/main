import { stopSharesOf } from '../../lib/shareChat';
import { chatHasFiles } from '../workspace/tabs';
import { happened } from '../dropMood';
import { useCallback, useEffect, useRef, useState } from 'react';
import { CrsSocket, api, emptyState, friendlyError, reduce, turnsFromHistory, type Adjust, type ConversationState } from '../../lib/crs';
import { markedNow } from '../markers';

import { IS_REMOTE, IS_WEB } from '../../lib/platform';
import { noteReplyEvent, seenReply } from './replyMarks';

const ENDED = new Set(['turn.completed', 'turn.failed', 'turn.cancelled']);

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
    const { turns, head, incognito, gone, memory_off: memoryOff } = history;
    if (mine !== openSeq.current) return;          // a later open won
    setOpenError(null);
    seenReply(id, turns.some((t: { status: string }) => !['completed', 'failed', 'cancelled'].includes(t.status)));
    setState((s) => ({
      ...s,
      id,
      turns: turnsFromHistory(turns),
      cursor: Math.max(s.cursor, head),
      incognito: !!incognito,
      gone: !!gone,
      memoryOff: !!memoryOff && !incognito,
    }));
    socketRef.current?.resubscribe([id]);
  }, []);

  const newChat = useCallback(
    async (incognito = false, folderId: string | null = null) => {
      /* An empty chat is used again, and may have been begun for a project. */
      const filed = async (id: string) => {
        const row = listRef.current.find((c) => c.id === id);
        if ((row?.folder_id ?? null) !== folderId) {
          await api.updateConversation(id, { folder_id: folderId });
          await refreshList();
        }
        return id;
      };
      /* Already on a chat nobody has written in: that IS a new chat. Making
         another left a trail of empty "New Chat" rows, one per click. */
      const current = stateRef.current;
      if (!incognito && current.id && !current.incognito && !current.gone && current.turns.length === 0 && !chatHasFiles(current.id)) {
        return filed(current.id);
      }
      /* Nor while another chat nobody has written in is sitting in the list:
         go back to that one. Otherwise each New chat pressed from a chat with
         something in it left one more empty row behind. */
      const spare = !incognito && listRef.current.find((c) => !c.incognito && (c.turn_count ?? 0) === 0 && c.id !== current.id && !chatHasFiles(c.id));
      if (spare) {
        await openConversation(spare.id);
        return filed(spare.id as string);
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
      if (folderId) await api.updateConversation(c.id, { folder_id: folderId });
      await refreshList();
      if (mine !== openSeq.current) return c.id as string;   // a chat was picked meanwhile: this one waits in the list
      setState((s) => ({ ...s, id: c.id, turns: [], incognito, gone: false, memoryOff: false }));
      socketRef.current?.resubscribe([c.id]);
      return c.id as string;
    },
    [refreshList, openConversation, endIncognitoIfLeaving],
  );

  /* What the app opens by itself as it starts: the chat its address names, or a new one. It
     waits for the list, and New chat pressed before that was taken back when the list came
     and the last chat opened over it (2 of 9 runs of qa/web/monkey.spec.ts, 2026-12-23). */
  const openFirst = useCallback(
    async (id?: string) => {
      if (openSeq.current > 0) return;
      await (id ? openConversation(id) : newChat());
    },
    [openConversation, newChat],
  );

  /* Throws on failure so the composer can hand the words (and attachments)
     back instead of clearing them into nothing. The list is re-read after a
     send because the backend retitles a "New Chat" from its first message. */
  const sendMessage = useCallback(
    async (text: string, assetIds: string[] = []) => {
      const id = stateRef.current.id;
      if (!id || (!text.trim() && !assetIds.length)) return;
      await api.send(id, text.trim(), assetIds, undefined, markedNow(id));
      refreshList().catch(() => undefined);
    },
    [refreshList],
  );

  /* Before the first message only: the backend refuses once the chat has one. */
  const setMemoryOff = useCallback(async (off: boolean) => {
    const id = stateRef.current.id;
    if (!id) return;
    await api.updateConversation(id, { memory_off: off });
    setState((s) => (s.id === id ? { ...s, memoryOff: off } : s));
  }, []);

  const cancelTurn = useCallback((turnId: string) => api.cancel(turnId), []);
  const retryTurn = useCallback(
    (turnId: string, text?: string, modelProfile?: string, adjust?: Adjust) => api.retry(turnId, text, modelProfile, adjust, stateRef.current.id ? markedNow(stateRef.current.id) : []),
    [],
  );
  const retryFocusedTurn = useCallback((turnId: string) => api.retryFocused(turnId), []);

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

  // Deleted on another tab or device while open here (Primnox Web).
  useEffect(() => {
    const gone = (e: Event) => void leave((e as CustomEvent<string>).detail).catch(() => undefined);
    window.addEventListener('primnox:chat-gone', gone);
    return () => window.removeEventListener('primnox:chat-gone', gone);
  }, [leave]);

  /* A browser wrote something, and it is in this PC's database now (backend sync/worker.py). The list and the open chat
     are read again; one that is being answered here waits for the end of that reply, which a reload would take off the screen. */
  const behind = useRef<string | null>(null);
  const synced = useRef<(what: { chats?: string[]; gone?: string[]; list?: boolean; memory?: boolean }) => void>(() => undefined);
  synced.current = (what) => {
    if (what.memory) window.dispatchEvent(new Event('pnx:memories'));       // the Memory screen reads again
    const open = stateRef.current.id;
    if (open && what.gone?.includes(open)) {
      void leave(open).catch(() => undefined);
      return;
    }
    if (what.list || what.gone?.length) refreshList().catch(() => undefined);
    if (!open || !what.chats?.includes(open)) return;
    if (stateRef.current.turns.some((t) => !ENDED.has(`turn.${t.status}`))) behind.current = open;
    else openConversation(open).catch(() => undefined);
  };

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
      stopSharesOf(id);
      happened('forget');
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

  const setFolderInstructions = useCallback(
    async (id: string, instructions: string) => {
      await api.setFolderInstructions(id, instructions);
      await refreshList();
    },
    [refreshList],
  );

  const setFolderMemoryOff = useCallback(
    async (id: string, off: boolean) => {
      await api.setFolderMemoryOff(id, off);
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
        // Named by the model after its reply (chat/titles.py): the rail shows it.
        noteReplyEvent(e, stateRef.current.id);
        if (e.kind === 'conversation.titled') refreshList().catch(() => undefined);
        if (e.kind === 'chats.synced') synced.current(e.payload);
        setState((s) => reduce(s, e));
        const open = stateRef.current.id;
        if (open && open === behind.current && e.conversation_id === open && ENDED.has(e.kind)) {
          behind.current = null;
          openConversation(open).catch(() => undefined);
        }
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
      if (document.visibilityState !== 'visible') return;
      refreshList().catch(() => undefined);
      // They are here: what was written in a browser meanwhile is fetched now, not at the next look.
      if (!IS_WEB && !IS_REMOTE) api.webSyncNow().catch(() => undefined);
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
    openFirst,
    sendMessage,
    setMemoryOff,
    cancelTurn,
    retryTurn,
    retryFocusedTurn,
    refreshList,
    renameConversation,
    setPinned,
    moveToFolder,
    archiveConversation,
    deleteConversation,
    createFolder,
    renameFolder,
    deleteFolder,
    setFolderInstructions,
    setFolderMemoryOff,
  };
}

export type ChatApi = ReturnType<typeof useChat>;
