import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  Body1,
  Body1Strong,
  Button,
  Caption1,
  Dropdown,
  Input,
  Menu,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  MessageBar,
  MessageBarBody,
  Option,
  Subtitle2,
  Textarea,
  Title3,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import {
  Add20Regular,
  Archive16Regular,
  ArrowClockwise16Regular,
  CheckmarkCircle16Filled,
  ChevronDown16Regular,
  ChevronRight16Regular,
  DismissCircle16Filled,
  Document16Regular,
  DocumentEdit16Regular,
  Folder16Regular,
  FolderOpen20Regular,
  MoreHorizontal16Regular,
  PanelLeftExpand20Regular,
  Pin12Filled,
  Pin16Regular,
  PinOff16Regular,
  Rename16Regular,
  Search16Regular,
  Send20Filled,
  ShieldKeyhole20Regular,
  Stop20Filled,
  Warning16Regular,
  WindowConsole20Regular,
} from '@fluentui/react-icons';
import { api, friendlyError, type CodeSessionRow } from '../../lib/crs';
import { isFinal, type CodeTurn, type Item, type PermissionItem, type QuestionItem, type ToolItem } from '../code/codeFold';
import { useCodeSession, useCodeSessions } from '../code/useCode';
import {
  ChangesButton,
  ChangesDrawer,
  CopyCorner,
  DiffView,
  FolderMenu,
  GitChip,
  sessionChanges,
  useGitStatus,
  type ChangesTab,
} from '../code/CodeParts';
import { NameDialog } from '../NameDialog';
import { MarkdownMessage } from '../MarkdownMessage';
import { ModelPicker } from '../ModelPicker';
import { useElementWidth } from '../useWidth';

/* The Code tab: Primnox working in a project folder, the way Claude Code
 * works inside the Claude app. A session is a conversation bound to a folder
 * (backend primnox2/coding); its turns read, search, edit and run there with
 * the code_* tools, and this screen draws each step in the order it happened.
 */

const SIDEBAR_INLINE_MIN = 760;
const APPROVALS = [
  { value: 'safe', label: 'Ask before edits', hint: 'Every change to a file is shown and approved first.' },
  { value: 'all', label: 'Edit without asking', hint: 'Edits apply straight away. Commands still ask.' },
] as const;

