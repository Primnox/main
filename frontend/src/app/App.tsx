import { useEffect, useRef, useState } from 'react';
import { Spinner, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { FluentRail, FluentTitleBar, type RailView } from '@primnox/ui';
import { useChat } from './data/useChat';
import { GlobalSearch } from './GlobalSearch';
import { RecentsPanel } from './RecentsPanel';
import { ChatView } from './views/ChatView';
import { ProjectsView } from './views/ProjectsView';
import { MemoryView } from './views/MemoryView';
import { NotesView } from './views/NotesView';
import { CalendarView } from './views/CalendarView';
import { TasksView } from './views/TasksView';
import { ReminderAlerts } from './ReminderAlerts';
import { OpenItemContext, type OpenTarget } from './data/openItem';
import { MotionRoot } from './motionKit';
import { LibraryView } from './views/LibraryView';
import { StudyView } from './views/StudyView';
import { SettingsView, type SettingsTab } from './views/SettingsView';
import { useWindowWidth } from './useWidth';

/* Below these window widths the rail and the context panel stop taking room
   from the conversation: the rail stays as icons (its full form opens over
   the page), and the context panel floats over the transcript. Side by side,
   at a half-screen window they left the conversation a 200px strip, and at
   phone width 79px. */
const RAIL_INLINE_MIN = 900;
const PANEL_INLINE_MIN = 1100;
import { AccountGate } from './account/AccountGate';
import { UpdateButton } from './updates/UpdateButton';
import { UsageButton } from './UsagePanel';
import { UpdateProvider } from './updates/UpdateContext';
import { useAccount } from './account/context';

const useStyles = makeStyles({
  frame: {
    display: 'flex',
    flexDirection: 'column',
    height: '100vh',
    width: '100%',
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorNeutralForeground1,
    overflow: 'hidden',
  },
  body: {
    position: 'relative',
    display: 'flex',
    flex: 1,
    minHeight: 0,
  },
  railScrim: { position: 'absolute', inset: 0, zIndex: 29, backgroundColor: tokens.colorBackgroundOverlay },
  railOverlay: {
    position: 'absolute',
    top: 0,
    left: 0,
    bottom: 0,
    zIndex: 30,
    display: 'flex',
    maxWidth: '100%',
    boxShadow: tokens.shadow28,
    backgroundColor: tokens.colorNeutralBackground3,
  },
  loading: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingVerticalM,
    color: tokens.colorNeutralForeground3,
  },
  main: {
    flex: 1,
    minWidth: 0,
    display: 'flex',
    flexDirection: 'column',
  },
  /* Keyed by the screen, so switching screens plays motion.css's .pmx-view
     once; within a screen nothing remounts. */
  view: {
    flex: 1,
    minWidth: 0,
    minHeight: 0,
    display: 'flex',
    flexDirection: 'column',
  },
});

/* Primnox's app shell. Every screen reads the real backend:
 *
 *   Chat      — useChat (socket fold + conversation/folder mutations)
 *   Projects  — folders and the conversations filed in them
 *   Notes     — documents authored in chat (/workspaces)
 *   Library   — every stored file (/assets)
 *   Memory    — permanent memory (/memories)
 *   Tasks     — to-dos and reminders (/todos, /reminders); reminders that
 *               go off show over every screen (ReminderAlerts)
 *   Calendar  — Primnox's calendar and Google's, with tasks due on each day
 */
/* Newest activity first, whatever is pinned. */
const byRecency = <T extends { updated_at?: number | null }>(list: T[]): T[] =>
  [...list].sort((a, b) => (b.updated_at ?? 0) - (a.updated_at ?? 0));

/* Nothing below mounts — no socket, no conversation load — until someone has
 * signed in once. The gate answers from a local file, so this costs a signed-in
 * user nothing, online or off.
 *
 * Updates sit outside the gate: a build whose sign-in is broken must still be
 * able to receive the one that fixes it. */
export function App() {
  return (
    <UpdateProvider>
      <AccountGate>
        <Shell />
      </AccountGate>
    </UpdateProvider>
  );
}

