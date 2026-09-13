import { useMemo, useState } from 'react';
import { Button, List, ListItem, SearchBox, Text, makeStyles, tokens } from '@fluentui/react-components';
import { EyeOffRegular, FolderAddRegular, PinFilled } from '@fluentui/react-icons';

const useStyles = makeStyles({
  root: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXS,
    padding: tokens.spacingHorizontalS,
  },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    justifyContent: 'flex-start',
  },
  groupLabel: {
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalXS} ${tokens.spacingVerticalXXS}`,
    fontSize: tokens.fontSizeBase100,
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorNeutralForeground3,
  },
  convoRow: {
    padding: `${tokens.spacingVerticalSNudge} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    fontSize: tokens.fontSizeBase200,
    color: tokens.colorNeutralForeground2,
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  convoRowActive: {
    backgroundColor: tokens.colorNeutralBackground1Selected,
    color: tokens.colorNeutralForeground1,
  },
  convoTitle: {
    display: 'block',
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
  },
  empty: {
    padding: tokens.spacingHorizontalS,
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
  },
});

function dayGroup(updatedAt: string | number): string {
  const ms = typeof updatedAt === 'number' ? updatedAt : new Date(updatedAt).getTime();
  const days = Math.floor((Date.now() - ms) / (1000 * 60 * 60 * 24));
  if (days < 1) return 'Today';
  if (days < 2) return 'Yesterday';
  if (days < 7) return 'This week';
  return 'Older';
}

/** Real backend shape (see api.listConversations in lib/crs.ts) — snake_case,
 *  matching what the Python backend actually sends over the wire. */
interface Conversation {
  id: string;
  title: string;
  updated_at: string | number;
  pinned_at?: string | number | null;
  folder_id?: string | null;
}

interface Folder {
  id: string;
  name: string;
}

export function RecentsPanel({
  conversations,
  folders,
  loaded,
  activeConversationId,
  onOpen,
  onNewFolder,
  onIncognito,
}: {
  conversations: Conversation[];
  folders: Folder[];
  loaded: boolean;
  activeConversationId: string;
  onOpen: (id: string) => void;
  onNewFolder: () => void;
  onIncognito: () => void;
}) {
  const styles = useStyles();
  const [query, setQuery] = useState('');

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter((c) => c.title.toLowerCase().includes(q));
  }, [query, conversations]);

  const pinned = filtered.filter((c) => c.pinned_at);
  const unpinned = filtered.filter((c) => !c.pinned_at && !c.folder_id);
  const groups = useMemo(() => {
    const byGroup = new Map<string, typeof unpinned>();
    for (const c of unpinned) {
      const g = dayGroup(c.updated_at);
      byGroup.set(g, [...(byGroup.get(g) ?? []), c]);
    }
    return byGroup;
  }, [unpinned]);

  return (
    <div className={styles.root}>
      <Button appearance="subtle" icon={<EyeOffRegular />} className={styles.row} onClick={onIncognito}>
        Incognito chat
      </Button>
      <SearchBox placeholder="Search chats" value={query} onChange={(_, data) => setQuery(data.value)} />
      <Button appearance="subtle" icon={<FolderAddRegular />} className={styles.row} onClick={onNewFolder}>
        New folder
      </Button>

      {folders.map((f) => (
        <Text key={f.id} className={styles.groupLabel}>
          {f.name}
        </Text>
      ))}

      {pinned.length > 0 && (
        <>
          <Text className={styles.groupLabel}>
            <PinFilled fontSize={10} /> Pinned
          </Text>
          <ConvoList rows={pinned} activeConversationId={activeConversationId} onOpen={onOpen} />
        </>
      )}

      {[...groups.entries()].map(([label, rows]) => (
        <div key={label}>
          <Text className={styles.groupLabel}>{label}</Text>
          <ConvoList rows={rows} activeConversationId={activeConversationId} onOpen={onOpen} />
        </div>
      ))}

      {loaded && conversations.length === 0 && <Text className={styles.empty}>Nothing yet</Text>}
    </div>
  );
}

/* Fluent's List/ListItem rather than bare <button>s: roving focus, the
 * listitem semantics and Enter/Space activation come from the component
 * instead of being partially reimplemented per row. */
function ConvoList({
  rows,
  activeConversationId,
  onOpen,
}: {
  rows: Conversation[];
  activeConversationId: string;
  onOpen: (id: string) => void;
}) {
  const styles = useStyles();
  return (
    <List navigationMode="items">
      {rows.map((c) => (
        <ListItem
          key={c.id}
          value={c.id}
          onAction={() => onOpen(c.id)}
          aria-current={c.id === activeConversationId ? 'page' : undefined}
          className={`${styles.convoRow} ${c.id === activeConversationId ? styles.convoRowActive : ''}`}
        >
          <span className={styles.convoTitle}>{c.title}</span>
        </ListItem>
      ))}
    </List>
  );
}
