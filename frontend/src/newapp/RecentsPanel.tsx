import { useMemo, useState } from 'react';
import { Button, SearchBox, Text, makeStyles, tokens } from '@fluentui/react-components';
import { EyeOffRegular, FolderAddRegular, PinFilled } from '@fluentui/react-icons';
import { MOCK_CONVERSATIONS, MOCK_FOLDERS } from './mock-data';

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
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXS,
    padding: `${tokens.spacingVerticalSNudge} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    fontSize: tokens.fontSizeBase200,
    color: tokens.colorNeutralForeground2,
    textAlign: 'left',
    overflow: 'hidden',
  },
  convoRowActive: {
    backgroundColor: tokens.colorNeutralBackground1,
    color: tokens.colorNeutralForeground1,
  },
  convoTitle: {
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
  },
});

function dayGroup(updatedAt: number): string {
  const days = Math.floor((Date.now() - updatedAt) / (1000 * 60 * 60 * 24));
  if (days < 1) return 'Today';
  if (days < 2) return 'Yesterday';
  if (days < 7) return 'This week';
  return 'Older';
}

export function RecentsPanel({
  activeConversationId,
  onOpen,
}: {
  activeConversationId: string;
  onOpen: (id: string) => void;
}) {
  const styles = useStyles();
  const [query, setQuery] = useState('');

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return MOCK_CONVERSATIONS;
    return MOCK_CONVERSATIONS.filter((c) => c.title.toLowerCase().includes(q));
  }, [query]);

  const pinned = filtered.filter((c) => c.pinned);
  const unpinned = filtered.filter((c) => !c.pinned && !c.folderId);
  const groups = useMemo(() => {
    const byGroup = new Map<string, typeof unpinned>();
    for (const c of unpinned) {
      const g = dayGroup(c.updatedAt);
      byGroup.set(g, [...(byGroup.get(g) ?? []), c]);
    }
    return byGroup;
  }, [unpinned]);

  return (
    <div className={styles.root}>
      <Button appearance="subtle" icon={<EyeOffRegular />} className={styles.row}>
        Incognito chat
      </Button>
      <SearchBox
        placeholder="Search chats"
        value={query}
        onChange={(_, data) => setQuery(data.value)}
      />
      <Button appearance="subtle" icon={<FolderAddRegular />} className={styles.row}>
        New folder
      </Button>

      {MOCK_FOLDERS.map((f) => (
        <Text key={f.id} className={styles.groupLabel}>
          {f.name}
        </Text>
      ))}

      {pinned.length > 0 && (
        <>
          <Text className={styles.groupLabel}>
            <PinFilled fontSize={10} /> Pinned
          </Text>
          {pinned.map((c) => (
            <ConvoRow key={c.id} title={c.title} active={c.id === activeConversationId} onClick={() => onOpen(c.id)} />
          ))}
        </>
      )}

      {[...groups.entries()].map(([label, rows]) => (
        <div key={label}>
          <Text className={styles.groupLabel}>{label}</Text>
          {rows.map((c) => (
            <ConvoRow key={c.id} title={c.title} active={c.id === activeConversationId} onClick={() => onOpen(c.id)} />
          ))}
        </div>
      ))}
    </div>
  );
}

function ConvoRow({ title, active, onClick }: { title: string; active: boolean; onClick: () => void }) {
  const styles = useStyles();
  return (
    <button
      type="button"
      onClick={onClick}
      className={`${styles.convoRow} ${active ? styles.convoRowActive : ''}`}
    >
      <span className={styles.convoTitle}>{title}</span>
    </button>
  );
}