function Shell() {
  const styles = useStyles();
  // The signed-in Primnox account — the gate guarantees there is one here.
  // A name is optional (email sign-ups have none), so the email's local part
  // stands in for it.
  const { account } = useAccount();
  const accountName = account.user?.name || account.user?.email?.split('@')[0] || '';
  const [activeView, setActiveView] = useState<RailView>('chats');
  // Study puts its breadcrumb and model chip in the title bar, as the board does.
  const [studyTitle, setStudyTitle] = useState<React.ReactNode>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<SettingsTab>('General');
  const [searchOpen, setSearchOpen] = useState(false);
  const [contextOpen, setContextOpen] = useState(true);
  const [documentId, setDocumentId] = useState<string | null>(null);
  /* Remembered per window: someone who collapses the rail wants the room on
     the next launch too. Storage can throw (private mode, blocked site data),
     in which case the rail simply starts open. */
  const [railCollapsed, setRailCollapsed] = useState(() => {
    try {
      return localStorage.getItem('primnox.rail-collapsed') === '1';
    } catch {
      return false;
    }
  });
  const toggleRail = () =>
    setRailCollapsed((c) => {
      try {
        localStorage.setItem('primnox.rail-collapsed', c ? '0' : '1');
      } catch {
        /* the choice just won't survive a restart */
      }
      return !c;
    });
  const chat = useChat();
  const { conversations, folders, conversationsLoaded, state, openConversation, newChat } = chat;

  const width = useWindowWidth();
  const railForced = width < RAIL_INLINE_MIN;
  const panelOverlay = width < PANEL_INLINE_MIN;
  const [railOverlay, setRailOverlay] = useState(false);
  useEffect(() => {
    if (!railForced) setRailOverlay(false);
  }, [railForced]);
  /* Crossing into the narrow layout closes the panel once; it can still be
     opened, and then floats over the conversation. */
  useEffect(() => {
    if (panelOverlay) setContextOpen(false);
  }, [panelOverlay]);
  const effectiveCollapsed = railForced || railCollapsed;
  const toggleSidebar = railForced ? () => setRailOverlay((o) => !o) : toggleRail;

  /* Search gives focus back to wherever it was opened from. Closing it left
     focus on <body>, so the next keystrokes went nowhere. */
  const returnFocus = useRef<HTMLElement | null>(null);
  const openSearch = () => {
    returnFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setSearchOpen(true);
  };
  const closeSearch = () => {
    setSearchOpen(false);
    const target = returnFocus.current;
    returnFocus.current = null;
    if (target) window.setTimeout(() => target.isConnected && target.focus(), 0);
  };

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        returnFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
        setSearchOpen(true);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  // Open the most recent conversation if one exists, otherwise start a fresh
  // one — never leave the chat view pointed at nothing once the list has
  // actually loaded. "Most recent" by updated_at: the list puts pins first,
  // oldest pin on top, so row 0 was a reference chat pinned months ago rather
  // than whatever the person was doing yesterday.
  const openedInitial = useRef(false);
  useEffect(() => {
    if (!conversationsLoaded || openedInitial.current) return;
    openedInitial.current = true;
    // Never an incognito chat left over from before a reload: useChat ends
    // those as the list arrives, and opening one here would land on it just
    // as it disappears.
    const latest = byRecency(conversations.filter((c) => !c.incognito))[0];
    if (latest) openConversation(latest.id);
    else newChat();
  }, [conversationsLoaded, conversations, openConversation, newChat]);

  // Clicking Study while already in it goes back to the Study home.
  const [studyHome, setStudyHome] = useState(0);
  const navigate = (view: RailView) => {
    if (view === 'study' && activeView === 'study') setStudyHome((n) => n + 1);
    setSettingsOpen(false);
    setActiveView(view);
    setRailOverlay(false);
  };

  const goToConversation = (id: string) => {
    navigate('chats');
    openConversation(id);
  };

  /* Where a linked item lives. A task or reminder opens on the Tasks page, an
     event on its day in the calendar, a note in Notes, a chat in Chats. The
     focus carries a counter so opening the same item twice still lands. */
  const [taskFocus, setTaskFocus] = useState<{ id: string; n: number } | null>(null);
  const [calendarFocus, setCalendarFocus] = useState<{ date: string; n: number } | null>(null);
  const openItem = (t: OpenTarget) => {
    if (t.kind === 'conversation') return goToConversation(t.id);
    if (t.kind === 'note') {
      setDocumentId(t.id);
      return navigate('notes');
    }
    if (t.kind === 'event') {
      const date = t.start;
      if (date) setCalendarFocus((f) => ({ date, n: (f?.n ?? 0) + 1 }));
      return navigate('calendar');
    }
    setTaskFocus((f) => ({ id: t.id, n: (f?.n ?? 0) + 1 }));
    navigate('tasks');
  };

  // The most recent conversation that isn't the one already open — what "pick
  // up where you left off" would actually return you to. Undefined when there
  // is nothing to go back to, which hides the card rather than showing a
  // dead-end.
  //
  // Not an empty chat (it led to another blank "New Chat") and not an
  // incognito one (it offered back a chat that promised to keep nothing).
  const resumeConversation = byRecency(conversations).find(
    (c) => c.id !== state.id && !c.incognito && (c.turn_count ?? 0) > 0,
  );
  /* The title is remembered per conversation, so a list that briefly lacks
     the open chat (archived from another window, a refresh mid-flight) does
     not flip the header to "New Chat" while you are still typing in it. */
  const titles = useRef(new Map<string, string>());
  for (const c of conversations) if (c.id && c.title) titles.current.set(c.id, c.title);
  const openTitle = conversations.find((c) => c.id === state.id)?.title ?? (state.id ? titles.current.get(state.id) ?? '' : '');

  const rail = (collapsed: boolean, onToggle: () => void) => (
    <FluentRail
      activeView={activeView}
      onNavigate={navigate}
      onNewChat={() => {
        navigate('chats');
        newChat();
      }}
      onSearch={openSearch}
      collapsed={collapsed}
      onToggleCollapsed={onToggle}
      connected={state.connected}
      accountName={accountName}
      onSettings={() => {
        setSettingsTab('Account');
        setSettingsOpen(true);
        setRailOverlay(false);
      }}
    >
      <RecentsPanel
        chat={chat}
        activeConversationId={state.id ?? ''}
        onOpen={goToConversation}
        onIncognito={() => {
          navigate('chats');
          newChat(true);
        }}
      />
    </FluentRail>
  );

  return (
    <MotionRoot>
    <OpenItemContext.Provider value={openItem}>
    <div className={styles.frame}>
      <FluentTitleBar
        center={activeView === 'study' && !settingsOpen ? studyTitle : undefined}
        trailing={
          <>
            <UsageButton onOpenConversation={goToConversation} />
            <UpdateButton />
          </>
        }
      />
      <div className={styles.body}>
        {rail(effectiveCollapsed, toggleSidebar)}
        {railForced && railOverlay && (
          <>
            <div className={styles.railScrim} onClick={() => setRailOverlay(false)} aria-hidden="true" />
            <div className={styles.railOverlay}>{rail(false, () => setRailOverlay(false))}</div>
          </>
        )}

        <main className={styles.main}>
          <div key={settingsOpen ? 'settings' : activeView} className={mergeClasses(styles.view, 'pmx-view')}>
          {settingsOpen ? (
            <SettingsView initialTab={settingsTab} />
          ) : (
            <>
              {activeView === 'chats' && !state.id && (
                /* Until the last chat is open. The home screen used to flash
                   first, "New Chat" with a disabled composer, and anything
                   typed into it in that second went nowhere. */
                <div className={styles.loading} role="status">
                  <Spinner size="small" />
                  {conversationsLoaded ? 'Opening your chat…' : state.connected ? 'Loading your chats…' : 'Waiting for the Primnox service…'}
                </div>
              )}
              {activeView === 'chats' && state.id && (
                <ChatView
                  state={state}
                  conversationTitle={openTitle}
                  onSend={chat.sendMessage}
                  onContinue={chat.continueTurn}
                  onCancel={chat.cancelTurn}
                  onRetry={chat.retryTurn}
                  onRetryFocused={chat.retryFocusedTurn}
                  onOpenSearch={openSearch}
                  onOpenMemory={() => navigate('memory')}
                  contextOpen={contextOpen}
                  onToggleContext={() => setContextOpen((v) => !v)}
                  accountName={accountName}
                  resumeTitle={resumeConversation?.title}
                  onResume={() => resumeConversation && openConversation(resumeConversation.id)}
                  onEndIncognito={() => state.id && chat.deleteConversation(state.id).catch(() => undefined)}
                  onManageModels={() => {
                    setSettingsTab('Models');
                    setSettingsOpen(true);
                  }}
                  onOpenToolSettings={() => {
                    setSettingsTab('Tools');
                    setSettingsOpen(true);
                  }}
                  onRenameConversation={(title) => (state.id ? chat.renameConversation(state.id, title) : Promise.resolve())}
                  onStartIncognito={() => {
                    navigate('chats');
                    newChat(true);
                  }}
                  onDeleteConversation={() => state.id && chat.deleteConversation(state.id).catch(() => undefined)}
                  railCollapsed={effectiveCollapsed}
                  onExpandRail={toggleSidebar}
                  contextOverlay={panelOverlay}
                  onOpenDocument={(id) => {
                    setDocumentId(id);
                    navigate('notes');
                  }}
                />
              )}
              {activeView === 'projects' && <ProjectsView chat={chat} onOpenConversation={goToConversation} />}
              {activeView === 'memory' && <MemoryView />}
              {activeView === 'notes' && <NotesView selectedId={documentId} onSelect={setDocumentId} />}
              {activeView === 'tasks' && <TasksView focus={taskFocus} />}
              {activeView === 'calendar' && (
                <CalendarView
                  focus={calendarFocus}
                  onConnectGoogle={() => {
                    setSettingsTab('Integrations');
                    setSettingsOpen(true);
                  }}
                />
              )}
              {activeView === 'library' && <LibraryView />}
              {activeView === 'study' && <StudyView
                  incognito={state.incognito}
                  onTitle={setStudyTitle}
                  onSearch={openSearch}
                  homeSignal={studyHome}
                  onManageModels={() => {
                    setSettingsTab('Models');
                    setSettingsOpen(true);
                  }}
                />}
            </>
          )}
          </div>
        </main>
      </div>

      <ReminderAlerts onOpenTasks={() => navigate('tasks')} />

      <GlobalSearch
        open={searchOpen}
        onClose={closeSearch}
        conversations={conversations}
        folders={folders}
        onOpenConversation={goToConversation}
        onOpenDocument={(id) => {
          setDocumentId(id);
          navigate('notes');
        }}
        onNavigate={navigate}
      />
    </div>
    </OpenItemContext.Provider>
    </MotionRoot>
  );
}