const useStyles = makeStyles({
  root: { flex: 1, minWidth: 0, minHeight: 0, display: 'flex', position: 'relative' },
  side: {
    width: '264px',
    flexShrink: 0,
    display: 'flex',
    flexDirection: 'column',
    borderRight: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
    minHeight: 0,
  },
  sideOverlay: { position: 'absolute', top: 0, bottom: 0, left: 0, zIndex: 20, boxShadow: tokens.shadow28 },
  sideHead: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    minHeight: '48px',
    padding: `0 ${tokens.spacingHorizontalS} 0 ${tokens.spacingHorizontalL}`,
  },
  sideList: { flex: 1, overflowY: 'auto', padding: `0 ${tokens.spacingHorizontalS} ${tokens.spacingVerticalM}` },
  sideEmpty: { padding: tokens.spacingHorizontalL, color: tokens.colorNeutralForeground3 },
  row: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'flex-start',
    gap: '2px',
    width: '100%',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    border: 'none',
    borderRadius: tokens.borderRadiusMedium,
    background: 'transparent',
    color: tokens.colorNeutralForeground1,
    textAlign: 'left',
    cursor: 'pointer',
    // Room for the row's menu button, which sits over the right edge.
    paddingRight: '36px',
    ':hover': { backgroundColor: tokens.colorSubtleBackgroundHover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '-2px' },
  },
  rowWrap: {
    position: 'relative',
    ':hover .pnx-row-more': { opacity: 1 },
    ':focus-within .pnx-row-more': { opacity: 1 },
  },
  rowMore: {
    position: 'absolute',
    top: '50%',
    right: tokens.spacingHorizontalXS,
    transform: 'translateY(-50%)',
    opacity: 0,
    transition: `opacity ${tokens.durationFaster} ${tokens.curveEasyEase}`,
    ':focus-visible': { opacity: 1 },
  },
  rowMoreOpen: { opacity: 1 },
  rowTitleLine: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS, width: '100%', minWidth: 0 },
  pin: { flexShrink: 0, color: tokens.colorNeutralForeground3 },
  rowActive: { backgroundColor: tokens.colorSubtleBackgroundSelected, ':hover': { backgroundColor: tokens.colorSubtleBackgroundSelected } },
  rowTitle: { width: '100%', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  rowMeta: { width: '100%', color: tokens.colorNeutralForeground3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },

  main: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', minHeight: 0 },
  head: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    minHeight: '48px',
    padding: `0 ${tokens.spacingHorizontalL}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    flexShrink: 0,
  },
  // The title keeps room for a few words; the folder path gives way first.
  headTitle: { minWidth: '120px', flexShrink: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  headTools: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS, marginLeft: 'auto', minWidth: 0, flexShrink: 1 },
  folderChip: {
    minWidth: '48px',
    maxWidth: '240px',
    flexShrink: 4,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    fontWeight: tokens.fontWeightRegular,
    color: tokens.colorNeutralForeground2,
    backgroundColor: tokens.colorNeutralBackground3,
  },
  chipText: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', direction: 'rtl', textAlign: 'left' },

  scroller: { flex: 1, overflowY: 'auto', minHeight: 0 },
  column: {
    boxSizing: 'border-box',
    width: '100%',
    maxWidth: '840px',
    margin: '0 auto',
    padding: `${tokens.spacingVerticalXL} ${tokens.spacingHorizontalXL} ${tokens.spacingVerticalXXL}`,
    display: 'flex',
    flexDirection: 'column',
    gap: '28px',
  },
  columnNarrow: { padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalM}` },
  turn: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  you: {
    alignSelf: 'flex-end',
    maxWidth: '85%',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderRadius: '16px',
    backgroundColor: tokens.colorNeutralBackground1,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    whiteSpace: 'pre-wrap',
    overflowWrap: 'anywhere',
  },
  steps: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },

  step: { display: 'flex', flexDirection: 'column', minWidth: 0 },
  stepRow: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    minWidth: 0,
    padding: `${tokens.spacingVerticalXXS} ${tokens.spacingHorizontalXS}`,
    marginLeft: `-${tokens.spacingHorizontalXS}`,
    border: 'none',
    borderRadius: tokens.borderRadiusMedium,
    background: 'transparent',
    color: tokens.colorNeutralForeground1,
    textAlign: 'left',
    fontSize: tokens.fontSizeBase300,
  },
  stepButton: { cursor: 'pointer', ':hover': { backgroundColor: tokens.colorSubtleBackgroundHover } },
  stepIcon: { display: 'inline-flex', flexShrink: 0, color: tokens.colorNeutralForeground3 },
  ok: { color: tokens.colorPaletteGreenForeground1 },
  bad: { color: tokens.colorPaletteRedForeground1 },
  verb: { fontWeight: tokens.fontWeightSemibold, flexShrink: 0 },
  target: {
    minWidth: 0,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    color: tokens.colorNeutralForeground2,
  },
  summary: {
    marginLeft: 'auto',
    flexShrink: 0,
    paddingLeft: tokens.spacingHorizontalM,
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
    whiteSpace: 'nowrap',
  },
  added: { color: tokens.colorPaletteGreenForeground1 },
  removed: { color: tokens.colorPaletteRedForeground1 },
  chevron: { display: 'inline-flex', flexShrink: 0, color: tokens.colorNeutralForeground3 },
  stepBody: { marginTop: tokens.spacingVerticalXS, marginLeft: '24px' },

  pre: {
    margin: 0,
    maxHeight: '320px',
    overflow: 'auto',
    padding: `${tokens.spacingVerticalS} 0`,
    borderRadius: tokens.borderRadiusMedium,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground1,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
  },
  outputLine: { whiteSpace: 'pre', padding: `0 ${tokens.spacingHorizontalM}`, color: tokens.colorNeutralForeground2 },

  card: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorBrandStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow4,
    overflowWrap: 'anywhere',
  },
  cardHead: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground1 },
  cardActions: { display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  resolved: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS, color: tokens.colorNeutralForeground3 },
  notice: { display: 'flex', alignItems: 'flex-start', gap: tokens.spacingHorizontalXS, color: tokens.colorPaletteDarkOrangeForeground1 },
  files: { display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  working: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3 },
  thinking: { color: tokens.colorNeutralForeground3, fontStyle: 'italic', whiteSpace: 'pre-wrap' },

  composerWrap: { flexShrink: 0, padding: `0 ${tokens.spacingHorizontalXL} ${tokens.spacingVerticalL}` },
  composer: {
    boxSizing: 'border-box',
    width: '100%',
    maxWidth: '840px',
    margin: '0 auto',
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXS,
    padding: tokens.spacingHorizontalS,
    borderRadius: tokens.borderRadiusXLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow8,
    ':focus-within': { border: `${tokens.strokeWidthThin} solid ${tokens.colorBrandStroke1}` },
  },
  textarea: {
    border: 'none',
    '::after': { display: 'none' },
    '& textarea': { maxHeight: '240px', fontSize: tokens.fontSizeBase300, lineHeight: tokens.lineHeightBase300 },
  },
  composerRow: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS, minWidth: 0, flexWrap: 'wrap' },
  spacer: { flex: 1 },
  approvals: { minWidth: '168px' },
  hint: { display: 'block', textAlign: 'center', marginTop: tokens.spacingVerticalXS, color: tokens.colorNeutralForeground3 },

  center: {
    flex: 1,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: tokens.spacingHorizontalXL,
    overflowY: 'auto',
  },
  start: { width: '100%', maxWidth: '520px', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  startLead: { color: tokens.colorNeutralForeground2 },
  pathRow: { display: 'flex', gap: tokens.spacingHorizontalS },
  pathInput: { flex: 1, minWidth: 0 },
  recent: { display: 'flex', flexDirection: 'column', gap: '2px' },
  recentLabel: { color: tokens.colorNeutralForeground3, marginTop: tokens.spacingVerticalS },
  recentItem: { justifyContent: 'flex-start', fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200, minWidth: 0 },
  empty: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, paddingTop: '12vh' },
  emptyLead: { color: tokens.colorNeutralForeground2 },
  ideas: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalS },
});

