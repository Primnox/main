import { useEffect, useState } from 'react';
import { Tab, TabList, Text, makeStyles, tokens } from '@fluentui/react-components';
import { BrainCircuitRegular, DismissRegular, ChatRegular } from '@fluentui/react-icons';
import { Button } from '@fluentui/react-components';
import { fileIcon } from './fileIcons';
import { MOCK_LIBRARY_FILES, MOCK_MEMORIES } from './mock-data';
import type { OutlineItem } from '@primnox/ui';
import { OutlinePanel } from './OutlinePanel';

const BASE_TABS = ['Context', 'Files', 'Memory'] as const;
type PanelTab = (typeof BASE_TABS)[number] | 'Plan';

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
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalXS}`,
    borderRadius: tokens.borderRadiusMedium,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  itemIcon: { color: tokens.colorNeutralForeground3, marginTop: '2px' },
  fileIcon: { width: '18px', height: '18px', flex: 'none', marginTop: '1px' },
  itemText: { minWidth: 0 },
  sub: { color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200 },
  empty: { color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200 },
  sectionLabel: {
    display: 'block',
    fontSize: tokens.fontSizeBase100,
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorNeutralForeground3,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalXS} ${tokens.spacingVerticalXXS}`,
  },
});

/* The right-hand rail from the reference chat screen. "Context" is the only
 * tab backed by live data — it reflects the conversation actually open
 * (turn count, title). Files and Memory read the same mock sources their own
 * screens do, because neither has a backend endpoint yet (lib/crs.ts has no
 * per-conversation attachment or memory listing).
 */
export function ContextPanel({
  conversationTitle,
  turnCount,
  outline,
  onJump,
  onClose,
}: {
  conversationTitle: string;
  turnCount: number;
  outline: OutlineItem[];
  onJump: (id: string) => void;
  onClose: () => void;
}) {
  const styles = useStyles();
  const [tab, setTab] = useState<PanelTab>('Context');

  /* This is the rearranging bit. A structured answer makes Plan the most
     useful thing in the panel, so the panel switches to it rather than
     waiting to be asked — and falls back to Context when the next reply is
     ordinary prose and the tab disappears under it. */
  const hasPlan = outline.length > 0;
  useEffect(() => {
    if (hasPlan) setTab('Plan');
    else setTab((t) => (t === 'Plan' ? 'Context' : t));
  }, [hasPlan, outline]);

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
              <ChatRegular fontSize={16} className={styles.itemIcon} />
              <div className={styles.itemText}>
                <Text>{conversationTitle || 'Untitled chat'}</Text>
                <br />
                <span className={styles.sub}>
                  {turnCount} {turnCount === 1 ? 'message' : 'messages'} in context
                </span>
              </div>
            </div>
          </>
        )}

        {tab === 'Files' && (
          <>
            <Text className={styles.sectionLabel}>Recent files</Text>
            {MOCK_LIBRARY_FILES.slice(0, 5).map((f) => (
              <div key={f.id} className={styles.item}>
                <img src={fileIcon(f.kind)} alt="" aria-hidden="true" className={styles.fileIcon} />
                <div className={styles.itemText}>
                  <Text>{f.name}</Text>
                  <br />
                  <span className={styles.sub}>
                    {f.kind} · {f.size}
                  </span>
                </div>
              </div>
            ))}
          </>
        )}

        {tab === 'Memory' && (
          <>
            <Text className={styles.sectionLabel}>What Primnox remembers</Text>
            {MOCK_MEMORIES.map((m) => (
              <div key={m.id} className={styles.item}>
                <BrainCircuitRegular fontSize={16} className={styles.itemIcon} />
                <div className={styles.itemText}>
                  <Text size={200}>{m.text}</Text>
                </div>
              </div>
            ))}
          </>
        )}
      </div>
    </aside>
  );
}
