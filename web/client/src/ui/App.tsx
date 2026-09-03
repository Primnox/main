import { useCallback, useEffect, useMemo, useRef, useState, type ReactElement } from 'react';
import { createPrimnox, isConfigured } from '../setup';
import { createMockPrimnox } from '../dev/mock';
import { config } from '../config';
import { clearInstallCallback, completeInstall, readInstallCallback, type InstallCallback } from '../github/connect';
import { ChatsContext, HostContext, type ChatActions, type UiHost } from '@primnox/ui';
import { turnsOf } from '../runtime/reducer';
import { Sidebar, type Section } from '../components/Sidebar';
import { AuthGate } from './AuthGate';
import { VaultGate } from './VaultGate';
import { Settings } from './Settings';
import { Chat } from './Chat';
import { usePrimnox, useRuntime, useSession } from './hooks';
import { loadMeta, saveMeta, titleFrom, type ConversationMeta } from './conversations';

const MOCK = import.meta.env.VITE_MOCK === '1' || !isConfigured();

/* What the shared components are allowed to ask this app for.
 *
 * The components in `@primnox/ui` render in two apps with different backends,
 * so they never import a client — they read this. Desktop answers every method
 * against its loopback server. Web is Phase 1 and answers most of them with
 * nothing, which is stated here rather than discovered by a user pressing a
 * control that looks live.
 *
 * REAL:
 *   - `retry` — but not at this level. Retrying a turn means re-sending its
 *     text with the history that preceded it, and only Chat holds the turn
 *     list that reconstructs it, so Chat nests its own provider over this one
 *     with the working implementation. The stub here is what a package
 *     component OUTSIDE the transcript would get, and there is no such caller
 *     today.
 *
 * STUBBED, and why — none of these is "not wired up yet" in the sense of a
 * missing call; there is no server on the other end to call:
 *   - `apiBase` is '' because web serves no asset endpoints at all. Components
 *     build `${apiBase}/assets/...` hrefs from it; an empty base keeps those
 *     relative and dead rather than pointing at a plausible-looking URL.
 *   - `resolvePermission` — resolution travels as a sealed `permission.resolved`
 *     event. The reducer folds one, but nothing on web PRODUCES one, so there
 *     is no path from this button to a decision. It warns rather than throwing
 *     because PermissionBlock does not await the promise, and an unhandled
 *     rejection would be noise for a user who cannot act on it.
 *   - `answerQuestion` — unreachable rather than merely unimplemented: CRS/1.0-W
 *     defines no event carrying a model question, so `toTurn` hands every turn
 *     an empty `questions` array and QuestionBlock never mounts. Implemented
 *     anyway, and loudly, so that if a question ever does arrive the silence is
 *     explained instead of looking like a swallowed click.
 *   - `workspace` / `revert` — no workspace store. These REJECT on purpose:
 *     Canvas catches and renders "That document could not be opened", whereas
 *     resolving with `undefined` would crash it on the first property read.
 *   - `preview` / `revertAsset` — no asset store, same reasoning; AssetPreview
 *     catches and says so instead of spinning on "Reading…" forever.
 *   - `assetVersions` — resolves an empty lineage rather than rejecting, which
 *     is what "this file has no version history" looks like, and is true.
 */
const webHost: UiHost = {
  apiBase: '',
  async retry() {},
  async resolvePermission() {
    console.warn(
      'Primnox Web cannot resolve permissions: nothing produces the permission.resolved event yet.',
    );
  },
  async answerQuestion() {
    console.warn('Primnox Web cannot answer model questions: CRS/1.0-W carries no question event.');
  },
  async workspace() {
    throw new Error('Primnox Web has no workspace store.');
  },
  async revert() {
    throw new Error('Primnox Web has no workspace store.');
  },
  async preview() {
    throw new Error('Primnox Web has no asset store.');
  },
  async assetVersions() {
    return { versions: [], head: '', retention: 'history' };
  },
  async revertAsset() {
    throw new Error('Primnox Web has no asset store.');
  },
};

