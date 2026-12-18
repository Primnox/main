import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Body1,
  Button,
  Input,
  Caption1,
  DrawerBody,
  DrawerHeader,
  DrawerHeaderTitle,
  Menu,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  OverlayDrawer,
  Tab,
  TabList,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner, PnxBranch16, PnxCheck12, PnxCheck16, PnxChevronDown16, PnxChevronRight16, PnxCode16, PnxComment16, PnxCopy16, PnxDismiss20, PnxDocumentEdit16, PnxFolderOpen16, PnxRefresh16, PnxShield16, PnxUndo16 } from '@primnox/ui';
import { CheckDialog } from './CheckDialog';
import { ApiError, api, type CodeFileDiff, type CodeGitStatus } from '../../lib/crs';
import { codeError } from './errors';
import type { CodeTurn } from './codeFold';
import { FileCheck, GitActions } from './SessionPanes';

/* The parts of the Code tab around the transcript: what changed (by Primnox,
 * and uncommitted in git), the folder's "open in" menu, and copying a block.
 * The diff view lives here because both the transcript and the Changes panel
 * draw diffs. */

const useStyles = makeStyles({
  preWrap: { position: 'relative' },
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
  preTall: { maxHeight: '520px' },
  line: { display: 'flex', whiteSpace: 'pre', padding: `0 ${tokens.spacingHorizontalM}`, minWidth: 'max-content' },
  gutter: { width: '16px', flexShrink: 0, color: tokens.colorNeutralForeground4, userSelect: 'none' },
  /* A faint tint and a coloured edge, with the code itself in the normal
     text colour: full green and red blocks were loud enough to make a long
     diff hard to read, in dark mode above all. */
  lineAdd: {
    backgroundColor: `color-mix(in srgb, ${tokens.colorPaletteGreenForeground1} 13%, transparent)`,
    boxShadow: `inset 3px 0 0 ${tokens.colorPaletteGreenForeground1}`,
    color: tokens.colorNeutralForeground1,
  },
  lineDel: {
    backgroundColor: `color-mix(in srgb, ${tokens.colorPaletteRedForeground1} 13%, transparent)`,
    boxShadow: `inset 3px 0 0 ${tokens.colorPaletteRedForeground1}`,
    color: tokens.colorNeutralForeground1,
  },
  lineHunk: { color: tokens.colorNeutralForeground3, display: 'flex', alignItems: 'center' },
  /* Keep / Reject on a hunk's @@ line, quiet until wanted. */
  hunkActions: { marginLeft: 'auto', display: 'inline-flex', gap: '2px', paddingLeft: tokens.spacingHorizontalS, fontFamily: tokens.fontFamilyBase },
  hunkButton: { minWidth: 0, height: '22px', padding: '0 6px', fontSize: tokens.fontSizeBase100 },
  keptMark: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '3px',
    padding: '0 6px',
    borderRadius: tokens.borderRadiusMedium,
    fontSize: tokens.fontSizeBase100,
    color: tokens.colorNeutralForeground2,
    backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 18%, transparent)',
  },
  // A kept hunk fades back: reviewed, nothing more to do there.
  lineKept: { opacity: 0.55 },
  lineHost: { position: 'relative', ':hover > .pnx-line-note': { opacity: 1 } },
  lineNote: {
    position: 'sticky',
    left: 0,
    width: '20px',
    minWidth: '20px',
    height: '18px',
    padding: 0,
    marginRight: '-4px',
    border: 'none',
    borderRadius: tokens.borderRadiusSmall,
    background: tokens.colorBrandBackground,
    color: tokens.colorNeutralForegroundOnBrand,
    display: 'inline-grid',
    placeItems: 'center',
    cursor: 'pointer',
    opacity: 0,
    ':focus-visible': { opacity: 1 },
  },
  noteForm: { display: 'flex', gap: tokens.spacingHorizontalS, padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`, fontFamily: tokens.fontFamilyBase, whiteSpace: 'normal' },
  /* Over the block's top-right corner, out of the way until the block is
     pointed at or the button itself has focus. */
  copy: {
    position: 'absolute',
    top: tokens.spacingVerticalXS,
    right: tokens.spacingHorizontalS,
    zIndex: 1,
    opacity: 0,
    backgroundColor: tokens.colorNeutralBackground1,
    transition: `opacity ${tokens.durationFaster} ${tokens.curveEasyEase}`,
    ':focus-visible': { opacity: 1 },
  },
  copyHost: { ':hover > button': { opacity: 1 } },

  noShrink: { flexShrink: 0 },
  diffStat: { display: 'inline-flex', alignItems: 'baseline', gap: '6px', fontVariantNumeric: 'tabular-nums' },
  statFiles: { color: tokens.colorNeutralForeground3 },

  drawer: { width: 'min(560px, 100vw)' },
  body: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, paddingBottom: tokens.spacingVerticalXL },
  tabs: { marginBottom: tokens.spacingVerticalS },
  lead: { color: tokens.colorNeutralForeground3 },
  list: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS },
  file: { display: 'flex', flexDirection: 'column', minWidth: 0 },
  fileRow: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    minWidth: 0,
    width: '100%',
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS}`,
    border: 'none',
    borderRadius: tokens.borderRadiusMedium,
    background: 'transparent',
    color: tokens.colorNeutralForeground1,
    textAlign: 'left',
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorSubtleBackgroundHover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '-2px' },
  },
  chevron: { display: 'inline-flex', flexShrink: 0, color: tokens.colorNeutralForeground3 },
  path: {
    minWidth: 0,
    flex: 1,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    direction: 'rtl',
    textAlign: 'left',
  },
  counts: { flexShrink: 0, fontSize: tokens.fontSizeBase200, whiteSpace: 'nowrap' },
  added: { color: tokens.colorPaletteGreenForeground1 },
  removed: { color: tokens.colorPaletteRedForeground1 },
  badge: {
    flexShrink: 0,
    minWidth: '20px',
    textAlign: 'center',
    padding: '0 4px',
    borderRadius: tokens.borderRadiusSmall,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase100,
    fontWeight: tokens.fontWeightSemibold,
  },
  badgeAdd: { color: tokens.colorPaletteGreenForeground1, backgroundColor: tokens.colorPaletteGreenBackground1 },
  badgeDel: { color: tokens.colorPaletteRedForeground1, backgroundColor: tokens.colorPaletteRedBackground1 },
  badgeMod: { color: tokens.colorPaletteDarkOrangeForeground1, backgroundColor: tokens.colorPaletteDarkOrangeBackground1 },
  badgeOther: { color: tokens.colorNeutralForeground2, backgroundColor: tokens.colorNeutralBackground3 },
  detail: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, margin: `${tokens.spacingVerticalXS} 0 ${tokens.spacingVerticalS} 24px` },
  editLabel: { color: tokens.colorNeutralForeground3 },
  headActions: { display: 'flex', gap: tokens.spacingHorizontalXS },
  gitHead: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
});

