import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { keyHint } from '../shortcuts';
import {
  Body1,
  Body1Strong,
  Button,
  Caption1,
  Checkbox,
  DialogBody,
  DialogSurface,
  DrawerBody,
  DrawerHeader,
  DrawerHeaderTitle,
  Input,
  Menu,
  MenuDivider,
  MenuGroup,
  MenuGroupHeader,
  MenuItem,
  MenuItemRadio,
  MenuList,
  MenuPopover,
  MenuTrigger,
  OverlayDrawer,
  ProgressBar,
  Textarea,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from '../Dialog';
import { GooSpinner, PnxAdd16, PnxBranch16, PnxCheck16, PnxCheckCircleFilled16, PnxChevronDown12, PnxCircle16, PnxContrast16, PnxCopy16, PnxDelete16, PnxDismiss16, PnxDismiss20, PnxDocument16, PnxMention16, PnxOpen16, PnxRefresh16, PnxSearch20, PnxSend16, PnxUpload16 } from '@primnox/ui';
import { stamp } from '../stamp';
import { api, type CodeGitStatus } from '../../lib/crs';
import { codeError } from './errors';

/* Copying a path said nothing, so a second press was the only way to be sure. */
function CopyPath({ path }: { path: string | null | undefined }) {
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (!done) return;
    const t = window.setTimeout(() => setDone(false), 1500);
    return () => window.clearTimeout(t);
  }, [done]);
  return (
    <Tooltip content={done ? 'Copied' : 'Copy path'} relationship="label">
      <Button
        appearance="subtle"
        icon={done ? <PnxCheck16 /> : <PnxCopy16 />}
        onClick={() => path && navigator.clipboard.writeText(path).then(() => setDone(true), () => undefined)}
      />
    </Tooltip>
  );
}
import { CodeBlock } from '../CodeBlock';
import type { CodeTurn } from './codeFold';
import { ResizeHandle, usePaneWidth } from '../ResizeHandle';
import { isComposing } from '../../lib/keys';

