import { useMemo, useState } from 'react';
import { Dialog, DialogBody, DialogContent, DialogSurface, SearchBox, Text, makeStyles, tokens } from '@fluentui/react-components';
import { ChatRegular, DocumentRegular, FolderRegular, NoteRegular } from '@fluentui/react-icons';
import { MOCK_LIBRARY_FILES, MOCK_NOTES, MOCK_PROJECTS } from './mock-data';

interface Conversation {
  id: string;
  title: string;
}

const useStyles = makeStyles({
  surface: { maxWidth: '560px' },
  body: { padding: tokens.spacingHorizontalM },
  results: {
    marginTop: tokens.spacingVerticalM,
    maxHeight: '360px',
    overflowY: 'auto',
    display: 'flex',
    flexDirection: 'column',
    gap: '2px',
  },
  groupLabel: {
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalXS} ${tokens.spacingVerticalXXS}`,
    fontSize: tokens.fontSizeBase100,
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorNeutralForeground3,
  },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    textAlign: 'left',
    color: tokens.colorNeutralForeground1,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  empty: {
    padding: tokens.spacingHorizontalM,
    color: tokens.colorNeutralForeground3,
    textAlign: 'center',
  },
});

/* Client-side, across everything actually available: real conversation
 * titles (from App.tsx's live list) plus mock notes/library/projects — the
 * same honest split as those screens themselves (see mock-data.ts). A real
 * unified search endpoint doesn't exist in lib/crs.ts's api object, so this
 * is what "search everything" can actually mean right now.
 */
export function GlobalSearch({
  open,
  onClose,
  conversations,
  onOpenConversation,
  onNavigate,
}: {
  open: boolean;
  onClose: () => void;
  conversations: Conversation[];
  onOpenConversation: (id: string) => void;
  onNavigate: (view: 'notes' | 'library' | 'projects') => void;
}) {
  const styles = useStyles();
  const [query, setQuery] = useState('');

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return null;
    return {
      chats: conversations.filter((c) => c.title.toLowerCase().includes(q)).slice(0, 5),
      notes: MOCK_NOTES.filter((n) => n.title.toLowerCase().includes(q)).slice(0, 5),
      library: MOCK_LIBRARY_FILES.filter((f) => f.name.toLowerCase().includes(q)).slice(0, 5),
      projects: MOCK_PROJECTS.filter((p) => p.name.toLowerCase().includes(q)).slice(0, 5),
    };
  }, [query, conversations]);

  const total = results ? results.chats.length + results.notes.length + results.library.length + results.projects.length : 0;

  const close = () => {
    setQuery('');
    onClose();
  };

  return (
    <Dialog open={open} onOpenChange={(_, data) => !data.open && close()}>
      <DialogSurface className={styles.surface}>
        <DialogBody>
          <DialogContent className={styles.body}>
            <SearchBox
              autoFocus
              placeholder="Search chats, notes, files, projects…"
              value={query}
              onChange={(_, data) => setQuery(data.value)}
            />
            {results && (
              <div className={styles.results}>
                {total === 0 && <Text className={styles.empty}>No matches for "{query}"</Text>}

                {results.chats.length > 0 && (
                  <>
                    <Text className={styles.groupLabel}>Chats</Text>
                    {results.chats.map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        className={styles.row}
                        onClick={() => {
                          onOpenConversation(c.id);
                          close();
                        }}
                      >
                        <ChatRegular fontSize={16} />
                        <Text>{c.title}</Text>
                      </button>
                    ))}
                  </>
                )}

                {results.notes.length > 0 && (
                  <>
                    <Text className={styles.groupLabel}>Notes</Text>
                    {results.notes.map((n) => (
                      <button
                        key={n.id}
                        type="button"
                        className={styles.row}
                        onClick={() => {
                          onNavigate('notes');
                          close();
                        }}
                      >
                        <NoteRegular fontSize={16} />
                        <Text>{n.title}</Text>
                      </button>
                    ))}
                  </>
                )}

                {results.library.length > 0 && (
                  <>
                    <Text className={styles.groupLabel}>Library</Text>
                    {results.library.map((f) => (
                      <button
                        key={f.id}
                        type="button"
                        className={styles.row}
                        onClick={() => {
                          onNavigate('library');
                          close();
                        }}
                      >
                        <DocumentRegular fontSize={16} />
                        <Text>{f.name}</Text>
                      </button>
                    ))}
                  </>
                )}

                {results.projects.length > 0 && (
                  <>
                    <Text className={styles.groupLabel}>Projects</Text>
                    {results.projects.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        className={styles.row}
                        onClick={() => {
                          onNavigate('projects');
                          close();
                        }}
                      >
                        <FolderRegular fontSize={16} />
                        <Text>{p.name}</Text>
                      </button>
                    ))}
                  </>
                )}
              </div>
            )}
          </DialogContent>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
