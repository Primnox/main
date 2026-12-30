import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Button,
  Caption1,
  Input,
  Menu,
  MenuDivider,
  MenuGroup,
  MenuGroupHeader,
  MenuItem,
  MenuItemRadio,
  MenuItemSwitch,
  MenuList,
  MenuPopover,
  MenuTrigger,
  MessageBar,
  MessageBarBody,
  Popover,
  PopoverSurface,
  PopoverTrigger,
  Title1,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import {
  PnxAdd24,
  PnxBranch16,
  PnxCheck16,
  PnxCopy16,
  PnxChevronDown12,
  PnxDesktop16,
  PnxEdit16,
  PnxFolder16,
  PnxFolderAdd16,
  PnxFolderOpen16,
  PnxFolderOpen24,
  PnxHistory20,
  PnxSearch16,
} from '@primnox/ui';
import { api, type CodeEffort, type CodeEngineId, type CodeMode, type CodeProject } from '../../lib/crs';
import { firstName, useCalled } from '../called';
import { codeError } from './errors';
import { homeShort } from './paths';
import { ago } from '../../lib/ago';
import { COLOURS, INK, dress } from '../desk/colours';
import { DeskArt } from '../desk/DeskArt';
import { seedOf, TileSkin } from '../liquid/Skin';
import { ModelPicker } from '../ModelPicker';
import { EngineStart, WhoWorks } from './EnginePicker';
import { CodeComposer } from './CodeComposer';
import { Drop } from '../Drop';
import { homeMood } from '../dropMood';

/* The Code tab with no session open: where a session starts.
 *
 * One question and one box, and under it what you were working on, as the tiles Home has: a bare box
 * over a row of small grey words ("Local", "Auto") told nobody what this place was for. Nothing has to
 * be chosen first. With no project picked, what you ask for gets a new one of its own, named from it.
 * The rest of what a session needs is under the box, left to right as a person decides it: which
 * project, where in it, then which model and how hard it thinks. */

export type StartChoices = {
  folder: string;
  mode: CodeMode;
  text: string;
  assetIds: string[];
  worktree: boolean;
  /** null: stay on what the folder has checked out. */
  branch: string | null;
  effort: CodeEffort;
  engine: CodeEngineId;
  /** What another agent works with, chosen here; left out, it is what it had last. */
  model?: string;
  thinking?: string;
};

const baseName = (folder: string) => folder.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || folder;

// Recent folders shown in the menu before a search narrows them.
const RECENT_SHOWN = 8;
// And as tiles, beside the two ways to begin.
const SHELF = 3;

/** What a project is called, from what was asked for: its first sentence, as far as a folder's name should go. */
export function projectName(text: string): string {
  let name = '';
  for (const word of text.trim().split(/[.!?…।\n]/)[0].split(/\s+/).slice(0, 7)) {
    if (name && name.length + word.length > 39) break;
    name = `${name} ${word}`.trim();
  }
  return name;
}

/* Nothing made yet: a box and "Open a folder" told a newcomer nothing about what to ask for. A press
   puts the words in the box, to change and send; nothing starts by itself. */
const IDEAS = [
  { title: 'A page for my shop', line: 'To put on the web', text: 'Make a web page for my shop. Ask me its name, what it sells and when it is open, then build it.' },
  { title: 'A little game', line: 'Plays in the browser', text: 'Make a small game I can play in the browser, with a score, and that works on a phone too.' },
  { title: 'A tool for one job', line: 'Like splitting a bill', text: 'Make a small page that splits a bill between friends, with a tip, and shows what each one pays.' },
];

const EFFORTS: { value: CodeEffort; label: string; about: string }[] = [
  { value: 'auto', label: 'Auto', about: 'The model decides how long to think' },
  { value: 'low', label: 'Low', about: 'Quick answers, small edits' },
  { value: 'medium', label: 'Medium', about: 'Most everyday work' },
  { value: 'high', label: 'High', about: 'Hard bugs and bigger changes' },
];