const useStyles = makeStyles({
  /* ── Tasks ── */
  tasks: {
    width: '300px',
    flexShrink: 0,
    display: 'flex',
    flexDirection: 'column',
    minHeight: 0,
    // A card like the sidebar (.pnx-panel-card), not a slab against the window's edge.
    marginLeft: 0,
    marginRight: '8px',
  },
  /* Below the session's header, so its buttons stay reachable, and no taller than its list: the box under it is in use. */
  tasksOverlay: { position: 'absolute', top: '48px', right: 0, maxHeight: 'calc(100% - 260px)', maxWidth: 'calc(100% - 16px)', zIndex: 20, outline: `1px solid ${tokens.colorNeutralStroke1}` },
  paneHead: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    // The session bar's height less the card's margin, so a pane's title sits level with the session's.
    minHeight: '40px',
    padding: `0 ${tokens.spacingHorizontalS} 0 ${tokens.spacingHorizontalL}`,
    flexShrink: 0,
  },
  paneTitle: { flex: 1 },
  paneBody: { flex: 1, overflowY: 'auto', padding: `0 ${tokens.spacingHorizontalL} ${tokens.spacingVerticalL}`, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  muted: { color: tokens.colorNeutralForeground3 },
  taskList: { listStyle: 'none', margin: 0, padding: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  task: { display: 'flex', gap: tokens.spacingHorizontalS, alignItems: 'flex-start', lineHeight: tokens.lineHeightBase300 },
  taskIcon: { flexShrink: 0, marginTop: '2px', color: tokens.colorNeutralForeground3 },
  /* The strike draws across as a task finishes (a 1px line grown from the left). */
  taskText: {
    backgroundImage: 'linear-gradient(currentColor, currentColor)',
    backgroundRepeat: 'no-repeat',
    backgroundPosition: '0 55%',
    backgroundSize: '0% 1px',
    transitionProperty: 'background-size, color',
    transitionDuration: '420ms',
    transitionTimingFunction: 'var(--pnx-ease-out)',
    '@media (prefers-reduced-motion: reduce)': { transitionDuration: '0ms' },
  },
  taskDone: { color: tokens.colorNeutralForeground3, backgroundSize: '100% 1px' },
  taskDoneIcon: { color: tokens.colorPaletteGreenForeground1 },
  taskActive: { fontWeight: tokens.fontWeightSemibold },
  taskActiveIcon: { color: tokens.colorBrandForeground1 },

  /* ── Terminal ── */
  term: {
    flexShrink: 0,
    height: '280px',
    display: 'flex',
    flexDirection: 'column',
    // A card like the panels: it ran edge to edge between the words and the box, square.
    margin: '0 16px 4px',
    borderRadius: '16px',
    overflow: 'hidden',
    backgroundColor: 'var(--pnx-desk)',
  },
  termHead: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, minHeight: '36px', padding: `0 ${tokens.spacingHorizontalS} 0 ${tokens.spacingHorizontalL}` },
  termOut: {
    flex: 1,
    overflow: 'auto',
    margin: 0,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalL}`,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
    color: tokens.colorNeutralForeground2,
  },
  termEntry: { marginBottom: tokens.spacingVerticalM },
  termCmd: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground1 },
  termPrompt: { color: tokens.colorBrandForeground1, userSelect: 'none' },
  termText: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' },
  termMeta: { color: tokens.colorNeutralForeground3, fontFamily: tokens.fontFamilyBase },
  termBad: { color: tokens.colorPaletteRedForeground1 },
  termEntryActions: { marginLeft: 'auto', display: 'flex', gap: '2px' },
  termForm: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalL} ${tokens.spacingVerticalS}` },
  termInput: { flex: 1, minWidth: 0, fontFamily: tokens.fontFamilyMonospace },

  /* ── Quick open ── */
  quick: { width: 'min(640px, calc(100vw - 32px))', padding: 0, overflow: 'hidden' },
  quickBody: { display: 'flex', flexDirection: 'column', gap: 0, padding: 0 },
  quickInput: { margin: tokens.spacingHorizontalM },
  quickList: { maxHeight: '380px', overflowY: 'auto', padding: `0 ${tokens.spacingHorizontalS} ${tokens.spacingVerticalS}` },
  quickItem: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    width: '100%',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    border: 'none',
    borderRadius: tokens.borderRadiusMedium,
    background: 'transparent',
    color: tokens.colorNeutralForeground1,
    textAlign: 'left',
    cursor: 'pointer',
    minWidth: 0,
  },
  quickActive: { backgroundColor: tokens.colorSubtleBackgroundHover },
  quickName: { flexShrink: 0 },
  quickDir: { color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 },
  quickFoot: { padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalL}`, borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`, color: tokens.colorNeutralForeground3 },

  /* ── Preview ── */
  drawer: { width: 'min(760px, 100vw)' },
  previewPath: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase300, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', direction: 'rtl', textAlign: 'left' },
  headActions: { display: 'flex', gap: tokens.spacingHorizontalXS },

  /* ── Git actions ── */
  commit: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
  commitRow: { display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap', alignItems: 'center' },
  draftLine: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: tokens.spacingHorizontalS, marginTop: '-2px' },
  /* While the model writes: a lilac light runs along the box. */
  drafting: {
    backgroundImage: 'linear-gradient(100deg, transparent 30%, color-mix(in srgb, var(--pnx-main, #8e95e1) 14%, transparent) 50%, transparent 70%)',
    backgroundSize: '220% 100%',
    animationName: { from: { backgroundPosition: '120% 0' }, to: { backgroundPosition: '-120% 0' } },
    animationDuration: '1.6s',
    animationIterationCount: 'infinite',
    animationTimingFunction: 'ease-in-out',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  draftedBox: { boxShadow: 'inset 2px 0 0 var(--pnx-main, #8e95e1)' },
  ok: { color: tokens.colorPaletteGreenForeground1 },
  bad: { color: tokens.colorPaletteRedForeground1 },
  chip: {
    flexShrink: 1,
    minWidth: '56px',
    maxWidth: '200px',
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    whiteSpace: 'nowrap',
    flexWrap: 'nowrap',
  },
  chipText: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 },
  dirty: { color: tokens.colorPaletteDarkOrangeForeground1, fontFamily: tokens.fontFamilyBase, flexShrink: 0, whiteSpace: 'nowrap' },
});

/* ── The task list ───────────────────────────────────────────────────────── */

/** A step of the task list. `activeForm` is how it reads while it runs
 *  ("Running the tests"), when the model gave one. */
export type Task = { text: string; status: 'done' | 'active' | 'todo' | 'dropped'; activeForm?: string };
const MARKS: Record<string, Task['status']> = { x: 'done', '~': 'active', '>': 'active', '-': 'dropped', ' ': 'todo', '': 'todo' };

/** How far a list is. A step that turned out not to be needed counts as neither done nor left. */
export function tally(tasks: Task[]): { done: number; of: number; open: Task[] } {
  const wanted = tasks.filter((t) => t.status !== 'dropped');
  return { done: wanted.filter((t) => t.status === 'done').length, of: wanted.length, open: wanted.filter((t) => t.status !== 'done') };
}

/* The same reading as coding/tools.py::parse_steps. */
export function parseSteps(raw: unknown): Task[] {
  if (typeof raw === 'string') {
    return raw
      .split('\n')
      .map((l) => l.match(/^\s*(?:[-*]|\d+[.)])?\s*(?:\[([ xX~>-]?)\])?\s*(.+?)\s*$/))
      .filter((m): m is RegExpMatchArray => !!m && !!m[2])
      .map((m) => ({ text: m[2], status: MARKS[(m[1] ?? '').toLowerCase()] ?? 'todo' }));
  }
  if (Array.isArray(raw)) {
    return raw
      .map((it): Task | null =>
        typeof it === 'string'
          ? { text: it, status: 'todo' }
          : it && typeof it === 'object' && (it.text || it.step || it.content)
            ? {
                text: String(it.text ?? it.step ?? it.content),
                status: (({ completed: 'done', in_progress: 'active', cancelled: 'dropped' }) as Record<string, Task['status']>)[it.status] ?? (['done', 'active', 'dropped'].includes(it.status) ? it.status : 'todo'),
                ...(it.activeForm || it.active_form ? { activeForm: String(it.activeForm ?? it.active_form) } : {}),
              }
            : null,
      )
      .filter((t): t is Task => !!t);
  }
  return [];
}