/* ── Copy ─────────────────────────────────────────────────────────────────── */

export function CopyIconButton({ text, label = 'Copy', className }: { text: string; label?: string; className?: string }) {
  const [done, setDone] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  return (
    <Tooltip content={done ? 'Copied' : label} relationship="label">
      <Button
        className={className}
        appearance="subtle"
        size="small"
        icon={done ? <PnxCheck16 className="pnx-pop" /> : <PnxCopy16 />}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(text);
            setDone(true);
            if (timer.current) clearTimeout(timer.current);
            timer.current = setTimeout(() => setDone(false), 1600);
          } catch {
            setDone(false);
          }
        }}
      />
    </Tooltip>
  );
}

/* ── Diff ─────────────────────────────────────────────────────────────────── */

export function countDiff(diff: string): { added: number; removed: number } {
  let added = 0;
  let removed = 0;
  for (const l of diff.split('\n')) {
    if (l.startsWith('+') && !l.startsWith('+++')) added++;
    else if (l.startsWith('-') && !l.startsWith('---')) removed++;
  }
  return { added, removed };
}

/* `onComment` turns each line into something to comment on, as in a review:
   the note goes to the composer with the line it is about. */
/* Keep or reject one hunk (tracker 9.4), on its @@ line. */
export type HunkActions = {
  kept: Set<number>;
  busy: number | null;
  onKeep: (hunk: number) => void;
  onReject: (hunk: number) => void;
};

