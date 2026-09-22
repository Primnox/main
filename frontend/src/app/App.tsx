import { useEffect, useRef, useState } from 'react';
import { makeStyles, tokens } from '@fluentui/react-components';
import { FluentRail, FluentTitleBar, type RailView } from '@primnox/ui';
import { useChat } from './data/useChat';
import { GlobalSearch } from './GlobalSearch';
import { RecentsPanel } from './RecentsPanel';
import { ChatView } from './views/ChatView';
import { ProjectsView } from './views/ProjectsView';
import { MemoryView } from './views/MemoryView';
import { NotesView } from './views/NotesView';
import { CalendarView } from './views/CalendarView';
import { LibraryView } from './views/LibraryView';
import { SettingsView, type SettingsTab } from './views/SettingsView';
import { AccountGate } from './account/AccountGate';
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
    display: 'flex',
    flex: 1,
    minHeight: 0,
  },
  main: {
    flex: 1,
    minWidth: 0,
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
 *   Calendar  — a real month grid; there is no calendar backend, and the
 *               screen says so instead of inventing events
 */
/* Nothing below mounts — no socket, no conversation load — until someone has
 * signed in once. The gate answers from a local file, so this costs a signed-in
 * user nothing, online or off. */
export function App() {
  return (
    <AccountGate>
      <Shell />
    </AccountGate>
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

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen(true);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  // Open the most recent conversation if one exists, otherwise start a fresh
  // one — never leave the chat view pointed at nothing once the list has
  // actually loaded.
  const openedInitial = useRef(false);
  useEffect(() => {
    if (!conversationsLoaded || openedInitial.current) return;
    openedInitial.current = true;
    if (conversations.length > 0) openConversation(conversations[0].id);
    else newChat();
  }, [conversationsLoaded, conversations, openConversation, newChat]);

  const navigate = (view: RailView) => {
    setSettingsOpen(false);
    setActiveView(view);
  };

  const goToConversation = (id: string) => {
    navigate('chats');
    openConversation(id);
  };

  // The most recent conversation that isn't the one already open — what "pick
  // up where you left off" would actually return you to. Undefined when there
  // is nothing to go back to, which hides the card rather than showing a
  // dead-end.
  const resumeConversation = conversations.find((c) => c.id !== state.id);
  const openTitle = conversations.find((c) => c.id === state.id)?.title ?? '';

  return (
    <div className={styles.frame}>
      <FluentTitleBar />
      <div className={styles.body}>
        <FluentRail
          activeView={activeView}
          onNavigate={navigate}
          onNewChat={() => {
            navigate('chats');
            newChat();
          }}
          onSearch={() => setSearchOpen(true)}
          collapsed={railCollapsed}
          onToggleCollapsed={toggleRail}
          connected={state.connected}
          accountName={accountName}
          onSettings={() => {
            setSettingsTab('Account');
            setSettingsOpen(true);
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

        <main className={styles.main}>
          {settingsOpen ? (
            <SettingsView initialTab={settingsTab} />
          ) : (
            <>
              {activeView === 'chats' && (
                <ChatView
                  state={state}
                  conversationTitle={openTitle}
                  onSend={chat.sendMessage}
                  onCancel={chat.cancelTurn}
                  onRetry={chat.retryTurn}
                  onOpenSearch={() => setSearchOpen(true)}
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
                  railCollapsed={railCollapsed}
                  onExpandRail={toggleRail}
                />
              )}
              {activeView === 'projects' && <ProjectsView chat={chat} onOpenConversation={goToConversation} />}
              {activeView === 'memory' && <MemoryView />}
              {activeView === 'notes' && <NotesView selectedId={documentId} onSelect={setDocumentId} />}
              {activeView === 'calendar' && <CalendarView />}
              {activeView === 'library' && <LibraryView />}
            </>
          )}
        </main>
      </div>

      <GlobalSearch
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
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
  );
}