/* A checklist written in a reply ("- [ ] step" lines), as plan mode asks for. */
export function checklistIn(text: string): Task[] {
  const lines = text.split('\n').filter((l) => /^\s*(?:[-*]|\d+[.)])\s*\[[ xX~>-]?\]\s+\S/.test(l));
  return lines.length >= 2 ? parseSteps(lines.join('\n')) : [];
}

/* The newest task list in the session: the last code_plan call, else the last
   checklist a reply wrote. */
export function latestTasks(turns: CodeTurn[]): { tasks: Task[]; turnId: string; kept?: boolean } | null {
  for (let t = turns.length - 1; t >= 0; t--) {
    const items = turns[t].items;
    for (let i = items.length - 1; i >= 0; i--) {
      const it = items[i];
      if (it.k === 'tool' && it.name === 'code_plan' && it.status !== 'error') {
        const tasks = parseSteps(it.args?.steps);
        if (tasks.length) return { tasks, turnId: turns[t].id, kept: it.kept };
      }
      if (it.k === 'text') {
        const tasks = checklistIn(it.text);
        if (tasks.length) return { tasks, turnId: turns[t].id };
      }
    }
  }
  return null;
}

export function TaskIcon({ status, className }: { status: Task['status']; className?: string }) {
  const s = useStyles();
  // Named, so a task's state is heard and not only seen; every task read the same before.
  if (status === 'done') return <PnxCheckCircleFilled16 aria-label="Done:" className={mergeClasses(s.taskIcon, s.taskDoneIcon, className)} />;
  if (status === 'active') return <PnxContrast16 aria-label="Working on:" className={mergeClasses(s.taskIcon, s.taskActiveIcon, className)} />;
  if (status === 'dropped') return <PnxDismiss16 aria-label="Not needed:" className={mergeClasses(s.taskIcon, className)} />;
  return <PnxCircle16 aria-label="To do:" className={mergeClasses(s.taskIcon, className)} />;
}

/** `animate`: a list that changes as you watch (the live one), where a
 *  finished task's check pops in. Elsewhere it is still. */
export function TaskList({ tasks, animate = false }: { tasks: Task[]; animate?: boolean }) {
  const s = useStyles();
  return (
    <ol className={s.taskList}>
      {tasks.map((t, i) => (
        <li key={i} className={s.task}>
          <TaskIcon key={animate ? t.status : undefined} status={t.status} className={animate && t.status !== 'todo' ? 'pnx-pop' : undefined} />
          <Body1 className={mergeClasses(s.taskText, (t.status === 'done' || t.status === 'dropped') && s.taskDone, t.status === 'active' && s.taskActive)}>{t.text}</Body1>
        </li>
      ))}
    </ol>
  );
}

export function TasksPane({ turns, overlay, onClose }: { turns: CodeTurn[]; overlay: boolean; onClose: () => void }) {
  const s = useStyles();
  const found = latestTasks(turns);
  const { done, of } = tally(found?.tasks ?? []);
  const pane = usePaneWidth('code.tasks', 300, 240, 560);
  return (
    <aside
      className={mergeClasses('pnx-panel-card', s.tasks, overlay && s.tasksOverlay)}
      style={overlay ? undefined : { width: pane.width, maxWidth: '50%', position: 'relative' }}
      aria-label="Tasks"
    >
      {!overlay && <ResizeHandle pane={pane} edge="left" label="Resize tasks" />}
      <div className={s.paneHead}>
        <Body1Strong className={s.paneTitle}>Tasks</Body1Strong>
        <Button appearance="subtle" aria-label="Close tasks" icon={<PnxDismiss20 />} onClick={onClose} />
      </div>
      <div className={s.paneBody}>
        {found ? (
          <>
            <Caption1 className={s.muted}>
              {done} of {of} done
            </Caption1>
            <ProgressBar value={of ? done / of : 0} thickness="medium" aria-label={`${done} of ${of} tasks done`} />
            <TaskList tasks={found.tasks} />
          </>
        ) : (
          <Body1 className={s.muted}>
            When Primnox works through something with several steps, its task list shows here and updates as each step
            finishes. Plan mode writes one before anything changes.
          </Body1>
        )}
      </div>
    </aside>
  );
}

/* ── The terminal ───────────────────────────────────────────────────────── */

export type TermEntry = { id: number; command: string; output?: string; exit?: number | null; secs?: number; timedOut?: boolean; error?: string };