/** Which hunk each shown line belongs to (-1 before the first @@). */
/** "@@ -57,7 +56,7 @@ function onKey" reads as "Line 56 · function onKey". */
export function hunkLabel(header: string): string {
  const m = header.match(/^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@\s*(.*)$/);
  if (!m) return header;
  const from = Number(m[1]);
  const count = m[2] === undefined ? 1 : Number(m[2]);
  const where = count > 1 ? `Lines ${from}–${from + count - 1}` : `Line ${from}`;
  return m[3] ? `${where} · ${m[3]}` : where;
}

export function hunkOfLines(lines: string[]): number[] {
  let h = -1;
  return lines.map((l) => (l.startsWith('@@') ? ++h : h));
}

/** After hunk `gone` is put back, the kept marks of the hunks after it move up one. */
export function shiftKept(kept: Set<number>, gone: number): Set<number> {
  return new Set([...kept].filter((k) => k !== gone).map((k) => (k > gone ? k - 1 : k)));
}

export function DiffView({
  text,
  tall = false,
  onComment,
  hunks,
}: {
  text: string;
  tall?: boolean;
  onComment?: (line: string, note: string) => void;
  hunks?: HunkActions;
}) {
  const s = useStyles();
  const [noting, setNoting] = useState<number | null>(null);
  const [note, setNote] = useState('');
  const lines = useMemo(
    () => text.replace(/\n$/, '').split('\n').filter((l) => !l.startsWith('---') && !l.startsWith('+++') && !l.startsWith('diff --git') && !l.startsWith('index ')),
    [text],
  );
  const hunkOf = useMemo(() => hunkOfLines(lines), [lines]);
  return (
    <div className={mergeClasses(s.preWrap, s.copyHost)}>
      <CopyIconButton className={s.copy} text={text} label="Copy diff" />
      <pre className={mergeClasses(s.pre, tall && s.preTall)} aria-label="Changes">
        {lines.map((l, i) => {
          const kind = l.startsWith('@@') ? 'hunk' : l[0] === '+' ? 'add' : l[0] === '-' ? 'del' : 'same';
          // A new file's only header ("@@ -0,0 +1,24 @@") says nothing a reader needs.
          if (kind === 'hunk' && !hunks && /^@@ -0,0 /.test(l)) return null;
          const body = kind === 'hunk' ? hunkLabel(l) : l.slice(1) || ' ';
          return (
            <div key={i}>
              <div
                className={mergeClasses(
                  s.line,
                  onComment && s.lineHost,
                  kind === 'add' && s.lineAdd,
                  kind === 'del' && s.lineDel,
                  kind === 'hunk' && s.lineHunk,
                  hunks?.kept.has(hunkOf[i]) && kind !== 'hunk' && s.lineKept,
                )}
              >
                {onComment && kind !== 'hunk' && (
                  <button
                    type="button"
                    className={mergeClasses('pnx-line-note', s.lineNote)}
                    aria-label="Comment on this line"
                    title="Comment on this line"
                    onClick={() => {
                      setNoting(i);
                      setNote('');
                    }}
                  >
                    <PnxComment16 style={{ width: 12, height: 12 }} />
                  </button>
                )}
                <span className={s.gutter}>{kind === 'add' ? '+' : kind === 'del' ? '−' : ''}</span>
                {body}
                {hunks && kind === 'hunk' && (
                  <span className={s.hunkActions}>
                    {hunks.kept.has(hunkOf[i]) ? (
                      <span className={mergeClasses('pnx-pop', s.keptMark)}>
                        <PnxCheck12 /> Kept
                      </span>
                    ) : (
                      <>
                        <Button
                          size="small"
                          appearance="subtle"
                          className={s.hunkButton}
                          icon={<PnxCheck12 />}
                          disabled={hunks.busy !== null}
                          onClick={() => hunks.onKeep(hunkOf[i])}
                          aria-label={`Keep change ${hunkOf[i] + 1}`}
                        >
                          Keep
                        </Button>
                        <Button
                          size="small"
                          appearance="subtle"
                          className={s.hunkButton}
                          icon={hunks.busy === hunkOf[i] ? <GooSpinner size="extra-tiny" /> : <PnxUndo16 />}
                          disabled={hunks.busy !== null}
                          onClick={() => hunks.onReject(hunkOf[i])}
                          aria-label={`Reject change ${hunkOf[i] + 1}: put it back as in the last commit`}
                        >
                          Reject
                        </Button>
                      </>
                    )}
                  </span>
                )}
              </div>
              {onComment && noting === i && (
                <form
                  className={s.noteForm}
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (note.trim()) onComment(`${kind === 'add' ? '+' : kind === 'del' ? '-' : ' '}${body}`, note.trim());
                    setNoting(null);
                  }}
                >
                  <Input
                    autoFocus
                    size="small"
                    style={{ flex: 1 }}
                    value={note}
                    placeholder="What should change here?"
                    onChange={(_, d) => setNote(d.value)}
                    onKeyDown={(e) => e.key === 'Escape' && setNoting(null)}
                  />
                  <Button size="small" appearance="primary" type="submit" disabled={!note.trim()}>
                    Add to message
                  </Button>
                </form>
              )}
            </div>
          );
        })}
      </pre>
    </div>
  );
}

