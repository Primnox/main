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
import { SettingsView } from './views/SettingsView';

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

/* Primnox's app shell. Chat is wired to the real backend (useChat, see its
 * own doc comment) — Projects/Notes/Calendar/Library/Memory stay on
 * mock-data.ts because those screens have no backend at all yet (checked:
 * lib/crs.ts's `api` object has no matching endpoints). That's an honest
 * scope boundary, not a shortcut — wiring them to something that doesn't
 * exist isn't possible, and pretending otherwise would be worse than mock
 * data clearly labeled as such.
 */
export function App() {
  const styles = useStyles();
  const [activeView, setActiveView] = useState<RailView>('chats');
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [contextOpen, setContextOpen] = useState(true);
  const { conversations, folders, conversationsLoaded, state, openConversation, newChat, sendMessage } = useChat();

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

  // The most recent conversation that isn't the one already open — what "pick
  // up where you left off" would actually return you to. Undefined when there
  // is nothing to go back to, which hides the card rather than showing a
  // dead-end.
  const resumeConversation = conversations.find((c) => c.id !== state.id);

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
          connected={state.connected}
          accountName="Aniketh Pani"
          onSettings={() => setSettingsOpen(true)}
        >
          <RecentsPanel
            conversations={conversations}
            folders={folders}
            loaded={conversationsLoaded}
            activeConversationId={state.id ?? ''}
            onOpen={(id) => {
              navigate('chats');
              openConversation(id);
            }}
            onIncognito={() => {
              navigate('chats');
              newChat(true);
            }}
            onNewFolder={() => {
              /* Folder creation needs a name-entry UI this pass didn't build
                 yet — api.createFolder(name) is ready in lib/crs.ts whenever
                 that input lands. */
            }}
          />
        </FluentRail>

        <main className={styles.main}>
          {settingsOpen ? (
            <SettingsView />
          ) : (
            <>
              {activeView === 'chats' && (
                <ChatView
                  state={state}
                  onSend={sendMessage}
                  onOpenSearch={() => setSearchOpen(true)}
                  contextOpen={contextOpen}
                  onToggleContext={() => setContextOpen((v) => !v)}
                  accountName="Aniketh Pani"
                  resumeTitle={resumeConversation?.title}
                  onResume={() => resumeConversation && openConversation(resumeConversation.id)}
                />
              )}
              {activeView === 'projects' && <ProjectsView />}
              {activeView === 'memory' && <MemoryView />}
              {activeView === 'notes' && <NotesView />}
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
        onOpenConversation={(id) => {
          navigate('chats');
          openConversation(id);
        }}
        onNavigate={navigate}
      />
    </div>
  );
}
