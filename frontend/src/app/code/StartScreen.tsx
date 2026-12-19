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
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import {
  PnxBranch16,
  PnxCheck16,
  PnxChevronDown12,
  PnxDesktop16,
  PnxEdit16,
  PnxFolder16,
  PnxFolderAdd16,
  PnxFolderOpen16,
  PnxHistory20,
  PnxSearch16,
} from '@primnox/ui';
import { api, type CodeEffort, type CodeMode, type CodeProject } from '../../lib/crs';
import { firstName } from '../ChatHome';
import { codeError } from './errors';
import { homeShort } from './paths';
import { ModelPicker } from '../ModelPicker';
import { CodeComposer } from './CodeComposer';
import { Drop } from '../Drop';
import { homeMood } from '../dropMood';

/* The Code tab with no session open: where a session starts.
 *
 * One question and one box, with what the session needs chosen under it, left
 * to right as a person decides them: which folder, where it runs (this PC,
 * which branch, a worktree or not), then which model and how hard it thinks.
 * Recent folders live in the folder menu, not as cards under the box: the
 * cards pushed the box up and the choice that matters most out of reach. */

export type StartChoices = {
  folder: string;
  mode: CodeMode;
  text: string;
  assetIds: string[];
  worktree: boolean;
  /** null: stay on what the folder has checked out. */
  branch: string | null;
  effort: CodeEffort;
};

const baseName = (folder: string) => folder.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || folder;

// Recent folders shown in the menu before a search narrows them.
const RECENT_SHOWN = 8;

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
    maxWidth: '760px',
    margin: 'auto',
    // A little above the middle, where the eye lands first.
    padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalXL} 14vh`,
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXL,
    '@media (max-width: 720px)': { padding: `${tokens.spacingVerticalXL} ${tokens.spacingHorizontalL}` },
  },
  title: { textAlign: 'center', letterSpacing: '-0.015em', fontWeight: tokens.fontWeightRegular },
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
  chipEmpty: { color: tokens.colorBrandForeground1 },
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
  narrow,
  showSessions,
  onShowSessions,
  onStart,
  onManageModels,
  accountName,
}: {
  projects: CodeProject[];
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
  const [folder, setFolder] = useState<string | null>(projects[0]?.folder ?? null);
  const [mode, setMode] = useState<CodeMode>('ask');
  const [effort, setEffort] = useState<CodeEffort>('auto');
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
  const name = firstName(accountName);

  // The folder's branches, read again for each folder chosen; an answer for
  // a folder already left is dropped.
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

  const fromScratch = async () => {
    setFolderOpen(false);
    setBusy('new');
    setError(null);
    try {
      // Named from what is already typed, when there is something.
      const { folder: made } = await api.newCodeProject(draft.split(/\s+/).slice(0, 4).join(' '));
      setFolder(made);
    } catch (e) {
      setError(codeError(e));
    } finally {
      setBusy(null);
      composer.current?.focus();
    }
  };

  const start = async (text: string, assetIds: string[] = []) => {
    if (!folder) {
      setError('Choose a folder for the session first.');
      setFolderOpen(true);
      return false;
    }
    setBusy('start');
    setError(null);
    try {
      const switchTo = branch && branch !== branches?.current ? branch : null;
      await onStart({ folder, mode, text, assetIds, worktree, branch: worktree ? branch : switchTo, effort });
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
          className={mergeClasses(s.chip, !folder && s.chipEmpty)}
          title={folder ?? undefined}
          disabled={busy !== null}
        >
          <span className={s.chipText}>{folder ? baseName(folder) : 'Choose a folder'}</span>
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
            <span className={s.rowText}>Start from scratch</span>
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
          <span className={s.chipText}>{worktree ? 'Local · worktree' : 'Local'}</span>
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
          <MenuItemSwitch name="worktree" value="on" icon={<PnxBranch16 />} disabled={!branches?.repo}>
            Worktree
          </MenuItemSwitch>
        </MenuList>
      </MenuPopover>
    </Menu>
  );

  const effortPicker = (
    <Menu checkedValues={{ effort: [effort] }} onCheckedValueChange={(_, d) => setEffort((d.checkedItems[0] as CodeEffort) ?? 'auto')}>
      <MenuTrigger disableButtonEnhancement>
        <Button appearance="subtle" size="small" className={s.effort} aria-label={`Effort: ${effort}`}>
          {EFFORTS.find((e) => e.value === effort)?.label}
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
          <Title1 as="h1" className={mergeClasses(s.title, 'pnx-reply-in')}>
            {name ? `What’s next, ${name}?` : 'What’s next?'}
          </Title1>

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
              placeholder={narrow ? 'Describe a task or ask a question' : 'Describe a task or ask a question (/ for commands)'}
              footer={
                <>
                  <div className={s.choices}>
                    {folderPicker}
                    {runsOn}
                    <span className={s.spacer} />
                    <ModelPicker onManage={onManageModels} />
                    {effortPicker}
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
        </div>
      </div>
    </>
  );
}