/* A copy button for a block drawn elsewhere (command output). */
export function CopyCorner({ text, label, children }: { text: string; label: string; children: React.ReactNode }) {
  const s = useStyles();
  return (
    <div className={mergeClasses(s.preWrap, s.copyHost)}>
      <CopyIconButton className={s.copy} text={text} label={label} />
      {children}
    </div>
  );
}

/* ── What Primnox changed ─────────────────────────────────────────────────── */

export type FileChange = {
  path: string;
  added: number;
  removed: number;
  edits: { turn: number; verb: 'Edit' | 'Write'; diff: string }[];
};

/* Every file an edit or write step changed in this session, with the diffs in
   the order they were made. Failed or still-running steps changed nothing. */
export function sessionChanges(turns: CodeTurn[]): FileChange[] {
  const byPath = new Map<string, FileChange>();
  turns.forEach((t, ti) => {
    for (const it of t.items) {
      if (it.k !== 'tool' || (it.name !== 'code_edit' && it.name !== 'code_write')) continue;
      if (it.status !== 'success' || !it.diff) continue;
      const path = String(it.args?.path ?? it.path ?? '').replace(/\\/g, '/');
      if (!path) continue;
      const { added, removed } = countDiff(it.diff);
      const row = byPath.get(path) ?? { path, added: 0, removed: 0, edits: [] };
      row.added += added;
      row.removed += removed;
      row.edits.push({ turn: ti + 1, verb: it.name === 'code_write' ? 'Write' : 'Edit', diff: it.diff });
      byPath.set(path, row);
    }
  });
  return [...byPath.values()];
}

/* ── Git ──────────────────────────────────────────────────────────────────── */

/* The folder's git state, read on open and again after each turn settles. */
export function useGitStatus(sessionId: string, refreshKey: number) {
  const [status, setStatus] = useState<CodeGitStatus | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    api
      .codeGit(sessionId)
      .then((g) => live && setStatus(g))
      .catch((e) => live && setStatus({ repo: false, reason: codeError(e) }));
    return () => {
      live = false;
    };
  }, [sessionId, refreshKey, tick]);
  return { status, refresh: () => setTick((n) => n + 1) };
}

function StatusBadge({ status }: { status: string }) {
  const s = useStyles();
  const letter = { added: 'A', untracked: 'U', deleted: 'D', renamed: 'R', copied: 'C', conflict: '!', modified: 'M' }[status] ?? 'M';
  const tone =
    status === 'added' || status === 'untracked'
      ? s.badgeAdd
      : status === 'deleted' || status === 'conflict'
        ? s.badgeDel
        : status === 'modified'
          ? s.badgeMod
          : s.badgeOther;
  return (
    <Tooltip content={status} relationship="label">
      <span className={mergeClasses(s.badge, tone)}>{letter}</span>
    </Tooltip>
  );
}

