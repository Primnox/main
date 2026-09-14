import { useEffect, useState } from 'react';
import { Button, Link, Spinner, Tab, TabList, Text, makeStyles, tokens } from '@fluentui/react-components';
import { BrainCircuitRegular, ChatRegular, DismissRegular, EyeOffRegular } from '@fluentui/react-icons';
import { fileKindLabel, type OutlineItem } from '@primnox/ui';
import { api, type MemoryRow } from '../lib/crs';
import { fileIcon } from './fileIcons';
import { OutlinePanel } from './OutlinePanel';

const BASE_TABS = ['Context', 'Files', 'Memory'] as const;
type PanelTab = (typeof BASE_TABS)[number] | 'Plan';

const MEMORY_PREVIEW = 8;

const useStyles = makeStyles({
  root: {
    width: '300px',
    flex: 'none',
    display: 'flex',
    flexDirection: 'column',
    borderLeft: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
  header: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
  },
  tabs: { padding: `0 ${tokens.spacingHorizontalS}` },
  body: { flex: 1, minHeight: 0, overflowY: 'auto', padding: tokens.spacingHorizontalM },
  item: {
    display: 'flex',
    alignItems: 'flex-start',
    gap: tokens.spacingHorizontalS,
    width: '100%',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalXS}`,
    borderRadius: tokens.borderRadiusMedium,
    textAlign: 'left',
    color: tokens.colorNeutralForeground1,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  itemIcon: { color: tokens.colorNeutralForeground3, marginTop: '2px', flex: 'none' },
  fileIcon: { width: '18px', height: '18px', flex: 'none', marginTop: '1px' },
  itemText: { minWidth: 0, overflowWrap: 'anywhere' },
  sub: { color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200 },
  empty: { display: 'block', color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200, padding: tokens.spacingHorizontalXS },
  sectionLabel: {
    display: 'block',
    fontSize: tokens.fontSizeBase100,
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorNeutralForeground3,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalXS} ${tokens.spacingVerticalXXS}`,
  },
  footer: { padding: tokens.spacingHorizontalXS },
});

/* The right-hand rail of the chat screen, all of it live.
 *
 * Context is the open conversation. Files are the ones this conversation has
 * actually touched — uploaded into it or produced by its tools — and each
 * opens in the preview. Memory is what Primnox permanently remembers, read
 * from /memories; the rail shows the most recent few and hands off to the
 * Memory screen, which is where editing and forgetting live.
 */
export function ContextPanel({
  conversationTitle,
  turnCount,
  incognito,
  files,
  onOpenFile,
  onOpenMemory,
  outline,
  onJump,
  onClose,
}: {
  conversationTitle: string;
  turnCount: number;
  incognito: boolean;
  files: { id: string; name: string; kind: string }[];
  onOpenFile: (id: string, name: string) => void;
  onOpenMemory: () => void;
  outline: OutlineItem[];
  onJump: (id: string) => void;
  onClose: () => void;
}) {
  const styles = useStyles();
  const [tab, setTab] = useState<PanelTab>('Context');
  const [memories, setMemories] = useState<MemoryRow[] | null>(null);
  const [memoryTotal, setMemoryTotal] = useState(0);
  const [memoryError, setMemoryError] = useState(false);

  /* This is the rearranging bit. A structured answer makes Plan the most
     useful thing in the panel, so the panel switches to it rather than
     waiting to be asked — and falls back to Context when the next reply is
     ordinary prose and the tab disappears under it. */
  const hasPlan = outline.length > 0;
  useEffect(() => {
    if (hasPlan) setTab('Plan');
    else setTab((t) => (t === 'Plan' ? 'Context' : t));
  }, [hasPlan, outline]);

  /* Read when the tab is opened rather than once, so something remembered
     during this conversation shows up without reloading the app. */
  useEffect(() => {
    if (tab !== 'Memory') return;
    let live = true;
    setMemoryError(false);
    api
      .memories()
      .then((d) => {
        if (!live) return;
        setMemories(d.memories ?? []);
        setMemoryTotal(d.stats?.total ?? d.memories?.length ?? 0);
      })
      .catch(() => {
        if (!live) return;
        setMemories([]);
        setMemoryError(true);
      });
    return () => {
      live = false;
    };
  }, [tab, turnCount]);

  const tabs: PanelTab[] = hasPlan ? ['Plan', ...BASE_TABS] : [...BASE_TABS];

  return (
    <aside className={styles.root}>
      <div className={styles.header}>
        <Text weight="semibold">Context</Text>
        <Button appearance="subtle" size="small" icon={<DismissRegular />} onClick={onClose} aria-label="Close context panel" />
      </div>

      <div className={styles.tabs}>
        <TabList size="small" selectedValue={tab} onTabSelect={(_, d) => setTab(d.value as PanelTab)}>
          {tabs.map((t) => (
            <Tab key={t} value={t}>
              {t}
            </Tab>
          ))}
        </TabList>
      </div>

      <div className={styles.body}>
        {tab === 'Plan' && <OutlinePanel items={outline} onJump={onJump} />}

        {tab === 'Context' && (
          <>
            <Text className={styles.sectionLabel}>This conversation</Text>
            <div className={styles.item}>
              {incognito ? (
                <EyeOffRegular fontSize={16} className={styles.itemIcon} />
              ) : (
                <ChatRegular fontSize={16} className={styles.itemIcon} />
              )}
              <div className={styles.itemText}>
                <Text>{conversationTitle || 'Untitled chat'}</Text>
                <br />
                <span className={styles.sub}>
                  {turnCount} {turnCount === 1 ? 'message' : 'messages'}
                  {files.length > 0 && ` · ${files.length} ${files.length === 1 ? 'file' : 'files'}`}
                  {incognito && ' · incognito, nothing is saved'}
                </span>
              </div>
            </div>
          </>
        )}

        {tab === 'Files' && (
          <>
            <Text className={styles.sectionLabel}>In this conversation</Text>
            {files.length === 0 && (
              <Text className={styles.empty}>No files yet. Attach one, or ask for something to be made.</Text>
            )}
            {files.map((f) => (
              <button key={f.id} type="button" className={styles.item} onClick={() => onOpenFile(f.id, f.name)}>
                <img src={fileIcon(f.kind, f.name)} alt="" aria-hidden="true" className={styles.fileIcon} />
                <div className={styles.itemText}>
                  <Text>{f.name}</Text>
                  <br />
                  <span className={styles.sub}>{fileKindLabel(f.kind, f.name)}</span>
                </div>
              </button>
            ))}
          </>
        )}

        {tab === 'Memory' && (
          <>
            <Text className={styles.sectionLabel}>What Primnox remembers</Text>
            {memories === null && <Spinner size="tiny" />}
            {memoryError && <Text className={styles.empty}>Couldn't read memory.</Text>}
            {memories?.length === 0 && !memoryError && <Text className={styles.empty}>Nothing remembered yet.</Text>}
            {memories?.slice(0, MEMORY_PREVIEW).map((m) => (
              <div key={m.id} className={styles.item}>
                <BrainCircuitRegular fontSize={16} className={styles.itemIcon} />
                <div className={styles.itemText}>
                  <Text size={200}>{m.text}</Text>
                </div>
              </div>
            ))}
            {memories && memories.length > 0 && (
              <div className={styles.footer}>
                <Link onClick={onOpenMemory}>
                  {memoryTotal > MEMORY_PREVIEW ? `See all ${memoryTotal}` : 'Manage memory'}
                </Link>
              </div>
            )}
          </>
        )}
      </div>
    </aside>
  );
}