export function TerminalPane({
  sessionId,
  folder,
  entries,
  setEntries,
  onClose,
  onSendToChat,
}: {
  sessionId: string;
  folder: string;
  entries: TermEntry[];
  setEntries: React.Dispatch<React.SetStateAction<TermEntry[]>>;
  onClose: () => void;
  onSendToChat: (text: string) => void;
}) {
  const s = useStyles();
  const [cmd, setCmd] = useState('');
  const [back, setBack] = useState(-1);
  const out = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const running = entries.some((e) => e.output == null && !e.error);

  useLayoutEffect(() => {
    if (out.current) out.current.scrollTop = out.current.scrollHeight;
  }, [entries]);
  useEffect(() => {
    input.current?.focus();
  }, []);

  const run = async () => {
    const command = cmd.trim();
    if (!command || running) return;
    if (command === 'clear' || command === 'cls') {
      setEntries([]);
      setCmd('');
      return;
    }
    const id = Date.now();
    setEntries((list) => [...list, { id, command }]);
    setCmd('');
    setBack(-1);
    try {
      const r = await api.codeTerminal(sessionId, command);
      setEntries((list) => list.map((e) => (e.id === id ? { ...e, output: r.output, exit: r.exit_code, secs: r.secs, timedOut: r.timed_out } : e)));
    } catch (e) {
      setEntries((list) => list.map((x) => (x.id === id ? { ...x, error: codeError(e) } : x)));
    }
  };

  const history = entries.map((e) => e.command);
  return (
    <section className={s.term} aria-label="Terminal">
      <div className={s.termHead}>
        <Body1Strong>Terminal</Body1Strong>
        <Caption1 className={s.muted} style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          PowerShell · {folder}
        </Caption1>
        <Tooltip content="Clear" relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxDelete16 />} onClick={() => setEntries([])} disabled={!entries.length} />
        </Tooltip>
        <Tooltip content={`Close (${keyHint(['Ctrl', '`'])})`} relationship="label">
          <Button appearance="subtle" size="small" icon={<PnxDismiss20 />} onClick={onClose} />
        </Tooltip>
      </div>
      <div className={s.termOut} ref={out}>
        {!entries.length && (
          <span className={s.termMeta}>Commands you run here run in the project folder, as you. Primnox sees them only if you send the output to it.</span>
        )}
        {entries.map((e) => (
          <div key={e.id} className={s.termEntry}>
            <div className={s.termCmd}>
              <span className={s.termPrompt}>&gt;</span>
              <span className={s.termText}>{e.command}</span>
              <span className={s.termEntryActions}>
                {e.output != null && (
                  <Tooltip content="Send this to Primnox" relationship="label">
                    <Button
                      appearance="subtle"
                      size="small"
                      icon={<PnxSend16 />}
                      onClick={() => onSendToChat(`I ran \`${e.command}\` (exit ${e.exit ?? '?'}):\n\n\`\`\`\n${(e.output || '(no output)').trim().slice(-6000)}\n\`\`\`\n\n`)}
                    />
                  </Tooltip>
                )}
              </span>
            </div>
            {e.error ? (
              <div className={mergeClasses(s.termText, s.termBad)}>{e.error}</div>
            ) : e.output == null ? (
              <GooSpinner size="extra-tiny" label="Running…" />
            ) : (
              <>
                {e.output && <div className={s.termText}>{e.output.replace(/\n$/, '')}</div>}
                <div className={mergeClasses(s.termMeta, e.exit ? s.termBad : undefined)}>
                  {e.timedOut ? 'Stopped after 2 minutes' : `exit ${e.exit}`} · {e.secs}s
                </div>
              </>
            )}
          </div>
        ))}
      </div>
      <form
        className={s.termForm}
        onSubmit={(e) => {
          e.preventDefault();
          void run();
        }}
      >
        <span className={s.termPrompt}>&gt;</span>
        <Input
          ref={input}
          className={s.termInput}
          appearance="underline"
          value={cmd}
          disabled={running}
          placeholder={running ? 'Running…' : 'Type a command, e.g. git log --oneline -5'}
          aria-label="Command"
          onChange={(_, d) => setCmd(d.value)}
          onKeyDown={(e) => {
            if (e.key === 'ArrowUp' && history.length) {
              e.preventDefault();
              const i = back < 0 ? history.length - 1 : Math.max(0, back - 1);
              setBack(i);
              setCmd(history[i]);
            } else if (e.key === 'ArrowDown' && back >= 0) {
              e.preventDefault();
              const i = back + 1;
              if (i >= history.length) {
                setBack(-1);
                setCmd('');
              } else {
                setBack(i);
                setCmd(history[i]);
              }
            }
          }}
        />
      </form>
    </section>
  );
}

/* ── Quick open and the file preview ────────────────────────────────────── */

