import { useState } from 'react';
import { makeStyles, tokens } from '@fluentui/react-components';
import { FluentRail, FluentTitleBar, type RailView } from '@primnox/ui';
import { RecentsPanel } from './RecentsPanel';
import { ChatView } from './views/ChatView';
import { ProjectsView } from './views/ProjectsView';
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

/* Root of the isolated rewrite build. Mock data throughout (see
 * ./mock-data.ts) — no backend calls. Wiring this to the real CrsSocket/api
 * layer that App.tsx already has working is a deliberate later step, so this
 * file's job right now is purely "does the new UI look and feel right",
 * not "is it correct against live state".
 */
export function NewApp() {
  const styles = useStyles();
  const [activeView, setActiveView] = useState<RailView>('chats');
  const [activeConversationId, setActiveConversationId] = useState('c1');
  // Settings isn't a rail destination (matches the board: it's reached via
  // the account menu, not a nav icon) and Memory lives inside it as a tab —
  // same precedent the existing CRT app already set. Independent of
  // activeView so navigating to a destination while Settings is open closes
  // it, same as clicking anywhere else would in a real app.
  const [settingsOpen, setSettingsOpen] = useState(false);

  const navigate = (view: RailView) => {
    setSettingsOpen(false);
    setActiveView(view);
  };

  return (
    <div className={styles.frame}>
      <FluentTitleBar />
      <div className={styles.body}>
        <FluentRail
          activeView={activeView}
          onNavigate={navigate}
          onNewChat={() => {
            navigate('chats');
            setActiveConversationId('');
          }}
          connected
          accountName="Aniketh Pani"
          onSettings={() => setSettingsOpen(true)}
        >
          <RecentsPanel
            activeConversationId={activeConversationId}
            onOpen={(id) => {
              navigate('chats');
              setActiveConversationId(id);
            }}
          />
        </FluentRail>

        <main className={styles.main}>
          {settingsOpen ? (
            <SettingsView />
          ) : (
            <>
              {activeView === 'chats' && <ChatView conversationId={activeConversationId} />}
              {activeView === 'projects' && <ProjectsView />}
              {activeView === 'notes' && <NotesView />}
              {activeView === 'calendar' && <CalendarView />}
              {activeView === 'library' && <LibraryView />}
            </>
          )}
        </main>
      </div>
    </div>
  );
}