export function GitFile({
  sessionId,
  file,
  selected,
  onToggle,
  onComment,
  onChanged,
}: {
  sessionId: string;
  file: { path: string; status: string };
  selected: Set<string>;
  onToggle: (p: string) => void;
  onComment?: (path: string, line: string, note: string) => void;
  /** The file's change is all gone: the list should look again. */
  onChanged?: () => void;
}) {
  const s = useStyles();
  const [open, setOpen] = useState(false);
  const [diff, setDiff] = useState<{ text: string; note?: string; hash?: string; untracked?: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [kept, setKept] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState<number | null>(null);
  const [hunkNote, setHunkNote] = useState<string | null>(null);
  const shown = (d: CodeFileDiff) =>
    d.binary
      ? { text: '', note: 'A binary file: there are no lines to show.' }
      : d.too_large
        ? { text: '', note: 'Too large to show here.' }
        : { text: d.diff, hash: d.hash, untracked: d.untracked, note: d.diff ? undefined : 'No line changes (only the file mode or a rename).' };
  useEffect(() => {
    if (!open || diff) return;
    api
      .codeGitDiff(sessionId, file.path)
      .then((d) => setDiff(shown(d)))
      .catch((e) => setError(codeError(e)));
  }, [open, diff, sessionId, file.path]);
  const reject = async (hunk: number) => {
    if (!diff?.hash) return;
    setBusy(hunk);
    setHunkNote(null);
    try {
      const d = await api.codeRevertHunk(sessionId, file.path, hunk, diff.hash);
      setKept((k) => shiftKept(k, hunk));
      if (!d.diff) {
        setDiff({ text: '', note: 'Every change in this file was put back.' });
        onChanged?.();
      } else setDiff(shown(d));
    } catch (e) {
      // Changed since it was shown (Primnox may still be editing): show the
      // file as it is now, marks cleared, and say why nothing was touched.
      if (e instanceof ApiError && e.status === 409) {
        setKept(new Set());
        api.codeGitDiff(sessionId, file.path).then((d) => setDiff(shown(d))).catch(() => undefined);
      }
      setHunkNote(codeError(e));
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className={s.file}>
      <div style={{ display: 'flex', alignItems: 'center' }}>
      <FileCheck path={file.path} selected={selected} onToggle={onToggle} />
      <button type="button" className={s.fileRow} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <span className={s.chevron}>{open ? <PnxChevronDown16 /> : <PnxChevronRight16 />}</span>
        <StatusBadge status={file.status} />
        <span className={s.path} title={file.path}>
          <SplitPath path={file.path} />
        </span>
      </button>
      </div>
      {open && (
        <div className={s.detail}>
          {error ? (
            <Caption1 className={s.removed}>{error}</Caption1>
          ) : !diff ? (
            <GooSpinner size="extra-tiny" label="Reading the change…" />
          ) : diff.text ? (
            <>
              {hunkNote && (
                <Caption1 role="status" className={s.removed}>
                  {hunkNote}
                </Caption1>
              )}
              <DiffView
                text={diff.text}
                tall
                onComment={onComment && ((line, note) => onComment(file.path, line, note))}
                hunks={
                  diff.hash && !diff.untracked
                    ? { kept, busy, onKeep: (h) => setKept((k) => new Set(k).add(h)), onReject: (h) => void reject(h) }
                    : undefined
                }
              />
            </>
          ) : (
            <Caption1 className={s.lead}>{diff.note}</Caption1>
          )}
        </div>
      )}
    </div>
  );
}

/* "This folder isn't a git repository." was a dead end: nothing in the pane
   could change it. Now it can start one, when that is the reason. */
function NotARepo({ reason, sessionId, onMade }: { reason?: string; sessionId: string; onMade: () => void }) {
  const s = useStyles();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canStart = !!reason && /isn't a git repository/i.test(reason);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalS }}>
      <Body1 className={s.lead}>
        {reason}
        {canStart && ' Start one to see what changed since the last commit, commit, and put files back.'}
      </Body1>
      {canStart && (
        <Button
          size="small"
          appearance="primary"
          icon={<PnxBranch16 />}
          disabled={busy}
          onClick={() => {
            setBusy(true);
            setError(null);
            api
              .codeGitInit(sessionId)
              .then(onMade, (e) => setError(codeError(e)))
              .finally(() => setBusy(false));
          }}
        >
          Start a git repository here
        </Button>
      )}
      {error && <Caption1 role="alert">{error}</Caption1>}
    </div>
  );
}

/* The folder dimmed and the file's name in full, as the changes card shows them:
   in one weight, twenty paths starting "src/components/" all looked alike. */
function SplitPath({ path }: { path: string }) {
  const cut = path.replace(/\\/g, '/').lastIndexOf('/');
  if (cut <= 0) return <>{path}</>;
  return (
    <>
      <span style={{ color: tokens.colorNeutralForeground3 }}>{path.slice(0, cut + 1)}</span>
      {path.slice(cut + 1)}
    </>
  );
}

function SessionFile({ change, onComment }: { change: FileChange; onComment?: (path: string, line: string, note: string) => void }) {
  const s = useStyles();
  const [open, setOpen] = useState(false);
  return (
    <div className={s.file}>
      <button type="button" className={s.fileRow} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <span className={s.chevron}>{open ? <PnxChevronDown16 /> : <PnxChevronRight16 />}</span>
        <span className={s.path} title={change.path}>
          <SplitPath path={change.path} />
        </span>
        <span className={s.counts}>
          <span className={s.added}>+{change.added}</span> <span className={s.removed}>−{change.removed}</span>
        </span>
      </button>
      {open && (
        <div className={s.detail}>
          {change.edits.map((e, i) => (
            <div key={i}>
              <Caption1 className={s.editLabel}>
                {e.verb} · request {e.turn}
              </Caption1>
              <DiffView text={e.diff} tall onComment={onComment && ((line, note) => onComment(change.path, line, note))} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export type ChangesTab = 'session' | 'git';

export function ChangesDrawer({
  open,
  onClose,
  tab,
  onTab,
  sessionId,
  turns,
  git,
  onRefreshGit,
  onComment,
}: {
  open: boolean;
  onClose: () => void;
  tab: ChangesTab;
  onTab: (t: ChangesTab) => void;
  sessionId: string;
  turns: CodeTurn[];
  git: CodeGitStatus | null;
  onRefreshGit: () => void;
  /** A review note on a diff line, for the composer. */
  onComment?: (path: string, line: string, note: string) => void;
}) {
  const s = useStyles();
  const changes = useMemo(() => sessionChanges(turns), [turns]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const toggle = (p: string) =>
    setSelected((cur) => {
      const next = new Set(cur);
      if (next.has(p)) next.delete(p);
      else next.add(p);
      return next;
    });
  /* A file that is no longer uncommitted is no longer selectable. */
  useEffect(() => {
    if (!git?.repo) return;
    const live = new Set(git.files.map((f) => f.path));
    setSelected((cur) => new Set([...cur].filter((p) => live.has(p))));
  }, [git]);
  const totals = changes.reduce((a, c) => ({ added: a.added + c.added, removed: a.removed + c.removed }), { added: 0, removed: 0 });
  return (
    <OverlayDrawer position="end" open={open} onOpenChange={(_, d) => !d.open && onClose()} className={s.drawer}>
      <DrawerHeader>
        <DrawerHeaderTitle
          action={
            <div className={s.headActions}>
              {tab === 'git' && (
                <Tooltip content="Read git again" relationship="label">
                  <Button appearance="subtle" icon={<PnxRefresh16 />} onClick={onRefreshGit} />
                </Tooltip>
              )}
              <Button appearance="subtle" aria-label="Close" icon={<PnxDismiss20 />} onClick={onClose} />
            </div>
          }
        >
          Changes
        </DrawerHeaderTitle>
        <TabList className={s.tabs} selectedValue={tab} onTabSelect={(_, d) => onTab(d.value as ChangesTab)} size="small">
          <Tab value="session">By Primnox{changes.length ? ` · ${changes.length}` : ''}</Tab>
          <Tab value="git">Uncommitted{git?.repo && git.files.length ? ` · ${git.files.length}` : ''}</Tab>
        </TabList>
      </DrawerHeader>
      <DrawerBody className={s.body}>
        {tab === 'session' ? (
          changes.length ? (
            <>
              <Caption1 className={s.lead}>
                {changes.length} {changes.length === 1 ? 'file' : 'files'} changed in this session ·{' '}
                <span className={s.added}>+{totals.added}</span> <span className={s.removed}>−{totals.removed}</span>
              </Caption1>
              <div className={mergeClasses('pnx-stagger', s.list)}>
                {changes.map((c) => (
                  <SessionFile key={c.path} change={c} onComment={onComment} />
                ))}
              </div>
            </>
          ) : (
            <Body1 className={s.lead}>Primnox hasn't changed any files in this session yet. Every edit it makes is listed here.</Body1>
          )
        ) : !git ? (
          <GooSpinner size="small" label="Reading git…" />
        ) : !git.repo ? (
          <NotARepo reason={git.reason} sessionId={sessionId} onMade={onRefreshGit} />
        ) : (
          <>
            <div className={s.gitHead}>
              <Caption1 className={s.lead}>
                <PnxBranch16 style={{ verticalAlign: 'middle' }} /> {git.branch ?? 'Detached HEAD'}
                {git.ahead ? ` · ${git.ahead} ahead` : ''}
                {git.behind ? ` · ${git.behind} behind` : ''}
              </Caption1>
            </div>
            <GitActions sessionId={sessionId} git={git} selected={selected} onDone={onRefreshGit} />
            {git.files.length ? (
              <div className={mergeClasses('pnx-stagger', s.list)}>
                {git.files.map((f) => (
                  <GitFile
                    key={`${f.code}${f.path}`}
                    sessionId={sessionId}
                    file={f}
                    selected={selected}
                    onToggle={toggle}
                    onComment={onComment}
                    onChanged={onRefreshGit}
                  />
                ))}
              </div>
            ) : (
              <Body1 className={s.lead}>Nothing uncommitted. The working tree matches the last commit.</Body1>
            )}
            {git.truncated && <Caption1 className={s.lead}>Showing the first {git.files.length} files.</Caption1>}
          </>
        )}
      </DrawerBody>
    </OverlayDrawer>
  );
}

/* How much this session changed, the way a diff says it: "+12 −3" in green
   and red, and how many files. Before any change it is just "Changes". */
export function ChangesButton({
  count,
  added = 0,
  removed = 0,
  onOpen,
  compact = false,
}: {
  count: number;
  added?: number;
  removed?: number;
  onOpen: () => void;
  compact?: boolean;
}) {
  const s = useStyles();
  const files = `${count} file${count === 1 ? '' : 's'}`;
  return (
    <Tooltip content={count ? `${files} changed in this session: +${added} −${removed} lines. Also shows what's uncommitted.` : "Files Primnox changed, and what's uncommitted"} relationship="description">
      <Button
        appearance="subtle"
        size="small"
        icon={<PnxDocumentEdit16 />}
        className={s.noShrink}
        onClick={onOpen}
        aria-label={count ? `Changes: ${files}, ${added} lines added, ${removed} removed` : 'Changes'}
      >
        {count && compact ? (
          // On a phone "+6216 −193" pushed More off the bar; the count of files is enough there.
          <span className={s.diffStat}>{count}</span>
        ) : count ? (
          <span key={`${added}-${removed}`} className={mergeClasses(s.diffStat, 'pnx-pop')}>
            <span className={s.added}>+{added}</span>
            <span className={s.removed}>−{removed}</span>
            {!compact && <span className={s.statFiles}>{files}</span>}
          </span>
        ) : compact ? null : (
          'Changes'
        )}
      </Button>
    </Tooltip>
  );
}

/* ── Open the folder elsewhere ────────────────────────────────────────────── */

export function FolderMenu({
  sessionId,
  folder,
  vscode,
  onError,
  children,
  onCheck,
}: {
  sessionId: string;
  folder: string;
  vscode: boolean;
  onError: (message: string | null) => void;
  children: React.ReactElement;
  /** Told when the project's check after changes is set or turned off. */
  onCheck?: (command: string | null) => void;
}) {
  const [checkOpen, setCheckOpen] = useState(false);
  const open = async (target: 'explorer' | 'vscode') => {
    onError(null);
    try {
      await api.openCodeFolder(sessionId, target);
    } catch (e) {
      onError(codeError(e));
    }
  };
  return (
    <>
      <Menu>
        <MenuTrigger disableButtonEnhancement>{children}</MenuTrigger>
        <MenuPopover>
          <MenuList>
            <MenuItem icon={<PnxFolderOpen16 />} onClick={() => void open('explorer')}>
              Open in File Explorer
            </MenuItem>
            {vscode && (
              <MenuItem icon={<PnxCode16 />} onClick={() => void open('vscode')}>
                Open in VS Code
              </MenuItem>
            )}
            <MenuItem
              icon={<PnxCopy16 />}
              onClick={() => {
                navigator.clipboard.writeText(folder).catch(() => onError("Couldn't copy the path."));
              }}
            >
              Copy path
            </MenuItem>
            <MenuItem icon={<PnxShield16 />} onClick={() => setCheckOpen(true)}>
              Check after changes…
            </MenuItem>
          </MenuList>
        </MenuPopover>
      </Menu>
      <CheckDialog sessionId={sessionId} open={checkOpen} onClose={() => setCheckOpen(false)} onSaved={onCheck} />
    </>
  );
}