export function QuickOpen({ sessionId, open, onClose, onPick }: { sessionId: string; open: boolean; onClose: () => void; onPick: (path: string) => void }) {
  const s = useStyles();
  const [q, setQ] = useState('');
  const [files, setFiles] = useState<string[]>([]);
  const [active, setActive] = useState(0);
  const [loading, setLoading] = useState(false);
  // A listing that failed read "No files match."; it says it could not look.
  const [failed, setFailed] = useState<string | null>(null);
  const list = useRef<HTMLDivElement>(null);
  /* Opened from the keyboard there is no button for focus to go back to, so it
     fell to the page: the Changes pane under it then no longer heard Escape. */
  const before = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (open) {
      before.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      return;
    }
    const back = before.current;
    before.current = null;
    if (back?.isConnected) window.setTimeout(() => back.focus(), 0);
  }, [open]);
  // Arrowing past the list's edge moved the highlight out of sight.
  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  }, [active, files]);
  useEffect(() => {
    if (!open) return undefined;
    let live = true;
    setLoading(true);
    const t = window.setTimeout(() => {
      api
        .codeFiles(sessionId, q, 40)
        .then((r) => live && (setFiles(r.files), setActive(0), setFailed(null)))
        .catch((e) => live && (setFiles([]), setFailed(codeError(e))))
        .finally(() => live && setLoading(false));
    }, 60);
    return () => {
      live = false;
      window.clearTimeout(t);
    };
  }, [open, q, sessionId]);
  useEffect(() => {
    if (open) setQ('');
  }, [open]);
  const choose = (f: string | undefined) => {
    if (!f) return;
    // The file opens in a drawer, and the focus is its: sent back to the box behind it, Escape didn't close the file.
    before.current = null;
    onPick(f);
    onClose();
  };
  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className={s.quick} aria-label="Find a file">
        <DialogBody className={s.quickBody}>
          <Input
            className={s.quickInput}
            autoFocus
            size="large"
            contentBefore={<PnxSearch20 />}
            placeholder="Find a file by name"
            role="combobox"
            aria-expanded
            aria-controls="pnx-quick-files"
            aria-activedescendant={files[active] ? `pnx-quick-${active}` : undefined}
            value={q}
            onChange={(_, d) => setQ(d.value)}
            onKeyDown={(e) => {
              if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault();
                const n = files.length || 1;
                setActive((a) => (a + (e.key === 'ArrowDown' ? 1 : n - 1)) % n);
              } else if (e.key === 'Enter' && !isComposing(e)) {
                e.preventDefault();
                choose(files[active]);
              }
            }}
          />
          <div className={s.quickList} role="listbox" aria-label="Files" id="pnx-quick-files" ref={list}>
            {files.map((f, i) => {
              const cut = f.lastIndexOf('/');
              return (
                <button
                  key={f}
                  id={`pnx-quick-${i}`}
                  tabIndex={-1}
                  type="button"
                  role="option"
                  aria-selected={i === active}
                  className={mergeClasses(s.quickItem, i === active && s.quickActive)}
                  onMouseEnter={() => setActive(i)}
                  onClick={() => choose(f)}
                >
                  <PnxDocument16 style={{ flexShrink: 0 }} />
                  <Body1 className={s.quickName}>{f.slice(cut + 1)}</Body1>
                  <span className={s.quickDir}>{cut > 0 ? f.slice(0, cut) : ''}</span>
                </button>
              );
            })}
            {!files.length && !loading && (
              <Body1 className={s.muted} style={{ display: 'block', padding: tokens.spacingHorizontalM }}>
                {failed ? `Could not list the files. ${failed}` : q.trim() ? `No file name has “${q.trim()}” in it.` : 'This folder has no files yet.'}
              </Body1>
            )}
          </div>
          <Caption1 className={s.quickFoot}>↑↓ to move · Enter to preview · Esc to close</Caption1>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

const EXT_LANG: Record<string, string> = {
  ts: 'typescript', tsx: 'tsx', js: 'javascript', jsx: 'jsx', py: 'python', rs: 'rust', go: 'go', java: 'java',
  json: 'json', md: 'markdown', css: 'css', html: 'markup', xml: 'markup', yml: 'yaml', yaml: 'yaml', sh: 'bash',
  ps1: 'powershell', sql: 'sql', c: 'c', h: 'c', cpp: 'cpp', cs: 'csharp', rb: 'ruby', toml: 'toml',
};

export function FilePreview({
  sessionId,
  path,
  onClose,
  onMention,
  onOpenInEditor,
  editorLabel = 'Open in VS Code',
}: {
  sessionId: string;
  path: string | null;
  onClose: () => void;
  onMention: (path: string) => void;
  onOpenInEditor?: (path: string) => void;
  editorLabel?: string;
}) {
  const s = useStyles();
  const [file, setFile] = useState<{ text: string; note?: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setFile(null);
    setError(null);
    if (!path) return;
    api
      .codeFile(sessionId, path)
      .then((f) =>
        setFile(f.binary ? { text: '', note: 'A binary file: nothing to show as text.' } : f.too_large ? { text: '', note: 'Too large to preview here.' } : { text: f.text }),
      )
      .catch((e) => setError(codeError(e)));
  }, [sessionId, path]);
  const ext = (path ?? '').split('.').pop()?.toLowerCase() ?? '';
  return (
    <OverlayDrawer position="end" open={!!path} onOpenChange={(_, d) => !d.open && onClose()} className={s.drawer}>
      <DrawerHeader>
        <DrawerHeaderTitle
          action={
            <div className={s.headActions}>
              {onOpenInEditor && (
                <Tooltip content={editorLabel} relationship="label">
                  <Button appearance="subtle" icon={<PnxOpen16 />} onClick={() => path && onOpenInEditor(path)} />
                </Tooltip>
              )}
              <Tooltip content="Mention in your message" relationship="label">
                <Button appearance="subtle" icon={<PnxMention16 />} onClick={() => path && onMention(path)} />
              </Tooltip>
              <CopyPath path={path} />
              <Button appearance="subtle" aria-label="Close" icon={<PnxDismiss20 />} onClick={onClose} />
            </div>
          }
        >
          <span className={s.previewPath} title={path ?? ''}>
            {path}
          </span>
        </DrawerHeaderTitle>
      </DrawerHeader>
      <DrawerBody>
        {error ? (
          <Body1 className={s.bad}>{error}</Body1>
        ) : !file ? (
          <GooSpinner size="small" label="Opening the file…" />
        ) : file.note ? (
          <Body1 className={s.muted}>{file.note}</Body1>
        ) : (
          <CodeBlock language={EXT_LANG[ext] ?? ext ?? 'text'} code={file.text.replace(/\n$/, '')} />
        )}
      </DrawerBody>
    </OverlayDrawer>
  );
}

