import { useEffect, useState } from 'react';
import {
  Button,
  Caption1,
  Dialog,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  DialogTrigger,
  Link,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  Spinner,
  Tab,
  TabList,
  Text,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import {
  BrainCircuitRegular,
  ChatRegular,
  DismissRegular,
  DocumentGlobeRegular,
  EyeOffRegular,
  GlobeSearchRegular,
  OrganizationRegular,
} from '@fluentui/react-icons';
import { fileKindLabel, type OutlineItem } from '@primnox/ui';
import { api, type Contradiction, type MemoryRow } from '../lib/crs';
import { KnowledgeGraph } from './knowledge/KnowledgeGraph';
import { motion } from 'motion/react';
import { GLIDE } from './motionKit';
import { fileIcon } from './fileIcons';
import { OutlinePanel } from './OutlinePanel';
import { LinkedItems } from './LinkedItems';

const BASE_TABS = ['Context', 'Files', 'Links', 'Memory'] as const;
type PanelTab = (typeof BASE_TABS)[number] | 'Plan';

const MEMORY_PREVIEW = 8;

const useStyles = makeStyles({
  /* The panel's width opens from nothing (the transcript eases aside rather
     than jumping), while its content keeps its own 300px and slides in. */
  root: {
    // Floated over a phone-width window it must still fit, Close included.
    maxWidth: '100%',
    flex: 'none',
    display: 'flex',
    overflow: 'hidden',
    borderLeft: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
  inner: {
    width: '300px',
    maxWidth: '100vw',
    flex: 'none',
    display: 'flex',
    flexDirection: 'column',
    minHeight: 0,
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
    textDecorationLine: 'none',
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
  contradiction: { marginTop: tokens.spacingVerticalS },
  sides: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS, marginTop: tokens.spacingVerticalXS },
  graphSurface: { width: 'min(1100px, 94vw)', maxWidth: 'none' },
  graphBody: { height: '78vh', display: 'flex', flexDirection: 'column' },
  graphButton: { marginTop: tokens.spacingVerticalS },
  made: { marginTop: tokens.spacingVerticalM },
});

function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}

/* The right-hand rail of the chat screen, all of it live.
 *
 * Context is the open conversation. Files are the ones this conversation has
 * actually touched — uploaded into it or produced by its tools — and each
 * opens in the preview. Memory is what Primnox permanently remembers, read
 * from /memories; the rail shows the most recent few and hands off to the
 * Memory screen, which is where editing and forgetting live.
 */
export function ContextPanel({
  conversationId,
  conversationTitle,
  turnCount,
  memoryVersion = 0,
  incognito,
  files,
  links,
  onOpenFile,
  onOpenMemory,
  outline,
  onJump,
  onClose,
}: {
  conversationId: string | null;
  conversationTitle: string;
  turnCount: number;
  /** Moves whenever this conversation writes memory or a turn settles. */
  memoryVersion?: number;
  incognito: boolean;
  files: { id: string; name: string; kind: string }[];
  links: { title: string; url: string; opened: boolean }[];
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
  const [contradictions, setContradictions] = useState<Contradiction[]>([]);
  const [resolving, setResolving] = useState<string | null>(null);
  const [established, setEstablished] = useState<{ id: string; text: string }[]>([]);

  /* The standing form of the context-priority check: does this conversation
     currently hold something that disagrees with a live memory. Re-read after
     every turn, since that is when a new working fact can appear. Incognito
     chats keep no session state to compare. */
  useEffect(() => {
    if (!conversationId || incognito) {
      setContradictions([]);
      return;
    }
    let live = true;
    api
      .contradictions(conversationId)
      .then((d) => live && setContradictions(d.contradictions ?? []))
      .catch(() => live && setContradictions([]));
    return () => {
      live = false;
    };
  }, [conversationId, incognito, turnCount, memoryVersion]);

  /* What this conversation has settled — dates, a budget, a diet — as the
     session holds it. The graph only draws entities, files and decisions, so
     a trip planned over six turns showed "has not established anything yet". */
  useEffect(() => {
    if (!conversationId || incognito) {
      setEstablished([]);
      return;
    }
    let live = true;
    api
      .established(conversationId)
      .then((d) => live && setEstablished(d.facts ?? []))
      .catch(() => live && setEstablished([]));
    return () => {
      live = false;
    };
  }, [conversationId, incognito, memoryVersion]);

  /* Forgetting the memory is the resolution offered, because the conversation
     is the newer statement; the other way round is simply carrying on. */
  const forgetMemory = async (c: Contradiction) => {
    setResolving(c.memory_id);
    try {
      await api.forgetMemory(c.memory_id);
      setContradictions((list) => list.filter((x) => x.memory_id !== c.memory_id));
    } finally {
      setResolving(null);
    }
  };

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
  }, [tab, turnCount, memoryVersion]);

  const tabs: PanelTab[] = hasPlan ? ['Plan', ...BASE_TABS] : [...BASE_TABS];

  return (
    <motion.aside
      className={styles.root}
      initial={{ width: 0, opacity: 0 }}
      animate={{ width: 'auto', opacity: 1 }}
      exit={{ width: 0, opacity: 0 }}
      transition={GLIDE}
    >
      <div className={styles.inner}>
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

            {contradictions.map((c) => (
              <MessageBar key={`${c.fact_id}-${c.memory_id}`} intent="warning" layout="multiline" className={styles.contradiction}>
                <MessageBarBody>
                  <MessageBarTitle>Disagrees with memory</MessageBarTitle>
                  <div className={styles.sides}>
                    <Caption1>This conversation: {c.fact_text}</Caption1>
                    <Caption1>Remembered: {c.memory_text}</Caption1>
                  </div>
                  <Link disabled={resolving === c.memory_id} onClick={() => forgetMemory(c)}>
                    Forget the old memory
                  </Link>
                </MessageBarBody>
              </MessageBar>
            ))}

            {established.length > 0 && (
              <>
                <Text className={styles.sectionLabel}>Established in this chat</Text>
                {established.slice(0, 8).map((f) => (
                  <div key={f.id} className={styles.item}>
                    <Text size={200} className={styles.itemText}>
                      {f.text}
                    </Text>
                  </div>
                ))}
              </>
            )}

            {conversationId && !incognito && (
              <div className={styles.made}>
                <LinkedItems id={conversationId} label="Made in this chat" only={['made_here', 'linked']} refresh={turnCount} />
              </div>
            )}

            {conversationId && !incognito && (
              <Dialog>
                <DialogTrigger disableButtonEnhancement>
                  <Button size="small" appearance="subtle" icon={<OrganizationRegular />} className={styles.graphButton}>
                    What this conversation established
                  </Button>
                </DialogTrigger>
                <DialogSurface className={styles.graphSurface}>
                  <DialogBody className={styles.graphBody}>
                    <DialogTitle
                      action={
                        <DialogTrigger action="close">
                          <Button appearance="subtle" aria-label="Close" icon={<DismissRegular />} />
                        </DialogTrigger>
                      }
                    >
                      {conversationTitle || 'This conversation'}
                    </DialogTitle>
                    <DialogContent>
                      <KnowledgeGraph initialScope={`conv:${conversationId}`} compact />
                    </DialogContent>
                  </DialogBody>
                </DialogSurface>
              </Dialog>
            )}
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

        {tab === 'Links' && (
          <>
            <Text className={styles.sectionLabel}>Found on the web</Text>
            {links.length === 0 && (
              <Text className={styles.empty}>No web pages yet. Ask something current and Primnox will search.</Text>
            )}
            {links.map((l) => (
              <a key={l.url} href={l.url} target="_blank" rel="noreferrer" className={styles.item} title={l.url}>
                {l.opened ? (
                  <DocumentGlobeRegular fontSize={16} className={styles.itemIcon} />
                ) : (
                  <GlobeSearchRegular fontSize={16} className={styles.itemIcon} />
                )}
                <div className={styles.itemText}>
                  <Text>{l.title || hostOf(l.url)}</Text>
                  <br />
                  <span className={styles.sub}>
                    {hostOf(l.url)}
                    {l.opened ? ' · read' : ' · search result'}
                  </span>
                </div>
              </a>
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
      </div>
    </motion.aside>
  );
}
