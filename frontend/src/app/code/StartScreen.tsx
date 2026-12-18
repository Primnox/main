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
import { ago } from '../../lib/ago';
import { PnxBranch16, PnxChevronDown12, PnxFolder16, PnxFolderAdd16, PnxFolderOpen16, PnxHistory20 } from '@primnox/ui';
import { api, type CodeMode, type CodeProject } from '../../lib/crs';
import { codeError } from './errors';
import { homeShort } from './paths';
import { ModelPicker } from '../ModelPicker';
import { CodeComposer } from './CodeComposer';
import { COLOURS, dress, INK } from '../desk/colours';
import { DeskArt } from '../desk/DeskArt';
import { Drop } from '../Drop';
import { homeMood } from '../dropMood';

/* The Code tab with no session open: where a session starts.
 *
 * Built like Claude Code's start screen: the composer is the screen, the
 * project it works in is a chip on it, and the mode and model are chosen
 * before the first message rather than discovered after. Recent projects sit
 * under it as cards; the common first asks are slash commands in the box (/explain, /test,
 * /review, /init), not a row of chips under it. */

const baseName = (folder: string) => folder.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || folder;

// Projects shown before "Show all": a long list pushed everything else off the screen.
const PROJECTS_SHOWN = 6;

const useStyles = makeStyles({
  head: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    // As the session's bar: 56px and no rule under it.
    minHeight: '56px',
    padding: `0 ${tokens.spacingHorizontalL}`,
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
  lead: { color: tokens.colorNeutralForeground3, maxWidth: '460px', textAlign: 'center', textWrap: 'balance' } as Record<string, string>,
  project: { maxWidth: '240px', minWidth: 0, fontWeight: tokens.fontWeightRegular, color: tokens.colorNeutralForeground1 },
  projectEmpty: { color: tokens.colorBrandForeground1 },
  projectText: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  menuPath: { display: 'block', color: tokens.colorNeutralForeground3, fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase100, maxWidth: '320px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  pathRow: { display: 'flex', gap: tokens.spacingHorizontalS, marginTop: tokens.spacingVerticalS },
  pathInput: { flex: 1, minWidth: 0 },
  where: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap', marginTop: tokens.spacingVerticalXS, color: tokens.colorNeutralForeground3 },
  wherePath: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0, flex: 1 },
  sectionHead: { display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginTop: tokens.spacingVerticalL },
  sectionMeta: { color: tokens.colorNeutralForeground3 },
  grid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: tokens.spacingHorizontalM },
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
  // Each project keeps its colour, as the things on Home's desk do.
  const hues = dress(projects.map((p) => p.folder));
  const [folder, setFolder] = useState<string | null>(projects[0]?.folder ?? null);
  const [mode, setMode] = useState<CodeMode>('ask');
  const [draft, setDraft] = useState('');
  const [worktree, setWorktree] = useState(false);
  const [pasting, setPasting] = useState(false);
  const [path, setPath] = useState('');
  const [busy, setBusy] = useState<'pick' | 'start' | null>(null);
  const page = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [allProjects, setAllProjects] = useState(false);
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
          icon={<PnxFolder16 />}
          className={mergeClasses(s.project, !folder && s.projectEmpty)}
          title={folder ?? undefined}
          disabled={busy !== null}
        >
          <span className={s.projectText}>{folder ? baseName(folder) : 'Choose a project'}</span>
          <PnxChevronDown12 />
        </Button>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          {projects.length > 0 && (
            <>
              <MenuGroup>
                <MenuGroupHeader>Recent</MenuGroupHeader>
                {projects.slice(0, 6).map((p) => (
                  <MenuItem key={p.folder} icon={<PnxFolder16 />} onClick={() => setFolder(p.folder)}>
                    {baseName(p.folder)}
                    <span className={s.menuPath} title={p.folder}>{homeShort(p.folder)}</span>
                  </MenuItem>
                ))}
              </MenuGroup>
              <MenuDivider />
            </>
          )}
          <MenuItem icon={<PnxFolderOpen16 />} onClick={() => void pick()}>
            Choose a folder…
          </MenuItem>
          <MenuItem icon={<PnxFolderAdd16 />} onClick={() => setPasting(true)}>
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
          <Button appearance="subtle" icon={<PnxHistory20 />} onClick={onShowSessions}>
            Sessions
          </Button>
        </div>
      )}
      <div className={s.scroll} ref={page}>
        <div className={s.column}>
          <div className={mergeClasses(s.hero, 'pnx-reply-in')}>
            <Drop root={page} mood={busy === 'start' ? 'thinking' : homeMood()} />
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
            placeholder={folder ? `Describe a task for ${baseName(folder)}…${narrow ? '' : ' (/ for commands)'}` : 'Describe a task, then choose the project it is in…'}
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
                      {homeShort(folder)}
                    </Caption1>
                    <Tooltip
                      content="Work on a new branch in its own folder (a git worktree), so what you have checked out now is left alone."
                      relationship="description"
                    >
                      <ToggleButton
                        size="small"
                        appearance="subtle"
                        icon={<PnxBranch16 />}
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


          <div className={s.sectionHead}>
            <Body1Strong>Recent projects</Body1Strong>
            {projects.length > 0 && <Caption1 className={s.sectionMeta}>Pick one, then describe the task</Caption1>}
          </div>
          {projects.length ? (
            <div className={mergeClasses('pnx-stagger', s.grid)}>
              {(allProjects ? projects : projects.slice(0, PROJECTS_SHOWN)).map((p, i) => (
                <button
                  key={p.folder}
                  type="button"
                  className="pnx-tile pnx-project"
                  style={{ backgroundColor: hues[i], color: INK }}
                  aria-pressed={p.folder === folder}
                  onClick={() => {
                    setFolder(p.folder);
                    composer.current?.focus();
                  }}
                  title={p.folder}
                >
                  <DeskArt seed={p.folder} drawn={(COLOURS as readonly string[]).indexOf(hues[i])} />
                  <span className="pnx-tile-title">{baseName(p.folder)}</span>
                  <span className="pnx-tile-line">
                    {p.sessions} {p.sessions === 1 ? 'session' : 'sessions'}, {ago(p.updated_at)}
                  </span>
                </button>
              ))}
            </div>
          ) : null}
          {projects.length > PROJECTS_SHOWN && (
            <Button appearance="subtle" size="small" style={{ alignSelf: 'flex-start' }} aria-expanded={allProjects} onClick={() => setAllProjects((a) => !a)}>
              {allProjects ? 'Show fewer' : `Show all ${projects.length} projects`}
            </Button>
          )}
          {projects.length ? null : (
            <div className={s.emptyProjects}>
              {/* Projects are folders; a task list here said something else. */}
              <PnxFolder16 />
              <Body1 style={{ flex: 1 }}>Projects you work in show up here.</Body1>
              <Button size="small" icon={<PnxFolderOpen16 />} onClick={() => void pick()} disabled={busy !== null}>
                Choose a folder…
              </Button>
            </div>
          )}
        </div>
      </div>
    </>
  );
}
