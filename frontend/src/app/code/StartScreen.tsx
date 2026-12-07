import { useRef, useState } from 'react';
import {
  Body1,
  Body1Strong,
  Button,
  Caption1,
  Input,
  Menu,
  MenuDivider,
  MenuGroup,
  MenuGroupHeader,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  MessageBar,
  MessageBarBody,
  Title2,
  ToggleButton,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import {
  Bug16Regular,
  ChevronDown12Regular,
  Folder16Regular,
  FolderAdd16Regular,
  FolderOpen16Regular,
  Lightbulb16Regular,
  History20Regular,
  Search16Regular,
  TaskListSquareLtr16Regular,
  TextBulletListSquare16Regular,
  TextEditStyle16Regular,
  BranchFork16Regular,
} from '@fluentui/react-icons';
import { api, type CodeMode, type CodeProject } from '../../lib/crs';
import { codeError } from './errors';
import { ModelPicker } from '../ModelPicker';
import { CodeComposer, COMMANDS } from './CodeComposer';

/* The Code tab with no session open: where a session starts.
 *
 * Built like Claude Code's start screen: the composer is the screen, the
 * project it works in is a chip on it, and the mode and model are chosen
 * before the first message rather than discovered after. Recent projects sit
 * under it as cards; quick starts fill in the common first asks. */

const baseName = (folder: string) => folder.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || folder;

function ago(ms: number | null | undefined): string {
  if (!ms) return '';
  const s = Math.max(0, (Date.now() - ms) / 1000);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

const QUICK: { label: string; icon: JSX.Element; prompt: string; mode?: CodeMode }[] = [
  { label: 'Explain this codebase', icon: <TextBulletListSquare16Regular />, prompt: COMMANDS.find((c) => c.name === 'explain')!.prompt! },
  { label: 'Fix the failing tests', icon: <Bug16Regular />, prompt: COMMANDS.find((c) => c.name === 'test')!.prompt! },
  { label: 'Review my changes', icon: <Search16Regular />, prompt: COMMANDS.find((c) => c.name === 'review')!.prompt! },
  { label: 'Plan a new feature', icon: <Lightbulb16Regular />, prompt: 'I want to add: ', mode: 'plan' },
  { label: 'Write a PRIMNOX.md', icon: <TextEditStyle16Regular />, prompt: COMMANDS.find((c) => c.name === 'init')!.prompt! },
];

const useStyles = makeStyles({
  head: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    minHeight: '48px',
    padding: `0 ${tokens.spacingHorizontalL}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    flexShrink: 0,
  },
  scroll: { flex: 1, minHeight: 0, overflowY: 'auto' },
  column: {
    boxSizing: 'border-box',
    width: '100%',
    maxWidth: '760px',
    margin: '0 auto',
    padding: `max(6vh, ${tokens.spacingVerticalXXXL}) ${tokens.spacingHorizontalXL} ${tokens.spacingVerticalXXXL}`,
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalL,
    '@media (max-width: 720px)': { padding: `${tokens.spacingVerticalXL} ${tokens.spacingHorizontalL}` },
  },
  hero: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, textAlign: 'center', alignItems: 'center' },
  title: { letterSpacing: '-0.01em' },
  lead: { color: tokens.colorNeutralForeground3, maxWidth: '520px' },
  project: { maxWidth: '240px', minWidth: 0, fontWeight: tokens.fontWeightRegular, color: tokens.colorNeutralForeground1 },
  projectEmpty: { color: tokens.colorBrandForeground1 },
  projectText: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  menuPath: { display: 'block', color: tokens.colorNeutralForeground3, fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase100, maxWidth: '320px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  pathRow: { display: 'flex', gap: tokens.spacingHorizontalS, marginTop: tokens.spacingVerticalS },
  pathInput: { flex: 1, minWidth: 0 },
  where: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap', marginTop: tokens.spacingVerticalXS, color: tokens.colorNeutralForeground3 },
  wherePath: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0, flex: 1 },
  quick: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalS, justifyContent: 'center' },
  sectionHead: { display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginTop: tokens.spacingVerticalL },
  sectionMeta: { color: tokens.colorNeutralForeground3 },
  grid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: tokens.spacingHorizontalM },
  card: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'flex-start',
    gap: '2px',
    minWidth: 0,
    padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalL}`,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
    color: tokens.colorNeutralForeground1,
    textAlign: 'left',
    cursor: 'pointer',
    transition: `border-color ${tokens.durationFaster} ${tokens.curveEasyEase}, background-color ${tokens.durationFaster} ${tokens.curveEasyEase}`,
    ':hover': { backgroundColor: tokens.colorNeutralBackground2Hover, border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}` },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '1px' },
  },
  cardOn: {
    border: `${tokens.strokeWidthThin} solid ${tokens.colorBrandStroke1}`,
    backgroundColor: tokens.colorBrandBackground2,
    ':hover': { border: `${tokens.strokeWidthThin} solid ${tokens.colorBrandStroke1}`, backgroundColor: tokens.colorBrandBackground2 },
  },
  cardName: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, width: '100%', minWidth: 0 },
  cardTitle: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  cardPath: {
    width: '100%',
    color: tokens.colorNeutralForeground3,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase100,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    direction: 'rtl',
    textAlign: 'left',
  },
  cardMeta: { color: tokens.colorNeutralForeground3, marginTop: tokens.spacingVerticalXXS },
  emptyProjects: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalL}`,
    borderRadius: tokens.borderRadiusLarge,
    /* A quiet card, as the other empty states have: a dashed box around
       "nothing here" read as a wireframe. */
    backgroundColor: tokens.colorNeutralBackground2,
    color: tokens.colorNeutralForeground3,
  },
});

export function StartScreen({
  projects,
  narrow,
  showSessions,
  onShowSessions,
  onStart,
  onManageModels,
}: {
  projects: CodeProject[];
  narrow: boolean;
  /** Whether the Sessions button shows (the list is off screen). */
  showSessions?: boolean;
  onShowSessions: () => void;
  /** Make the session, then send `text` in it when there is any. */
  onStart: (opts: { folder: string; mode: CodeMode; text: string; assetIds: string[]; worktree: boolean }) => Promise<void>;
  onManageModels?: () => void;
}) {
  const s = useStyles();
  const [folder, setFolder] = useState<string | null>(projects[0]?.folder ?? null);
  const [mode, setMode] = useState<CodeMode>('ask');
  const [draft, setDraft] = useState('');
  const [worktree, setWorktree] = useState(false);
  const [pasting, setPasting] = useState(false);
  const [path, setPath] = useState('');
  const [busy, setBusy] = useState<'pick' | 'start' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const composer = useRef<import('./CodeComposer').ComposerHandle | null>(null);

  const pick = async () => {
    setBusy('pick');
    setError(null);
    try {
      const { folder: chosen } = await api.pickCodeFolder();
      if (chosen) setFolder(chosen);
    } catch (e) {
      setError(codeError(e));
    } finally {
      setBusy(null);
      composer.current?.focus();
    }
  };

  const start = async (text: string, assetIds: string[] = [], useFolder = folder, useMode = mode) => {
    if (!useFolder) {
      setError('Choose a project folder first.');
      setMenuOpen(true);
      return false;
    }
    setBusy('start');
    setError(null);
    try {
      await onStart({ folder: useFolder, mode: useMode, text, assetIds, worktree });
      return true;
    } catch (e) {
      setError(codeError(e));
      setBusy(null);
      return false;
    }
  };

  const projectButton = (
    <Menu open={menuOpen} onOpenChange={(_, d) => setMenuOpen(d.open)}>
      <MenuTrigger disableButtonEnhancement>
        <Button
          appearance="subtle"
          size="small"
          icon={<Folder16Regular />}
          className={mergeClasses(s.project, !folder && s.projectEmpty)}
          title={folder ?? undefined}
          disabled={busy !== null}
        >
          <span className={s.projectText}>{folder ? baseName(folder) : 'Choose a project'}</span>
          <ChevronDown12Regular />
        </Button>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          {projects.length > 0 && (
            <>
              <MenuGroup>
                <MenuGroupHeader>Recent</MenuGroupHeader>
                {projects.slice(0, 6).map((p) => (
                  <MenuItem key={p.folder} icon={<Folder16Regular />} onClick={() => setFolder(p.folder)}>
                    {baseName(p.folder)}
                    <span className={s.menuPath}>{p.folder}</span>
                  </MenuItem>
                ))}
              </MenuGroup>
              <MenuDivider />
            </>
          )}
          <MenuItem icon={<FolderOpen16Regular />} onClick={() => void pick()}>
            Choose a folder…
          </MenuItem>
          <MenuItem icon={<FolderAdd16Regular />} onClick={() => setPasting(true)}>
            Paste a path…
          </MenuItem>
        </MenuList>
      </MenuPopover>
    </Menu>
  );

  return (
    <>
      {(showSessions ?? narrow) && (
        <div className={s.head}>
          {/* The app bar above already says Code, with the sidebar button.
              This opens Code's own session list, so it has its own icon and
              its name, not a second copy of that bar. */}
          <Button appearance="subtle" icon={<History20Regular />} onClick={onShowSessions}>
            Sessions
          </Button>
        </div>
      )}
      <div className={s.scroll}>
        <div className={s.column}>
          <div className={mergeClasses(s.hero, 'pnx-reply-in')}>
            <Title2 as="h1" className={s.title}>
              What are we building?
            </Title2>
            <Body1 className={s.lead}>
              Primnox reads, edits and runs code in a folder on this PC, with the same memory and models as your chats.
            </Body1>
          </div>

          {error && (
            <MessageBar intent="error" layout="multiline">
              <MessageBarBody>{error}</MessageBarBody>
            </MessageBar>
          )}

          <CodeComposer
            sessionId={null}
            handle={composer}
            value={draft}
            onChange={setDraft}
            onSend={(text, ids) => start(text, ids)}
            mode={mode}
            onMode={setMode}
            busy={busy === 'start'}
            rows={3}
            dropDown
            autoFocus
            placeholder={folder ? `Describe a task for ${baseName(folder)}…  (/ for commands)` : 'Describe a task, then choose the project it is in…'}
            leading={projectButton}
            trailing={<ModelPicker onManage={onManageModels} />}
            footer={
              <>
                {pasting && (
                  <form
                    className={s.pathRow}
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (path.trim()) {
                        setFolder(path.trim().replace(/^"|"$/g, ''));
                        setPasting(false);
                        setPath('');
                        composer.current?.focus();
                      }
                    }}
                  >
                    <Input
                      className={s.pathInput}
                      value={path}
                      autoFocus
                      onChange={(_, d) => setPath(d.value)}
                      placeholder="C:\Users\you\my-app"
                      aria-label="Project folder path"
                    />
                    <Button type="submit" appearance="primary" disabled={!path.trim()}>
                      Use this folder
                    </Button>
                    <Button appearance="subtle" onClick={() => setPasting(false)}>
                      Cancel
                    </Button>
                  </form>
                )}
                {folder && (
                  <div className={s.where}>
                    <Caption1 className={s.wherePath} title={folder}>
                      {folder}
                    </Caption1>
                    <Tooltip
                      content="Work on a new branch in its own folder (a git worktree), so what you have checked out now is left alone."
                      relationship="description"
                    >
                      <ToggleButton
                        size="small"
                        appearance="subtle"
                        icon={<BranchFork16Regular />}
                        checked={worktree}
                        onClick={() => setWorktree((w) => !w)}
                      >
                        {worktree ? 'New worktree' : 'Use a new worktree'}
                      </ToggleButton>
                    </Tooltip>
                  </div>
                )}
              </>
            }
          />

          <div className={s.quick}>
            {QUICK.map((q) => (
              <Button
                key={q.label}
                appearance="outline"
                shape="circular"
                size="small"
                icon={q.icon}
                disabled={busy !== null}
                onClick={() => {
                  if (q.mode) setMode(q.mode);
                  if (q.prompt.endsWith(': ') || !folder) {
                    setDraft(q.prompt);
                    composer.current?.focus();
                    if (!folder) setMenuOpen(true);
                    return;
                  }
                  void start(q.prompt, [], folder, q.mode ?? mode);
                }}
              >
                {q.label}
              </Button>
            ))}
          </div>

          <div className={s.sectionHead}>
            <Body1Strong>Recent projects</Body1Strong>
            {projects.length > 0 && <Caption1 className={s.sectionMeta}>Pick one, then describe the task</Caption1>}
          </div>
          {projects.length ? (
            <div className={mergeClasses('pnx-stagger', s.grid)}>
              {projects.map((p) => (
                <button
                  key={p.folder}
                  type="button"
                  className={mergeClasses(s.card, p.folder === folder && s.cardOn)}
                  aria-pressed={p.folder === folder}
                  onClick={() => {
                    setFolder(p.folder);
                    composer.current?.focus();
                  }}
                  title={p.folder}
                >
                  <span className={s.cardName}>
                    <Folder16Regular style={{ flexShrink: 0 }} />
                    <Body1Strong className={s.cardTitle}>{baseName(p.folder)}</Body1Strong>
                  </span>
                  <span className={s.cardPath}>{p.folder}</span>
                  <Caption1 className={s.cardMeta}>
                    {p.sessions} {p.sessions === 1 ? 'session' : 'sessions'} · {ago(p.updated_at)}
                  </Caption1>
                </button>
              ))}
            </div>
          ) : (
            <div className={s.emptyProjects}>
              <TaskListSquareLtr16Regular />
              <Body1 style={{ flex: 1 }}>Projects you work in show up here.</Body1>
              <Button size="small" icon={<FolderOpen16Regular />} onClick={() => void pick()} disabled={busy !== null}>
                Choose a folder…
              </Button>
            </div>
          )}
        </div>
      </div>
    </>
  );
}