/* ── Git: the branch menu and commit / push / pull request ──────────────── */

export function BranchMenu({
  sessionId,
  status,
  onChanged,
  onOpenChanges,
  onError,
}: {
  sessionId: string;
  status: CodeGitStatus | null;
  onChanged: () => void;
  onOpenChanges: () => void;
  onError: (m: string | null) => void;
}) {
  const s = useStyles();
  const [list, setList] = useState<string[] | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState('');
  if (!status || !status.repo) return null;
  const n = status.files.length;
  const sync = [status.ahead ? `${status.ahead} ahead` : '', status.behind ? `${status.behind} behind` : ''].filter(Boolean).join(', ');
  const switchTo = async (branch: string, create = false) => {
    onError(null);
    try {
      await api.codeCheckout(sessionId, branch, create);
      onChanged();
    } catch (e) {
      onError(codeError(e));
    }
  };
  return (
    <>
      <Menu
        onOpenChange={(_, d) => {
          if (d.open) api.codeBranches(sessionId).then((r) => setList(r.branches)).catch(() => setList([]));
        }}
        checkedValues={{ branch: status.branch ? [status.branch] : [] }}
      >
        <MenuTrigger disableButtonEnhancement>
          <Tooltip
            content={`${status.branch ? `On ${status.branch}` : 'Detached HEAD'}${sync ? ` (${sync})` : ''} · ${n ? `${n} uncommitted ${n === 1 ? 'file' : 'files'}` : 'nothing uncommitted'}`}
            relationship="description"
          >
            <Button appearance="subtle" size="small" icon={<PnxBranch16 />} className={s.chip}>
              <span className={s.chipText}>{status.branch ?? 'detached'}</span>
              {n > 0 && <span className={s.dirty}>&nbsp;· {n}</span>}
              <PnxChevronDown12 />
            </Button>
          </Tooltip>
        </MenuTrigger>
        <MenuPopover>
          <MenuList>
            <MenuItem icon={<PnxUpload16 />} onClick={onOpenChanges}>
              Commit, push or open a PR…
            </MenuItem>
            <MenuItem icon={<PnxAdd16 />} onClick={() => setCreating(true)}>
              New branch…
            </MenuItem>
            {status.branch && (
              <MenuItem icon={<PnxCopy16 />} onClick={() => void navigator.clipboard.writeText(status.branch ?? '').catch(() => undefined)}>
                Copy branch name
              </MenuItem>
            )}
            <MenuDivider />
            <MenuGroup>
              <MenuGroupHeader>Switch branch</MenuGroupHeader>
              {list == null ? (
                <MenuItem disabled>Reading branches…</MenuItem>
              ) : (
                list.slice(0, 15).map((b) => (
                  <MenuItemRadio key={b} name="branch" value={b} onClick={() => b !== status.branch && void switchTo(b)}>
                    {b}
                  </MenuItemRadio>
                ))
              )}
            </MenuGroup>
          </MenuList>
        </MenuPopover>
      </Menu>
      <Dialog open={creating} onOpenChange={(_, d) => setCreating(d.open)}>
        <DialogSurface style={{ maxWidth: 420 }}>
          <DialogBody style={{ display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM }}>
            <Body1Strong>New branch from {status.branch ?? 'HEAD'}</Body1Strong>
            <form
              style={{ display: 'flex', gap: tokens.spacingHorizontalS }}
              onSubmit={(e) => {
                e.preventDefault();
                if (!name.trim()) return;
                setCreating(false);
                void switchTo(name.trim(), true);
                setName('');
              }}
            >
              <Input autoFocus style={{ flex: 1 }} value={name} placeholder="feature/my-change" onChange={(_, d) => setName(d.value)} aria-label="Branch name" />
              <Button type="submit" appearance="primary" disabled={!name.trim()}>
                Create
              </Button>
            </form>
            <Caption1 className={s.muted}>Uncommitted changes come with you to the new branch.</Caption1>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </>
  );
}