const useStyles = makeStyles({
  head: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    minHeight: '56px',
    padding: `0 ${tokens.spacingHorizontalL}`,
    flexShrink: 0,
  },
  scroll: { flex: 1, minHeight: 0, overflowY: 'auto', display: 'flex', flexDirection: 'column' },
  column: {
    boxSizing: 'border-box',
    width: '100%',
    // The box is 800px at most (CodeComposer): the tiles and the words over it share its edges.
    maxWidth: `calc(800px + 2 * ${tokens.spacingHorizontalXL})`,
    margin: 'auto',
    padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalXL}`,
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXL,
    '@media (max-width: 720px)': { padding: `${tokens.spacingVerticalXL} ${tokens.spacingHorizontalL}` },
  },
  title: { letterSpacing: '-0.015em', fontWeight: tokens.fontWeightRegular },
  lead: { display: 'block', marginTop: tokens.spacingVerticalS, color: tokens.colorNeutralForeground2, fontSize: tokens.fontSizeBase400, lineHeight: tokens.lineHeightBase400 },
  box: { position: 'relative' },
  // The mascot sits on the box's top edge, near the right, as if leaning on it.
  drop: { position: 'absolute', right: '28px', top: '-34px', pointerEvents: 'none', zIndex: 1 },
  choices: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXS,
    flexWrap: 'wrap',
    marginTop: tokens.spacingVerticalS,
  },
  spacer: { flex: 1 },
  chip: { maxWidth: '240px', minWidth: 0, fontWeight: tokens.fontWeightRegular, color: tokens.colorNeutralForeground2 },
  chipText: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  effort: { color: tokens.colorNeutralForeground3, fontWeight: tokens.fontWeightRegular },
  picker: { width: '320px', padding: tokens.spacingVerticalXS, display: 'flex', flexDirection: 'column' },
  pickerHead: {
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM} ${tokens.spacingVerticalXXS}`,
    color: tokens.colorNeutralForeground3,
    fontWeight: tokens.fontWeightSemibold,
  },
  pickerRow: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    width: '100%',
    padding: `${tokens.spacingVerticalSNudge} ${tokens.spacingHorizontalM}`,
    border: 'none',
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: 'transparent',
    color: tokens.colorNeutralForeground1,
    font: 'inherit',
    textAlign: 'left',
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}` },
    ':disabled': { color: tokens.colorNeutralForegroundDisabled, cursor: 'default' },
  },
  rowText: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  rowPath: { color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200 },
  branchList: { maxHeight: 'min(360px, 60vh)', overflowY: 'auto' },
  rule: { height: '1px', margin: `${tokens.spacingVerticalXS} 0`, backgroundColor: tokens.colorNeutralStroke2 },
  none: { padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`, color: tokens.colorNeutralForeground3 },
  pathRow: { display: 'flex', gap: tokens.spacingHorizontalS, marginTop: tokens.spacingVerticalS },
  pathInput: { flex: 1, minWidth: 0 },
});