export function App() {
  /* Outermost, so every shared component has a host no matter which gate is
     showing — a component with no provider falls back to the package's
     `noopHost`, which is silent about being a no-op. */
  return (
    <HostContext.Provider value={webHost}>
      <Shell />
    </HostContext.Provider>
  );
}

function Shell() {
  const client = useMemo(() => (MOCK ? createMockPrimnox() : createPrimnox()), []);
  const started = useRef(false);
  const [banner, setBanner] = useState<string | null>(
    MOCK ? 'Mock mode — no Supabase / Render / GitHub. Sign in with any email + password.' : null,
  );

  const session = useSession(client.auth);
  const snap = usePrimnox(client);
  const runtime = useRuntime(client);

  const [section, setSection] = useState<Section>('chat');
  const [chatQuery, setChatQuery] = useState('');
  const [conversationId, setConversationId] = useState<string>(() => client.newConversationId());
  const [meta, setMeta] = useState<Record<string, ConversationMeta>>(() => loadMeta());
  const [editingId, setEditingId] = useState<string | null>(null);
  const [menuId, setMenuId] = useState<string | null>(null);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void client.init().catch((e) => setBanner(String(e)));
  }, [client]);

  useEffect(() => {
    if (session.status !== 'authenticated') return;
    let cb: InstallCallback | null;
    try {
      cb = readInstallCallback();
    } catch (e) {
      setBanner(e instanceof Error ? e.message : String(e));
      return;
    }
    if (!cb) return;
    clearInstallCallback(); // an authorization code is single-use
    setBanner('Connecting GitHub…');
    void completeInstall(
      { renderApiBase: config.renderApiBase, accessToken: client.auth.accessToken },
      cb,
    )
      .then(({ repoFullName }) => setBanner(`GitHub connected: ${repoFullName}`))
      .catch((e) => setBanner(`GitHub connect failed: ${e instanceof Error ? e.message : String(e)}`));
  }, [session.status, client]);

  useEffect(() => {
    if (!MOCK || snap.vault !== 'unlocked') return;
    if (client.listProfiles().length === 0) {
      void client.saveProfile({ name: 'Mock', provider: 'openrouter', model: 'echo', apiKey: 'mock' });
    }
  }, [snap.vault, client]);

  const update = useCallback((next: Record<string, ConversationMeta>) => {
    setMeta(next);
    saveMeta(next);
  }, []);

  /* A conversation earns a row once it has a turn. Titling from the first user
     message rather than at creation is why: an empty conversation has nothing
     to be called, and a list full of "New Chat" is a list you cannot read. */
  const rows = useMemo(() => {
    const ids = Object.keys(runtime.conversations);
    const out: ConversationMeta[] = [];
    for (const id of ids) {
      const turns = turnsOf(runtime, id);
      if (turns.length === 0) continue;
      const stored = meta[id];
      out.push(
        stored ?? {
          id,
          title: titleFrom(turns[0]?.userText),
          pinned: false,
          archived: false,
          created_at: turns[0]?.createdAt || Date.now(),
        },
      );
    }
    return out
      .filter((c) => !c.archived)
      .sort((a, b) => b.created_at - a.created_at);
  }, [runtime, meta]);

  const pinned = useMemo(() => rows.filter((c) => c.pinned), [rows]);
  const loose = useMemo(() => rows.filter((c) => !c.pinned), [rows]);

  const matches = useMemo(() => {
    const q = chatQuery.trim().toLowerCase();
    if (!q) return null;
    return rows.filter((c) => c.title.toLowerCase().includes(q));
  }, [rows, chatQuery]);

  const patch = useCallback(
    (id: string, fields: Partial<ConversationMeta>) => {
      const base =
        meta[id] ?? rows.find((c) => c.id === id) ?? {
          id, title: 'New Chat', pinned: false, archived: false, created_at: Date.now(),
        };
      update({ ...meta, [id]: { ...base, ...fields } });
    },
    [meta, rows, update],
  );

  const chatActions: ChatActions = useMemo(
    () => ({
      activeId: conversationId,
      // Folders are a desktop feature backed by a server-side table. Web has no
      // store for them, so the list is flat rather than pretending otherwise.
      folders: [],
      editingId,
      menuId,
      draggingId: null,
      setDragging: () => {},
      open: (id) => { setConversationId(id); setChatQuery(''); },
      setMenu: setMenuId,
      beginRename: setEditingId,
      commitRename: (id, title) => {
        patch(id, { title: title.trim() || 'New Chat' });
        setEditingId(null);
      },
      togglePin: (c) => patch(c.id, { pinned: !c.pinned }),
      move: () => {},
      archive: (id) => patch(id, { archived: true }),
      remove: (c) => patch(c.id, { archived: true }),
    }),
    [conversationId, editingId, menuId, patch],
  );

  const needsVault = snap.vault !== 'unlocked' || snap.pendingRecovery;
  const unlocked = session.status === 'authenticated' && !needsVault;
  const activeTitle = rows.find((c) => c.id === conversationId)?.title;

  const newChat = () => {
    setConversationId(client.newConversationId());
    setChatQuery('');
  };

  /* The gates own the whole window. A rail and a conversation list around a
     sign-in form would be chrome for an app you are not yet in. */
  let gate: ReactElement | null = null;
  if (session.status === 'loading') {
    gate = <div className="mx-auto mt-24 px-5 text-on-surface-variant">Loading…</div>;
  } else if (session.status !== 'authenticated') {
    gate = <AuthGate auth={client.auth} />;
  } else if (needsVault) {
    gate = <VaultGate client={client} state={snap.vault} pendingRecovery={snap.pendingRecovery} />;
  }

  const bannerEl = banner && (
    <button
      className="shrink-0 border-b border-dr-rule bg-surface px-4 py-2 text-left font-mono text-[11px] text-on-surface-variant"
      onClick={() => setBanner(null)}
    >
      {banner} <span className="text-primary">dismiss</span>
    </button>
  );

  if (gate) {
    return (
      <div className="flex h-screen w-full flex-col bg-surface text-on-surface font-sans overflow-clip">
        {bannerEl}
        <main className="flex min-h-0 flex-1 flex-col overflow-y-auto">{gate}</main>
      </div>
    );
  }

  return (
    <ChatsContext.Provider value={chatActions}>
    {/* `overflow-clip`, not `overflow-hidden`. `hidden` makes this a scroll
        container, and focusing anything inside one makes the browser scroll it
        into view — but with no scrollbar there is no way back. `clip` clips
        identically without ever becoming scrollable. */}
    <div className="flex flex-col h-screen w-full bg-surface text-on-surface font-sans overflow-clip">
      {bannerEl}

      {/* `min-h-0` is load-bearing: a flex child defaults to min-height:auto,
          which refuses to shrink below its content, so the row would grow past
          the viewport and push the scrollable panes off the bottom instead of
          scrolling inside them. */}
      <div className="flex flex-1 min-h-0 w-full overflow-clip">

        <Sidebar
          section={section}
          onSection={setSection}
          userName={session.session?.email ?? 'Primnox'}
          connected={snap.online}
          synced={snap.online}
          vaultUnlocked={snap.vault === 'unlocked'}
          chatQuery={chatQuery}
          onChatQuery={setChatQuery}
          onNewChat={newChat}
          pinned={pinned}
          loose={loose}
          matches={matches}
        />

        {section === 'chat' ? (
          <Chat
            client={client}
            conversationId={conversationId}
            title={activeTitle}
            chatsOpen
            connected={snap.online}
            onShowChats={() => {}}
            onOpenSettings={() => setSection('settings')}
          />
        ) : (
          <main className="relative flex-1 flex flex-col min-w-0 overflow-y-auto">
            <Settings client={client} auth={client.auth} onClose={() => setSection('chat')} />
          </main>
        )}
      </div>
    </div>
    </ChatsContext.Provider>
  );
}