const baseName = (folder: string) => folder.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || folder;

function ago(ms: number | null | undefined): string {
  if (!ms) return '';
  const s = Math.max(0, (Date.now() - ms) / 1000);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

function useTick(active: boolean) {
  const [, setN] = useState(0);
  useEffect(() => {
    if (!active) return undefined;
    const t = window.setInterval(() => setN((n) => n + 1), 1000);
    return () => window.clearInterval(t);
  }, [active]);
}

export function CodeView({ onManageModels }: { onManageModels?: () => void }) {
  const styles = useStyles();
  const list = useCodeSessions();
  const [activeId, setActiveId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [sideOpen, setSideOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const width = useElementWidth(rootRef);
  const narrow = width > 0 && width < SIDEBAR_INLINE_MIN;

  /* Open the most recent session once the list arrives; with none, the start
     panel is the screen. */
  const opened = useRef(false);
  useEffect(() => {
    if (!list.loaded || opened.current) return;
    opened.current = true;
    if (list.sessions[0]) setActiveId(list.sessions[0].id);
    else setStarting(true);
  }, [list.loaded, list.sessions]);

  const active = list.sessions.find((s) => s.id === activeId) ?? null;
  const showStart = starting || (!active && list.loaded);
  const [renaming, setRenaming] = useState<CodeSessionRow | null>(null);
  const [menuFor, setMenuFor] = useState<string | null>(null);
  /* Pinned sessions first, newest pin on top; the rest as the backend sends
     them, most recently worked on first. */
  const shown = useMemo(
    () => [...list.sessions].sort((a, b) => (b.pinned_at ?? 0) - (a.pinned_at ?? 0)),
    [list.sessions],
  );
  const titleOf = (s: CodeSessionRow) => (s.turn_count ? s.title : 'New session');

  const open = (id: string) => {
    setActiveId(id);
    setStarting(false);
    setSideOpen(false);
  };

  const sidebar = (
    <aside className={mergeClasses(styles.side, narrow && styles.sideOverlay)} aria-label="Code sessions">
      <div className={styles.sideHead}>
        <Subtitle2>Code</Subtitle2>
        <Tooltip content="New session" relationship="label">
          <Button
            appearance="subtle"
            icon={<Add20Regular />}
            onClick={() => {
              setStarting(true);
              setSideOpen(false);
            }}
          />
        </Tooltip>
      </div>
      <div className={`pnx-stagger ${styles.sideList}`}>
        {list.error && <Caption1 className={styles.sideEmpty}>{list.error}</Caption1>}
        {list.loaded && !list.sessions.length && !list.error && (
          <Caption1 className={styles.sideEmpty}>Sessions you start appear here.</Caption1>
        )}
        {shown.map((s) => (
          <div key={s.id} className={styles.rowWrap}>
            <button
              type="button"
              className={mergeClasses(styles.row, s.id === activeId && !showStart && styles.rowActive)}
              aria-current={s.id === activeId && !showStart ? 'true' : undefined}
              onClick={() => open(s.id)}
            >
              <span className={styles.rowTitleLine}>
                {s.pinned_at ? <Pin12Filled className={styles.pin} aria-label="Pinned" /> : null}
                <Body1 className={styles.rowTitle}>{titleOf(s)}</Body1>
              </span>
              <Caption1 className={styles.rowMeta}>
                {baseName(s.folder)} · {ago(s.updated_at)}
              </Caption1>
            </button>
            <Menu open={menuFor === s.id} onOpenChange={(_, d) => setMenuFor(d.open ? s.id : null)}>
              <MenuTrigger disableButtonEnhancement>
                <Button
                  className={mergeClasses('pnx-row-more', styles.rowMore, menuFor === s.id && styles.rowMoreOpen)}
                  appearance="subtle"
                  size="small"
                  icon={<MoreHorizontal16Regular />}
                  aria-label={`More for ${titleOf(s)}`}
                />
              </MenuTrigger>
              <MenuPopover>
                <MenuList>
                  <MenuItem icon={<Rename16Regular />} onClick={() => setRenaming(s)}>
                    Rename
                  </MenuItem>
                  <MenuItem
                    icon={s.pinned_at ? <PinOff16Regular /> : <Pin16Regular />}
                    onClick={() => void list.update(s.id, { pinned: !s.pinned_at }).catch(() => undefined)}
                  >
                    {s.pinned_at ? 'Unpin' : 'Pin'}
                  </MenuItem>
                  {/* An archived session comes back from Settings, with the archived chats. */}
                  <MenuItem
                    icon={<Archive16Regular />}
                    onClick={() => {
                      /* Archiving the open session moves to the next one
                         rather than leaving an empty screen. */
                      if (s.id === activeId) {
                        const next = shown.find((o) => o.id !== s.id);
                        setActiveId(next?.id ?? null);
                        setStarting(!next);
                      }
                      list.update(s.id, { archived: true }).catch(() => undefined);
                    }}
                  >
                    Archive
                  </MenuItem>
                </MenuList>
              </MenuPopover>
            </Menu>
          </div>
        ))}
      </div>
      <NameDialog
        open={!!renaming}
        title="Rename session"
        label="Name"
        initial={renaming ? titleOf(renaming) : ''}
        onSubmit={(title) => (renaming ? list.update(renaming.id, { title }) : Promise.resolve())}
        onClose={() => setRenaming(null)}
      />
    </aside>
  );

  return (
    <div className={styles.root} ref={rootRef}>
      {(!narrow || sideOpen) && sidebar}
      <section className={styles.main}>
        {showStart ? (
          <StartPanel
            recent={list.recentFolders}
            narrow={narrow}
            onShowSessions={() => setSideOpen((v) => !v)}
            onCreate={async (folder) => {
              const row = await list.create(folder);
              open(row.id);
            }}
          />
        ) : active ? (
          <Session
            key={active.id}
            session={active}
            narrow={narrow}
            onShowSessions={() => setSideOpen((v) => !v)}
            onSettled={list.refresh}
            onManageModels={onManageModels}
            vscode={list.editors.vscode}
          />
        ) : (
          <div className={styles.center}>
            <GooSpinner size="small" label="Loading sessions…" />
          </div>
        )}
      </section>
    </div>
  );
}

function StartPanel({
  recent,
  narrow,
  onShowSessions,
  onCreate,
}: {
  recent: string[];
  narrow: boolean;
  onShowSessions: () => void;
  onCreate: (folder: string) => Promise<void>;
}) {
  const styles = useStyles();
  const [path, setPath] = useState('');
  const [busy, setBusy] = useState<'pick' | 'create' | null>(null);
  const [error, setError] = useState<string | null>(null);

  const create = async (folder: string) => {
    setBusy('create');
    setError(null);
    try {
      await onCreate(folder);
    } catch (e) {
      setError(friendlyError(e));
    } finally {
      setBusy(null);
    }
  };
  const pick = async () => {
    setBusy('pick');
    setError(null);
    try {
      const { folder } = await api.pickCodeFolder();
      setBusy(null);
      if (folder) await create(folder);
    } catch (e) {
      setError(friendlyError(e));
      setBusy(null);
    }
  };

  return (
    <>
      {narrow && (
        <div className={styles.head}>
          <Tooltip content="Sessions" relationship="label">
            <Button appearance="subtle" icon={<PanelLeftExpand20Regular />} onClick={onShowSessions} />
          </Tooltip>
          <Subtitle2>Code</Subtitle2>
        </div>
      )}
      <div className={styles.center}>
        <div className={styles.start}>
          <Title3 as="h1">Start a Code session</Title3>
          <Body1 className={styles.startLead}>
            Pick a project folder. Primnox reads and edits the files in it and runs the commands you approve, with the
            same memory and models as your chats.
          </Body1>
          {error && (
            <MessageBar intent="error" layout="multiline">
              <MessageBarBody>{error}</MessageBarBody>
            </MessageBar>
          )}
          <Button
            appearance="primary"
            size="large"
            icon={busy === 'pick' ? <GooSpinner size="tiny" /> : <FolderOpen20Regular />}
            disabled={busy !== null}
            onClick={pick}
          >
            {busy === 'pick' ? 'Waiting for the folder dialog…' : 'Choose a folder…'}
          </Button>
          <form
            className={styles.pathRow}
            onSubmit={(e) => {
              e.preventDefault();
              if (path.trim()) create(path.trim());
            }}
          >
            <Input
              className={styles.pathInput}
              value={path}
              onChange={(_, d) => setPath(d.value)}
              placeholder="or paste a path, e.g. C:\Users\you\my-app"
              aria-label="Project folder path"
              disabled={busy !== null}
            />
            <Button type="submit" disabled={!path.trim() || busy !== null}>
              Open
            </Button>
          </form>
          {recent.length > 0 && (
            <div className={styles.recent}>
              <Caption1 className={styles.recentLabel}>Recent folders</Caption1>
              {recent.map((f) => (
                <Button
                  key={f}
                  appearance="subtle"
                  icon={<Folder16Regular />}
                  className={styles.recentItem}
                  disabled={busy !== null}
                  onClick={() => create(f)}
                  title={f}
                >
                  {f}
                </Button>
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}

function Session({
  session,
  narrow,
  onShowSessions,
  onSettled,
  onManageModels,
  vscode,
}: {
  session: CodeSessionRow;
  narrow: boolean;
  onShowSessions: () => void;
  onSettled: () => void;
  onManageModels?: () => void;
  vscode: boolean;
}) {
  const styles = useStyles();
  const code = useCodeSession(session.id, onSettled);
  const { turns } = code.state;
  const running = turns.find((t) => !isFinal(t.status));
  const [draft, setDraft] = useState('');
  const [sendError, setSendError] = useState<string | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  /* Git is read again whenever a request finishes: that is when files change. */
  const settled = turns.filter((t) => isFinal(t.status)).length;
  const git = useGitStatus(session.id, settled);
  const changes = useMemo(() => sessionChanges(turns), [turns]);
  const [changesOpen, setChangesOpen] = useState(false);
  const [changesTab, setChangesTab] = useState<ChangesTab>('session');
  const openChanges = (tab: ChangesTab) => {
    setChangesTab(tab);
    setChangesOpen(true);
    if (tab === 'git') git.refresh();
  };

  /* Follow the newest step while the reader is at the bottom; stop following
     as soon as they scroll up to read something. */
  const onScroll = () => {
    const el = scroller.current;
    if (el) stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  };
  const steps = turns.reduce((n, t) => n + t.items.length, 0);
  const lastItems = turns.length ? turns[turns.length - 1].items : [];
  const tail = lastItems.length ? JSON.stringify(lastItems[lastItems.length - 1]).length : 0;
  useLayoutEffect(() => {
    const el = scroller.current;
    if (el && stick.current) el.scrollTop = el.scrollHeight;
  }, [turns.length, steps, tail, code.loading]);

  useEffect(() => {
    textarea.current?.focus();
  }, [session.id]);

  const send = async (text = draft) => {
    if (!text.trim()) return;
    setSendError(null);
    stick.current = true;
    try {
      await code.send(text);
      setDraft('');
    } catch (e) {
      setSendError(friendlyError(e));
    }
  };

  return (
    <>
      <div className={styles.head}>
        {narrow && (
          <Tooltip content="Sessions" relationship="label">
            <Button appearance="subtle" icon={<PanelLeftExpand20Regular />} onClick={onShowSessions} />
          </Tooltip>
        )}
        <Subtitle2 className={styles.headTitle}>{session.turn_count ? session.title : 'New session'}</Subtitle2>
        <div className={styles.headTools}>
          <GitChip status={git.status} onOpen={() => openChanges('git')} />
          <ChangesButton count={changes.length} onOpen={() => openChanges('session')} />
          {!narrow && (
            <FolderMenu sessionId={session.id} folder={session.folder} vscode={vscode} onError={setActionError}>
              <Button appearance="subtle" size="small" icon={<Folder16Regular />} className={styles.folderChip} title={session.folder}>
                <span className={styles.chipText}>{session.folder}</span>
              </Button>
            </FolderMenu>
          )}
        </div>
      </div>
      <ChangesDrawer
        open={changesOpen}
        onClose={() => setChangesOpen(false)}
        tab={changesTab}
        onTab={(t) => {
          setChangesTab(t);
          if (t === 'git') git.refresh();
        }}
        sessionId={session.id}
        turns={turns}
        git={git.status}
        onRefreshGit={git.refresh}
      />

      <div className={styles.scroller} ref={scroller} onScroll={onScroll}>
        <div className={mergeClasses(styles.column, narrow && styles.columnNarrow)}>
          {code.error && (
            <MessageBar intent="error" layout="multiline">
              <MessageBarBody>{code.error}</MessageBarBody>
            </MessageBar>
          )}
          {code.loading && !turns.length && <GooSpinner size="small" label="Opening the session…" />}
          {!code.loading && !turns.length && (
            <div className={styles.empty}>
              <Title3 as="h1">{baseName(session.folder)}</Title3>
              <Body1 className={styles.emptyLead}>
                What should Primnox do in this folder? It can read the code, change files and run commands. You
                approve each command before it runs.
              </Body1>
              <div className={styles.ideas}>
                {['Explain how this project is laid out', 'Find and fix the failing tests', 'Add a README for this project'].map(
                  (idea) => (
                    <Button key={idea} appearance="outline" shape="circular" onClick={() => send(idea)}>
                      {idea}
                    </Button>
                  ),
                )}
              </div>
            </div>
          )}
          {turns.map((t) => (
            <TurnBlock
              key={t.id}
              turn={t}
              onAnswer={code.answer}
              onRetry={() => code.retry(t.id).catch(() => undefined)}
            />
          ))}
        </div>
      </div>

      <div className={styles.composerWrap}>
        {(sendError || actionError) && (
          <MessageBar intent="error" layout="multiline" className={styles.composer}>
            <MessageBarBody>{sendError || actionError}</MessageBarBody>
          </MessageBar>
        )}
        <div className={styles.composer}>
          <Textarea
            ref={textarea}
            className={styles.textarea}
            appearance="outline"
            resize="none"
            rows={Math.min(8, Math.max(2, draft.split('\n').length))}
            value={draft}
            placeholder={running ? 'Primnox is working. Type the next instruction…' : `Ask Primnox to work in ${baseName(session.folder)}…`}
            aria-label="Message"
            onChange={(_, d) => setDraft(d.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                send();
              } else if (e.key === 'Escape' && running) {
                e.preventDefault();
                code.cancel(running.id).catch(() => undefined);
              }
            }}
          />
          <div className={styles.composerRow}>
            <FolderMenu sessionId={session.id} folder={session.folder} vscode={vscode} onError={setActionError}>
              <Button appearance="subtle" size="small" icon={<Folder16Regular />} title={session.folder}>
                {baseName(session.folder)}
              </Button>
            </FolderMenu>
            <ApprovalsPicker />
            <ModelPicker onManage={onManageModels} />
            <span className={styles.spacer} />
            {running ? (
              <Tooltip content="Stop (Esc)" relationship="label">
                <Button
                  appearance="secondary"
                  icon={<Stop20Filled />}
                  onClick={() => code.cancel(running.id).catch(() => undefined)}
                />
              </Tooltip>
            ) : null}
            <Tooltip content="Send (Enter)" relationship="label">
              <Button appearance="primary" icon={<Send20Filled />} disabled={!draft.trim()} onClick={() => send()} />
            </Tooltip>
          </div>
        </div>
        {!narrow && (
          <Caption1 className={styles.hint}>
            Enter to send · Shift+Enter for a new line · Esc stops the current step
          </Caption1>
        )}
      </div>
    </>
  );
}

/* The approval preset is Primnox-wide (settings sandbox.auto_approve), shown
   here because it is what decides whether an edit asks first. Commands on
   this machine ask every time whatever it says. */
function ApprovalsPicker() {
  const styles = useStyles();
  const [value, setValue] = useState<string | null>(null);
  useEffect(() => {
    fetchApprovals().then(setValue).catch(() => setValue(null));
  }, []);
  const shown = value === 'all' ? 'all' : 'safe';
  const current = APPROVALS.find((a) => a.value === shown)!;
  return (
    <Tooltip content={`${current.hint} Applies to all of Primnox.`} relationship="description">
      <Dropdown
        className={styles.approvals}
        size="small"
        appearance="filled-lighter"
        aria-label="Approvals"
        value={value == null ? '' : current.label}
        selectedOptions={[shown]}
        disabled={value == null}
        onOptionSelect={async (_, d) => {
          const next = d.optionValue as string;
          setValue(next);
          try {
            await api.writeSettings({ 'sandbox.auto_approve': next });
          } catch {
            fetchApprovals().then(setValue).catch(() => undefined);
          }
        }}
      >
        {APPROVALS.map((a) => (
          <Option key={a.value} value={a.value} text={a.label}>
            <ShieldKeyhole20Regular /> {a.label}
          </Option>
        ))}
      </Dropdown>
    </Tooltip>
  );
}

async function fetchApprovals(): Promise<string> {
  const s = (await api.settings()) as { effective?: Record<string, string>; stored?: Record<string, string> };
  return s.effective?.['sandbox.auto_approve'] ?? s.stored?.['sandbox.auto_approve'] ?? 'all';
}

const FRESH_MS = 8000;

function TurnBlock({
  turn,
  onAnswer,
  onRetry,
}: {
  turn: CodeTurn;
  onAnswer: (jobId: string, choice: string) => Promise<unknown>;
  onRetry: () => void;
}) {
  const styles = useStyles();
  const live = !isFinal(turn.status);
  useTick(live);
  const waiting = turn.items.some(
    (it) => (it.k === 'permission' && !it.resolved) || (it.k === 'question' && !it.answered),
  );
  const secs = Math.max(0, Math.round((Date.now() - (turn.startedAt || Date.now())) / 1000));
  /* A turn you just sent, or one still running, has its steps rise in as
     they arrive (styles/motion.css); an opened session's history is still. */
  const fresh = live || (turn.startedAt > 0 && Date.now() - turn.startedAt < FRESH_MS);
  return (
    <article className={mergeClasses(styles.turn, fresh && 'pnx-reply-in')}>
      {turn.userText && <Body1 className={styles.you}>{turn.userText}</Body1>}
      <div className={mergeClasses(styles.steps, fresh && 'pnx-flow')}>
        {turn.items.map((it, i) => (
          <ItemView key={i} item={it} last={i === turn.items.length - 1} live={live} onAnswer={onAnswer} />
        ))}
        {live && !waiting && (
          <div className={styles.working} role="status">
            <GooSpinner size="extra-tiny" />
            <Caption1>
              {turn.status === 'queued' ? 'Waiting to start' : 'Working'}… {secs}s · Esc to stop
            </Caption1>
          </div>
        )}
        {turn.status === 'cancelled' && <Caption1 className={styles.resolved}>Stopped.</Caption1>}
        {turn.status === 'failed' && turn.error && (
          <MessageBar intent="error" layout="multiline">
            <MessageBarBody>{turn.error.message}</MessageBarBody>
            {turn.error.retryable && (
              <Button size="small" icon={<ArrowClockwise16Regular />} onClick={onRetry}>
                Retry
              </Button>
            )}
          </MessageBar>
        )}
      </div>
    </article>
  );
}

function ItemView({
  item,
  last,
  live,
  onAnswer,
}: {
  item: Item;
  last: boolean;
  live: boolean;
  onAnswer: (jobId: string, choice: string) => Promise<unknown>;
}) {
  const styles = useStyles();
  switch (item.k) {
    case 'text':
      /* Text around a tool block can be the block's own leftovers: a bare
         ``` the runtime did not strip drew as an empty code box. */
      return item.text.replace(/`/g, '').trim() ? (
        <MarkdownMessage text={item.text.trim()} streaming={live && last} />
      ) : null;
    case 'thinking':
      return <Thinking text={item.text} />;
    case 'tool':
      return <ToolStep item={item} />;
    case 'permission':
      return <PermissionCard item={item} onAnswer={onAnswer} />;
    case 'question':
      return <QuestionCard item={item} onAnswer={onAnswer} />;
    case 'notice':
      return (
        <Caption1 className={styles.notice}>
          <Warning16Regular /> {item.text}
        </Caption1>
      );
    case 'files':
      return (
        <div className={styles.files}>
          {item.files.map((f) => (
            <Button
              key={f.id}
              as="a"
              href={api.assetUrl(f.id)}
              size="small"
              appearance="outline"
              icon={<Document16Regular />}
            >
              {f.name}
            </Button>
          ))}
        </div>
      );
    default:
      return null;
  }
}

function Thinking({ text }: { text: string }) {
  const styles = useStyles();
  const [open, setOpen] = useState(false);
  return (
    <div className={styles.step}>
      <button type="button" className={mergeClasses(styles.stepRow, styles.stepButton)} onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <span className={styles.chevron}>{open ? <ChevronDown16Regular /> : <ChevronRight16Regular />}</span>
        <Caption1 className={styles.thinking}>Thinking</Caption1>
      </button>
      {open && <Caption1 className={mergeClasses(styles.stepBody, styles.thinking)}>{text.trim()}</Caption1>}
    </div>
  );
}

/* How a step reads in the transcript: a verb, what it acted on, and how it
   went. Tools outside the code_* set read as their own names. */
function describe(item: ToolItem): { verb: string; target: string; icon: JSX.Element } {
  const a = item.args ?? {};
  switch (item.name) {
    case 'code_read':
      return { verb: 'Read', target: a.path ?? '', icon: <Document16Regular /> };
    case 'code_list':
      return { verb: a.pattern ? 'Find' : 'List', target: a.pattern || a.path || '.', icon: <Folder16Regular /> };
    case 'code_search':
      return { verb: 'Search', target: `${a.pattern ?? ''}${a.path && a.path !== '.' ? `  in ${a.path}` : ''}`, icon: <Search16Regular /> };
    case 'code_edit':
      return { verb: 'Edit', target: a.path ?? '', icon: <DocumentEdit16Regular /> };
    case 'code_write':
      return { verb: 'Write', target: a.path ?? '', icon: <DocumentEdit16Regular /> };
    case 'code_run':
      return { verb: 'Run', target: a.command ?? '', icon: <WindowConsole20Regular style={{ width: 16, height: 16 }} /> };
    default: {
      const first = Object.values(a).find((v) => typeof v === 'string') as string | undefined;
      return { verb: item.name.replace(/_/g, ' '), target: first ? first.split('\n')[0] : '', icon: <Search16Regular /> };
    }
  }
}

function ToolStep({ item }: { item: ToolItem }) {
  const styles = useStyles();
  const { verb, target, icon } = describe(item);
  const isChange = item.name === 'code_edit' || item.name === 'code_write';
  const isRun = item.name === 'code_run';
  const hasBody = (isChange && !!item.diff) || (item.output.length > 0) || (isRun && item.status !== 'running');
  /* Diffs open: they are what the reader wants to check. Command output opens
     while it runs and when the command failed. */
  const [open, setOpen] = useState<boolean | null>(null);
  const shownOpen = open ?? (isChange || (isRun && (item.status === 'running' || item.status === 'error')));
  const counts = item.summary?.match(/\+(\d+)\s*[−-](\d+)/);

  const status =
    item.status === 'running' ? (
      <GooSpinner size="extra-tiny" />
    ) : item.status === 'success' ? (
      <CheckmarkCircle16Filled className={styles.ok} />
    ) : (
      <DismissCircle16Filled className={styles.bad} />
    );

  const row = (
    <>
      <span className={styles.stepIcon}>{status}</span>
      <span className={styles.stepIcon}>{icon}</span>
      <span className={styles.verb}>{verb}</span>
      <span className={styles.target} title={target}>
        {target}
      </span>
      <span className={styles.summary}>
        {counts ? (
          <>
            <span className={styles.added}>+{counts[1]}</span> <span className={styles.removed}>−{counts[2]}</span>
          </>
        ) : isRun || !isChange ? (
          item.status === 'running' ? '' : shortSummary(item)
        ) : null}
      </span>
      {hasBody && <span className={styles.chevron}>{shownOpen ? <ChevronDown16Regular /> : <ChevronRight16Regular />}</span>}
    </>
  );

  return (
    <div className={styles.step}>
      {hasBody ? (
        <button
          type="button"
          className={mergeClasses(styles.stepRow, styles.stepButton)}
          aria-expanded={shownOpen}
          onClick={() => setOpen(!shownOpen)}
        >
          {row}
        </button>
      ) : (
        <div className={styles.stepRow}>{row}</div>
      )}
      {hasBody && shownOpen && (
        <div className={styles.stepBody}>
          {isChange && item.diff ? (
            <DiffView text={item.diff} />
          ) : (
            <Output lines={item.output.length ? item.output : [item.status === 'running' ? '' : '(no output)']} />
          )}
        </div>
      )}
    </div>
  );
}

function shortSummary(item: ToolItem): string {
  const s = item.summary ?? '';
  if (item.name === 'code_read') return s.replace(/^Read .*?\(/, '(').replace(/^\(|\)$/g, '');
  return s.length > 64 ? `${s.slice(0, 63)}…` : s;
}

function Output({ lines }: { lines: string[] }) {
  const styles = useStyles();
  const ref = useRef<HTMLPreElement>(null);
  useLayoutEffect(() => {
    if (ref.current) ref.current.scrollTop = ref.current.scrollHeight;
  }, [lines.length]);
  return (
    <CopyCorner text={lines.join('\n')} label="Copy output">
      <pre className={styles.pre} ref={ref} aria-label="Output">
        {lines.map((l, i) => (
          <div key={i} className={styles.outputLine}>
            {l || ' '}
          </div>
        ))}
      </pre>
    </CopyCorner>
  );
}

const RESOLVED: Record<string, string> = {
  allow_once: 'Allowed once',
  allow_turn: 'Allowed for this turn',
  allow_auto: 'Allowed',
  deny: 'Denied',
};

function PermissionCard({ item, onAnswer }: { item: PermissionItem; onAnswer: (id: string, choice: string) => Promise<unknown> }) {
  const styles = useStyles();
  const [busy, setBusy] = useState(false);
  const title =
    item.action === 'code_run'
      ? 'Run this command?'
      : item.action === 'code_edit' || item.action === 'code_write'
        ? `${item.detail || 'Change a file'}?`
        : `Allow ${item.action.replace(/_/g, ' ')}?`;
  const isDiff = !!item.code && /^(---|\+\+\+|@@)/m.test(item.code);

  if (item.resolved) {
    const ok = item.resolved !== 'deny' && !item.resolved.startsWith('__');
    return (
      <Caption1 className={styles.resolved}>
        {ok ? <CheckmarkCircle16Filled className={styles.ok} /> : <DismissCircle16Filled className={styles.bad} />}
        {RESOLVED[item.resolved] ?? item.resolved} · {title.replace(/\?$/, '')}
      </Caption1>
    );
  }
  const answer = async (choice: string) => {
    setBusy(true);
    try {
      await onAnswer(item.id, choice);
    } finally {
      setBusy(false);
    }
  };
  const turnOption = item.options.find((o) => o.id === 'allow_turn');
  return (
    <div className={styles.card} role="group" aria-label="Approval needed">
      <div className={styles.cardHead}>
        <ShieldKeyhole20Regular />
        <Body1Strong>{title}</Body1Strong>
      </div>
      {item.action !== 'code_edit' && item.action !== 'code_write' && item.action !== 'code_run' && item.detail && (
        <Caption1>{item.detail}</Caption1>
      )}
      {item.code && (isDiff ? <DiffView text={item.code} /> : <Output lines={item.code.split('\n')} />)}
      <div className={styles.cardActions}>
        <Button appearance="primary" disabled={busy} onClick={() => answer('allow_once')}>
          {item.action === 'code_run' ? 'Run' : 'Allow'}
        </Button>
        {turnOption && (
          <Button disabled={busy} onClick={() => answer('allow_turn')}>
            Allow for this turn
          </Button>
        )}
        <Button appearance="subtle" disabled={busy} onClick={() => answer('deny')}>
          Deny
        </Button>
      </div>
    </div>
  );
}

function QuestionCard({ item, onAnswer }: { item: QuestionItem; onAnswer: (id: string, choice: string) => Promise<unknown> }) {
  const styles = useStyles();
  const [busy, setBusy] = useState(false);
  if (item.answered) {
    const label = item.options.find((o) => o.id === item.answered)?.label ?? 'Skipped';
    return (
      <Caption1 className={styles.resolved}>
        <CheckmarkCircle16Filled className={styles.ok} /> {item.question} · {label}
      </Caption1>
    );
  }
  const answer = async (choice: string) => {
    setBusy(true);
    try {
      await onAnswer(item.id, choice);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className={styles.card} role="group" aria-label="Question">
      <Body1Strong>{item.question}</Body1Strong>
      <div className={styles.cardActions}>
        {item.options.map((o) => (
          <Button key={o.id} disabled={busy} onClick={() => answer(o.id)} title={o.description}>
            {o.label}
          </Button>
        ))}
        <Button appearance="subtle" disabled={busy} onClick={() => answer('none')}>
          Skip
        </Button>
      </div>
    </div>
  );
}