export function StartScreen({
  projects,
  loaded = true,
  narrow,
  showSessions,
  onShowSessions,
  onStart,
  onManageModels,
  accountName,
}: {
  projects: CodeProject[];
  /** Whether `projects` is the answer yet: ideas for a newcomer are not flashed at somebody who isn't one. */
  loaded?: boolean;
  narrow: boolean;
  /** Whether the Sessions button shows (the list is off screen). */
  showSessions?: boolean;
  onShowSessions: () => void;
  /** Make the session, then send `text` in it when there is any. */
  onStart: (opts: StartChoices) => Promise<void>;
  onManageModels?: () => void;
  accountName?: string;
}) {
  const s = useStyles();
  // Until the person says which, it is the project used last, even when the list of them comes after the
  // screen does: sent before that, a request for it would have gone to a new, empty one.
  const [picked, setFolder] = useState<string | null | undefined>(undefined);
  const folder = picked === undefined ? (projects[0]?.folder ?? null) : picked;
  const [mode, setMode] = useState<CodeMode>('ask');
  const [effort, setEffort] = useState<CodeEffort>('auto');
  const [engine, setEngine] = useState<CodeEngineId>('primnox');
  const [theirs, setTheirs] = useState<{ model?: string; thinking?: string }>({});
  const [draft, setDraft] = useState('');
  const [worktree, setWorktree] = useState(false);
  const [branches, setBranches] = useState<{ branches: string[]; current: string | null; repo: boolean } | null>(null);
  const [branch, setBranch] = useState<string | null>(null);
  const [pasting, setPasting] = useState(false);
  const [path, setPath] = useState('');
  const [busy, setBusy] = useState<'pick' | 'start' | 'new' | null>(null);
  const page = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [folderOpen, setFolderOpen] = useState(false);
  const [search, setSearch] = useState('');
  const composer = useRef<import('./CodeComposer').ComposerHandle | null>(null);
  const called = useCalled();
  const name = called || firstName(accountName);

  // The folder's branches, read again for each folder chosen; an answer for
  // a folder already left is dropped.
  const shelf = useMemo(() => projects.slice(0, narrow ? 2 : SHELF), [projects, narrow]);
  const colours = useMemo(() => dress(shelf.map((p) => `folder:${p.folder}`)), [shelf]);
  const fresh = loaded && !projects.length;

  useEffect(() => {
    setBranches(null);
    setBranch(null);
    if (!folder) return;
    let live = true;
    api.codeFolderBranches(folder).then(
      (b) => live && setBranches(b),
      () => live && setBranches({ branches: [], current: null, repo: false }),
    );
    return () => {
      live = false;
    };
  }, [folder]);

  const recent = useMemo(() => {
    const q = search.trim().toLowerCase();
    const hits = q ? projects.filter((p) => p.folder.toLowerCase().includes(q)) : projects;
    return hits.slice(0, RECENT_SHOWN);
  }, [projects, search]);

  const choose = (chosen: string) => {
    setFolder(chosen);
    setFolderOpen(false);
    setSearch('');
    composer.current?.focus();
  };

  const pick = async () => {
    setFolderOpen(false);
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

  // Named from what is already typed, when there is something.
  const newProject = async (text: string) => (await api.newCodeProject(projectName(text))).folder;

  const fromScratch = async () => {
    setFolderOpen(false);
    setBusy('new');
    setError(null);
    try {
      setFolder(await newProject(draft));
    } catch (e) {
      setError(codeError(e));
    } finally {
      setBusy(null);
      composer.current?.focus();
    }
  };

  const start = async (text: string, assetIds: string[] = []) => {
    setBusy('start');
    setError(null);
    try {
      // It said "Choose a folder for the session first." to somebody who had none, and only wanted something made.
      const into = folder ?? (await newProject(text));
      if (!folder) setFolder(into);
      const switchTo = branch && branch !== branches?.current ? branch : null;
      await onStart({ folder: into, mode, text, assetIds, worktree, branch: worktree ? branch : switchTo, effort, engine, ...(engine === 'primnox' ? {} : theirs) });
      return true;
    } catch (e) {
      setError(codeError(e));
      setBusy(null);
      return false;
    }
  };

  const shownBranch = branch ?? branches?.current ?? null;

  const folderPicker = (
    <Popover open={folderOpen} onOpenChange={(_, d) => setFolderOpen(d.open)} positioning="below-start" trapFocus>
      <PopoverTrigger disableButtonEnhancement>
        <Button
          appearance="subtle"
          size="small"
          icon={<PnxFolder16 />}
          className={s.chip}
          title={folder ?? undefined}
          disabled={busy !== null}
        >
          <span className={s.chipText}>{folder ? baseName(folder) : 'A new project'}</span>
          <PnxChevronDown12 />
        </Button>
      </PopoverTrigger>
      <PopoverSurface className={s.picker} aria-label="Choose a folder">
        <Input
          appearance="underline"
          contentBefore={<PnxSearch16 />}
          placeholder="Search folders"
          aria-label="Search folders"
          value={search}
          autoFocus
          onChange={(_, d) => setSearch(d.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && recent[0]) choose(recent[0].folder);
          }}
        />
        <Caption1 className={s.pickerHead}>Recent</Caption1>
        {!search && (
          <button type="button" className={s.pickerRow} onClick={() => void fromScratch()}>
            <PnxEdit16 />
            <span className={s.rowText}>Start something new</span>
          </button>
        )}
        {recent.map((p) => (
          <button key={p.folder} type="button" className={s.pickerRow} onClick={() => choose(p.folder)} title={p.folder}>
            <PnxFolder16 />
            <span className={s.rowText}>
              {baseName(p.folder)} <span className={s.rowPath}>{homeShort(p.folder)}</span>
            </span>
            {p.folder === folder && <PnxCheck16 />}
          </button>
        ))}
        {search && !recent.length && <Caption1 className={s.none}>No recent folder matches “{search.trim()}”.</Caption1>}
        <div className={s.rule} />
        <button type="button" className={s.pickerRow} onClick={() => void pick()}>
          <PnxFolderOpen16 />
          <span className={s.rowText}>Open a folder…</span>
        </button>
        <button
          type="button"
          className={s.pickerRow}
          onClick={() => {
            setFolderOpen(false);
            setPasting(true);
          }}
        >
          <PnxFolderAdd16 />
          <span className={s.rowText}>Paste a path…</span>
        </button>
      </PopoverSurface>
    </Popover>
  );

  const runsOn = (
    <Menu
      checkedValues={{ worktree: worktree ? ['on'] : [], branch: shownBranch ? [shownBranch] : [] }}
      onCheckedValueChange={(_, d) => {
        if (d.name === 'worktree') setWorktree(d.checkedItems.includes('on'));
        if (d.name === 'branch') setBranch(d.checkedItems[0] ?? null);
      }}
    >
      <MenuTrigger disableButtonEnhancement>
        <Button appearance="subtle" size="small" icon={<PnxDesktop16 />} className={s.chip} disabled={busy !== null || !folder}>
          <span className={s.chipText}>{worktree ? 'In a copy' : 'On this PC'}</span>
          <PnxChevronDown12 />
        </Button>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          <MenuGroup>
            <MenuGroupHeader>Runs on</MenuGroupHeader>
            {/* The one place a session runs today: this PC, in the chosen folder. */}
            <MenuItem icon={<PnxDesktop16 />} secondaryContent={<PnxCheck16 />}>
              This PC
            </MenuItem>
          </MenuGroup>
          <MenuDivider />
          {branches?.repo && branches.branches.length > 0 ? (
            <Menu>
              <MenuTrigger disableButtonEnhancement>
                <MenuItem icon={<PnxBranch16 />} secondaryContent={shownBranch ?? undefined}>
                  Branch
                </MenuItem>
              </MenuTrigger>
              {/* Newest first and scrolling: a repository with forty branches ran off the screen. */}
              <MenuPopover className={s.branchList}>
                <MenuList
                  checkedValues={{ branch: shownBranch ? [shownBranch] : [] }}
                  onCheckedValueChange={(_, d) => setBranch(d.checkedItems[0] ?? null)}
                >
                  {branches.branches.slice(0, 50).map((b) => (
                    <MenuItemRadio key={b} name="branch" value={b}>
                      {b}
                      {b === branches.current ? ' (checked out)' : ''}
                    </MenuItemRadio>
                  ))}
                </MenuList>
              </MenuPopover>
            </Menu>
          ) : (
            <MenuItem icon={<PnxBranch16 />} disabled secondaryContent={branches ? 'Not a git repository' : 'Reading…'}>
              Branch
            </MenuItem>
          )}
          <MenuItemSwitch name="worktree" value="on" icon={<PnxCopy16 />} disabled={!branches?.repo}>
            Work in a copy (worktree)
          </MenuItemSwitch>
        </MenuList>
      </MenuPopover>
    </Menu>
  );

  const effortPicker = (
    <Menu checkedValues={{ effort: [effort] }} onCheckedValueChange={(_, d) => setEffort((d.checkedItems[0] as CodeEffort) ?? 'auto')}>
      <MenuTrigger disableButtonEnhancement>
        <Button appearance="subtle" size="small" className={s.effort} aria-label={`Effort: ${effort}`}>
          Thinking: {EFFORTS.find((e) => e.value === effort)?.label.toLowerCase()}
          <PnxChevronDown12 />
        </Button>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          <MenuGroup>
            <MenuGroupHeader>How hard it thinks</MenuGroupHeader>
            {EFFORTS.map((e) => (
              <MenuItemRadio key={e.value} name="effort" value={e.value} secondaryContent={e.about}>
                {e.label}
              </MenuItemRadio>
            ))}
          </MenuGroup>
        </MenuList>
      </MenuPopover>
    </Menu>
  );

  return (
    <>
      {(showSessions ?? narrow) && (
        <div className={s.head}>
          <Button appearance="subtle" icon={<PnxHistory20 />} onClick={onShowSessions}>
            Sessions
          </Button>
        </div>
      )}
      <div className={s.scroll} ref={page}>
        <div className={s.column}>
          <div className="pnx-reply-in">
            <Title1 as="h1" className={s.title}>
              {name ? `What’s next, ${name}?` : 'What’s next?'}
            </Title1>
            <span className={s.lead}>Say what you want in your own words. Primnox builds it on this PC, and shows you what it did.</span>
          </div>

          {error && (
            <MessageBar intent="error" layout="multiline">
              <MessageBarBody>{error}</MessageBarBody>
            </MessageBar>
          )}

          <div className={s.box}>
            <div className={s.drop} aria-hidden="true">
              <Drop root={page} size={44} mood={busy === 'start' ? 'thinking' : homeMood()} />
            </div>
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
              placeholder={folder ? `Say what you want done in ${baseName(folder)}…` : 'Say what you want made: a page for my bakery, a game, a tool…'}
              footer={
                <>
                  <div className={s.choices}>
                    {folderPicker}
                    {runsOn}
                    <span className={s.spacer} />
                    <WhoWorks value={engine} onChange={(e) => { setEngine(e); setTheirs({}); }} onManage={onManageModels} disabled={busy !== null} />
                    {/* Another agent has models and thinking levels of its own. */}
                    {engine !== 'primnox' && <EngineStart engine={engine} chosen={theirs} onChange={setTheirs} disabled={busy !== null} />}
                    {engine === 'primnox' && <ModelPicker onManage={onManageModels} />}
                    {engine === 'primnox' && effortPicker}
                  </div>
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
                </>
              }
            />
          </div>

          {/* What there is to carry on with, and the two ways to begin. A press chooses it and gives the box the keys. */}
          <ul className="pnx-code-shelf" aria-label={fresh ? 'Ideas to start with' : 'Projects'}>
            {fresh && IDEAS.map((idea, i) => (
              <li key={idea.title} className="pnx-slot" style={{ animationDelay: `${i * 45}ms` }}>
                <button type="button" className="pnx-tile" disabled={busy !== null} style={{ backgroundColor: COLOURS[i], color: INK }} onClick={() => { setFolder(null); setDraft(idea.text); composer.current?.focus(); }}>
                  <TileSkin colour={COLOURS[i]} seed={2 + i} stirs />
                  <DeskArt seed={idea.title} drawn={i} />
                  <span className="pnx-tile-title">{idea.title}</span>
                  <span className="pnx-tile-line">{idea.line}</span>
                </button>
              </li>
            ))}
            {shelf.map((p, i) => (
              <li key={p.folder} className="pnx-slot" style={{ animationDelay: `${i * 45}ms` }}>
                <button
                  type="button"
                  className="pnx-tile"
                  aria-pressed={p.folder === folder}
                  title={p.folder}
                  disabled={busy !== null}
                  style={{ backgroundColor: colours[i], color: INK }}
                  onClick={() => choose(p.folder)}
                >
                  <TileSkin colour={colours[i]} seed={seedOf(p.folder)} stirs />
                  <DeskArt seed={`folder:${p.folder}`} drawn={(COLOURS as readonly string[]).indexOf(colours[i])} />
                  <span className="pnx-tile-title">{baseName(p.folder)}</span>
                  <span className="pnx-tile-line">{p.updated_at ? ago(p.updated_at) : 'Not used yet'}</span>
                </button>
              </li>
            ))}
            {!fresh && (
              <li className="pnx-slot">
                <button type="button" className="pnx-tile" data-plain="" aria-pressed={!folder} disabled={busy !== null} onClick={() => { setFolder(null); composer.current?.focus(); }}>
                  <PnxAdd24 className="pnx-tile-sign" />
                  <span className="pnx-tile-title">Start something new</span>
                  <span className="pnx-tile-line">In a folder of its own</span>
                </button>
              </li>
            )}
            <li className="pnx-slot">
              <button type="button" className="pnx-tile" data-plain="" disabled={busy !== null} onClick={() => void pick()}>
                <PnxFolderOpen24 className="pnx-tile-sign" />
                <span className="pnx-tile-title">Open a folder…</span>
                <span className="pnx-tile-line">Work on files you have</span>
              </button>
            </li>
          </ul>
        </div>
      </div>
    </>
  );
}