export function GitActions({
  sessionId,
  git,
  selected,
  onDone,
}: {
  sessionId: string;
  git: Extract<CodeGitStatus, { repo: true }>;
  /** Files ticked in the list; none ticked means all of them. */
  selected: Set<string>;
  onDone: () => void;
}) {
  const s = useStyles();
  const [message, setMessage] = useState('');
  /* The message the model drafted (coding/commit_message.py). While the box
     still holds it untouched, it is redrafted when the ticked files change;
     once the person edits it, it is theirs and is never replaced. */
  const [drafted, setDrafted] = useState<string | null>(null);
  const [drafting, setDrafting] = useState(false);
  const [draftNote, setDraftNote] = useState<string | null>(null);
  const [draftTick, setDraftTick] = useState(0);
  const untouched = message === '' || message === drafted;
  const draftKey = `${git.files.map((f) => f.path + f.code).join('|')}::${[...selected].sort().join('|')}`;
  useEffect(() => {
    if (!git.files.length || !untouched) return;
    let live = true;
    const timer = window.setTimeout(() => {
      setDrafting(true);
      setDraftNote(null);
      api
        .codeDraftMessage(sessionId, selected.size ? [...selected] : undefined)
        .then((r) => {
          if (!live) return;
          if (r.message) {
            setDrafted(r.message);
            setMessage((m) => (m === '' || m === drafted ? r.message : m));
          } else setDraftNote(r.reason ?? 'no message');
        })
        .catch(() => live && setDraftNote(null))
        .finally(() => live && setDrafting(false));
    }, 350);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId, draftKey, draftTick]);
  const [busy, setBusy] = useState<'commit' | 'push' | 'pr' | null>(null);
  const [result, setResult] = useState<{ ok: boolean; text: string; url?: string } | null>(null);
  const [gh, setGh] = useState(false);
  const [prOpen, setPrOpen] = useState(false);
  const [prTitle, setPrTitle] = useState('');
  const [prBody, setPrBody] = useState('');
  useEffect(() => {
    // The last session's answer could land after this one's and decide whether
    // the pull-request button shows here.
    let live = true;
    api.codeBranches(sessionId).then((r) => live && setGh(r.gh)).catch(() => live && setGh(false));
    return () => {
      live = false;
    };
  }, [sessionId]);

  /* The PR form fills itself (coding/pr_message.py) when it opens, from the
     commits the branch adds. Same rule as the commit box: a draft is only
     ever put into fields the person hasn't written in. */
  const [prDrafted, setPrDrafted] = useState<{ title: string; body: string; base: string } | null>(null);
  const prDraftedRef = useRef(prDrafted);
  prDraftedRef.current = prDrafted;
  const [prDrafting, setPrDrafting] = useState(false);
  const [prNote, setPrNote] = useState<{ text: string; detail?: string; retry: boolean } | null>(null);
  const [prTick, setPrTick] = useState(0);
  const prUntouched = (prTitle === '' && prBody === '') || (!!prDrafted && prTitle === prDrafted.title && prBody === prDrafted.body);
  useEffect(() => {
    if (!prOpen || !prUntouched) return;
    let live = true;
    setPrDrafting(true);
    setPrNote(null);
    api
      .codeDraftPr(sessionId)
      .then((r) => {
        if (!live) return;
        if (!r.title) {
          setPrNote({ text: "Couldn't draft it: the model didn't answer. Write one, or try again.", detail: r.reason, retry: true });
          return;
        }
        const was = prDraftedRef.current;
        const mine = (v: string, old: string | undefined) => v === '' || v === old;
        setPrTitle((t) => (mine(t, was?.title) ? r.title : t));
        setPrBody((b) => (mine(b, was?.body) ? r.body : b));
        setPrDrafted(r);
      })
      .catch((e) => live && setPrNote({ text: codeError(e), retry: false }))
      .finally(() => live && setPrDrafting(false));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prOpen, prTick, sessionId, git.branch, git.ahead]);
  const prIsDraft = !!prDrafted && prTitle === prDrafted.title && prBody === prDrafted.body;

  const act = async (kind: 'commit' | 'push' | 'pr') => {
    setBusy(kind);
    setResult(null);
    try {
      if (kind === 'commit') {
        const r = await api.codeCommit(sessionId, message, selected.size ? [...selected] : undefined);
        setMessage('');
        setDrafted(null);
        setResult({ ok: true, text: `Committed ${r.sha}.` });
        stamp('Committed');
      } else if (kind === 'push') {
        const r = await api.codePush(sessionId);
        setResult({ ok: true, text: `Pushed ${r.branch}.` });
        stamp('Pushed');
      } else {
        const r = await api.codePr(sessionId, prTitle, prBody);
        setPrOpen(false);
        setPrTitle('');
        setPrBody('');
        setPrDrafted(null);
        setResult({ ok: true, text: 'Pull request opened.', url: r.url });
        stamp('Sent');
      }
      onDone();
    } catch (e) {
      setResult({ ok: false, text: codeError(e) });
    } finally {
      setBusy(null);
    }
  };

  const count = selected.size || git.files.length;
  return (
    <div className={s.commit}>
      {git.files.length > 0 && (
        <>
          <Textarea
            value={message}
            onChange={(_, d) => setMessage(d.value)}
            placeholder={drafting ? 'Drafting a message from the diff…' : 'Commit message'}
            aria-label="Commit message"
            aria-busy={drafting}
            resize="vertical"
            rows={message.includes('\n') ? 4 : 2}
            className={mergeClasses(drafting && s.drafting, message && message === drafted && s.draftedBox)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && message.trim()) {
                e.preventDefault();
                void act('commit');
              }
            }}
          />
          {(message && message === drafted) || draftNote ? (
            <div className={mergeClasses('pnx-pop', s.draftLine)}>
              <Caption1 className={s.muted} title={message && message === drafted ? undefined : draftNote ?? undefined}>
                {message && message === drafted
                  ? 'Drafted from the diff. Edit it, or commit as it is.'
                  : "Couldn't draft a message: the model didn't answer. Write one, or try again."}
              </Caption1>
              <Button
                appearance="subtle"
                size="small"
                disabled={drafting}
                icon={drafting ? <GooSpinner size="extra-tiny" /> : <PnxRefresh16 />}
                onClick={() => {
                  setMessage('');
                  setDrafted(null);
                  setDraftTick((n) => n + 1);
                }}
              >
                {message === drafted ? 'Redraft' : 'Try again'}
              </Button>
            </div>
          ) : null}
        </>
      )}
      <div className={s.commitRow}>
        {git.files.length > 0 && (
          <Button appearance="primary" icon={busy === 'commit' ? <GooSpinner size="tiny" /> : <PnxCheck16 />} disabled={!message.trim() || busy !== null} onClick={() => void act('commit')}>
            Commit {selected.size ? `${count} ${count === 1 ? 'file' : 'files'}` : 'all'}
          </Button>
        )}
        <Button icon={busy === 'push' ? <GooSpinner size="tiny" /> : <PnxUpload16 />} disabled={busy !== null || !git.branch} onClick={() => void act('push')}>
          Push{git.ahead ? ` ${git.ahead}` : ''}
        </Button>
        {gh && (
          <Button icon={<PnxOpen16 />} disabled={busy !== null || !git.branch} onClick={() => setPrOpen((o) => !o)}>
            Open a pull request
          </Button>
        )}
      </div>
      {prOpen && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS }}>
          <Input
            value={prTitle}
            onChange={(_, d) => setPrTitle(d.value)}
            placeholder={prDrafting ? 'Drafting from the branch…' : 'Pull request title'}
            aria-label="Pull request title"
            aria-busy={prDrafting}
            className={mergeClasses(prDrafting && s.drafting, prIsDraft && s.draftedBox)}
          />
          <Textarea
            value={prBody}
            onChange={(_, d) => setPrBody(d.value)}
            placeholder={prDrafting ? '' : 'What it changes and why (optional)'}
            aria-label="Pull request description"
            aria-busy={prDrafting}
            resize="vertical"
            rows={prBody.split('\n').length > 3 ? 7 : 3}
            className={mergeClasses(prDrafting && s.drafting, prIsDraft && s.draftedBox)}
          />
          {(prIsDraft || prNote) && !prDrafting && (
            <div className={mergeClasses('pnx-pop', s.draftLine)}>
              <Caption1 className={s.muted} title={prNote?.detail}>
                {prIsDraft ? `Drafted from the commits ${git.branch ?? 'this branch'} adds to ${prDrafted!.base.replace(/^origin\//, '')}. Edit it, or open it as it is.` : prNote!.text}
              </Caption1>
              {(prIsDraft || prNote?.retry) && (
                <Button
                  appearance="subtle"
                  size="small"
                  icon={<PnxRefresh16 />}
                  onClick={() => {
                    setPrTitle('');
                    setPrBody('');
                    setPrDrafted(null);
                    setPrTick((n) => n + 1);
                  }}
                >
                  {prIsDraft ? 'Redraft' : 'Try again'}
                </Button>
              )}
            </div>
          )}
          <div className={s.commitRow}>
            <Button appearance="primary" disabled={!prTitle.trim() || busy !== null} icon={busy === 'pr' ? <GooSpinner size="tiny" /> : undefined} onClick={() => void act('pr')}>
              Open it
            </Button>
            <Caption1 className={s.muted}>Push the branch first. Uses the GitHub CLI signed in on this PC.</Caption1>
          </div>
        </div>
      )}
      {result && (
        <Caption1 className={result.ok ? s.ok : s.bad} role="status">
          {result.text}{' '}
          {result.url && (
            <a href={result.url} target="_blank" rel="noreferrer">
              {result.url}
            </a>
          )}
        </Caption1>
      )}
    </div>
  );
}

export function FileCheck({ path, selected, onToggle }: { path: string; selected: Set<string>; onToggle: (p: string) => void }) {
  return <Checkbox size="medium" checked={selected.has(path)} onChange={() => onToggle(path)} aria-label={`Include ${path} in the commit`} />;
}
