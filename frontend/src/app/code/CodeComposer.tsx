import { wantsRecall } from '../promptRecall';
import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Button,
  Caption1,
  Menu,
  MenuItemRadio,
  MenuList,
  MenuPopover,
  MenuTrigger,
  Textarea,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner, PnxArrowUp20, PnxAttach20, PnxChevronDown12, PnxDismiss12, PnxDocument16, PnxDocumentEdit16, PnxMemory16, PnxPlay16, PnxShieldKey16, PnxStopFilled20, PnxTaskList16 } from '@primnox/ui';
import { api, type CodeEffort, type CodeMode } from '../../lib/crs';
import { useAutoGrow } from '../../lib/useAutoGrow';
import { useElementWidth } from '../useWidth';
import { expandCommand } from './customCommands';
import { codeError } from './errors';

/* The Code tab's composer: the message, what is attached to it, the session's
 * mode, and the two pickers Claude Code has where you type — "@" for a file in
 * the folder and "/" for a command. Used on the start screen (no session yet,
 * so no "@") and in a session. */

export const MODES: { value: CodeMode; label: string; short: string; hint: string; icon: JSX.Element }[] = [
  {
    value: 'ask',
    label: 'Ask before edits',
    short: 'Asks first',
    hint: 'Every change to a file is shown and approved first.',
    icon: <PnxShieldKey16 />,
  },
  {
    value: 'edits',
    label: 'Edit automatically',
    short: 'Edits by itself',
    hint: 'Edits apply straight away. Commands still ask.',
    icon: <PnxDocumentEdit16 />,
  },
  {
    value: 'auto',
    label: 'Auto',
    short: 'Works by itself',
    hint: 'Edits and commands both go ahead. It still asks before deleting, publishing, downloading or leaving the project folder.',
    icon: <PnxPlay16 />,
  },
  {
    value: 'plan',
    label: 'Plan mode',
    short: 'Only plans',
    hint: 'Read only. Primnox looks around and proposes a plan for you to approve before anything changes.',
    icon: <PnxTaskList16 />,
  },
];

export const nextMode = (m: CodeMode): CodeMode => MODES[(MODES.findIndex((x) => x.value === m) + 1) % MODES.length].value;

/* What "/" offers. A `prompt` command sends that text (plus whatever follows
   the command); an `action` command is the parent's to carry out. */
export type SlashCommand = {
  name: string;
  hint: string;
  prompt?: string;
  mode?: CodeMode;
  action?: string;
  /** An action that takes what follows the command (e.g. /loop 10m …). */
  takesArgs?: boolean;
  /** Another name it answers to, as in Claude Code. */
  also?: string;
  template?: string;
  source?: string;
};
export const COMMANDS: SlashCommand[] = [
  { name: 'plan', hint: 'Switch to plan mode: look first, propose a plan', mode: 'plan' },
  { name: 'auto', hint: 'Edits apply without asking', mode: 'edits' },
  { name: 'ask', hint: 'Ask before every edit', mode: 'ask' },
  {
    name: 'review',
    hint: 'Review changes, a branch or a commit for bugs',
    action: 'review',
    prompt:
      'Review the uncommitted changes in this repository (git status, git diff). Look for bugs, missed cases and anything that would break. List what you find by file, most serious first. Do not change anything.',
  },
  {
    name: 'test',
    hint: 'Run the tests and fix what fails',
    prompt: 'Find how this project runs its tests, run them, and fix whatever fails. Run them again at the end.',
  },
  {
    name: 'commit',
    hint: 'Commit the current changes with a good message',
    prompt:
      'Look at the uncommitted changes (git status, git diff) and commit them with a clear, specific commit message. Do not push.',
  },
  {
    name: 'init',
    hint: 'Write a PRIMNOX.md with how this project works',
    prompt:
      'Write a PRIMNOX.md at the root of this project for future sessions: what the project is, how it is laid out, how to build, run and test it, and the conventions the code follows. Keep it short and specific. Read the code first. If the project already has a PRIMNOX.md, CLAUDE.md or AGENTS.md, improve that file instead of starting a new one, and keep what is still true.',
  },
  { name: 'explain', hint: 'Explain how this project is laid out', prompt: 'Explain how this project is laid out: the main parts, how they connect, and where to start reading.' },
  {
    name: 'security-review',
    hint: 'Look for security problems in what changed',
    prompt:
      'Review the changes on this branch (git status, git diff, and git diff against the default branch) for security problems only: injection, missing or wrong access checks, secrets in code or logs, unsafe handling of files and paths, unsafe deserialisation, weak cryptography, and data sent where it should not go. For each, give the file and line, how it could be used against someone, how sure you are, and the fix. Leave out style and general bugs. If there is nothing, say so. Do not change anything.',
  },
  {
    name: 'simplify',
    hint: 'Clean up what changed, without changing what it does',
    prompt:
      'Look at the uncommitted changes (git status, git diff) and make them simpler without changing what they do: reuse what the project already has instead of repeating it, remove what is not needed, and shorten what is longer than it has to be. Stay inside the code that changed. Run the tests afterwards, and say what you changed and why.',
  },
  {
    name: 'run',
    hint: 'Start the app and check that a change works',
    prompt:
      'Find how this project is started, start it in the background, and check that the most recent change really works in the running app and not only in tests: open the page in the browser beside this session, or call it. Say what you saw. Stop what you started at the end.',
  },
  {
    name: 'batch',
    hint: 'Split one big change into parts done at the same time: /batch move every form to the new input',
    prompt:
      'Do this as a batch. Look around the project first, then split the change into parts that touch different files and work in any order, and offer them with code_batch. Do not make the change here. The change:',
  },
  { name: 'doctor', hint: 'Check that everything Code needs is working', action: 'doctor' },
  { name: 'insights', hint: 'How you used Code lately, and what would help', action: 'insights' },
  { name: 'import', hint: 'Bring your setup from Claude Code, Codex, Gemini CLI or Cursor', action: 'import' },
  { name: 'fewer-permission-prompts', hint: 'Stop being asked about commands you always allow', action: 'fewer-permission-prompts' },
  { name: 'output-style', hint: 'Change how Primnox answers: shorter, explaining, teaching', action: 'output-style', takesArgs: true },
  { name: 'add-dir', hint: 'Let this session work in another folder too: /add-dir ../library', action: 'add-dir', takesArgs: true },
  { name: 'focus', hint: 'Show only requests and answers, or everything again', action: 'focus' },
  { name: 'check', hint: 'A command Primnox runs after it changes files', action: 'check' },
  { name: 'goal', hint: 'Keep working until something is true: /goal all tests pass', action: 'goal', takesArgs: true },
  { name: 'btw', hint: 'Ask on the side; nothing is added to the session', action: 'btw', takesArgs: true },
  { name: 'recap', hint: 'Where this session is, in a sentence or two', action: 'recap' },
  { name: 'context', hint: 'What fills the model’s window', action: 'context' },
  { name: 'rewind', hint: 'Put files or the conversation back to before a request', action: 'rewind' },
  { name: 'model', hint: 'Choose the model', action: 'model' },
  { name: 'effort', hint: 'Choose how hard the model thinks', action: 'effort' },
  { name: 'rename', hint: 'Name this session: /rename login fix', action: 'rename', takesArgs: true },
  { name: 'copy', hint: 'Copy the last reply', action: 'copy' },
  { name: 'export', hint: 'Save this session as Markdown', action: 'export' },
  { name: 'files', hint: 'Find a file to preview or mention', action: 'files' },
  { name: 'changes', hint: 'Show what changed', action: 'changes', also: 'diff' },
  { name: 'terminal', hint: 'Open the terminal', action: 'terminal' },
  { name: 'tasks', hint: 'Show the task list', action: 'tasks' },
  { name: 'compact', hint: 'Summarise, then continue in a fresh session', action: 'compact' },
  { name: 'fork', hint: 'Copy this conversation into a new session', action: 'fork' },
  { name: 'browser', hint: 'Open the browser beside the session', action: 'browser' },
  { name: 'permissions', hint: 'Commands that run without asking', action: 'rules' },
  { name: 'status', hint: 'Folder, branch, context and instructions in use', action: 'status' },
  { name: 'new', hint: 'New session in this folder', action: 'new', also: 'clear' },
  { name: 'loop', hint: 'Run a prompt again by itself: /loop 15m run the tests', action: 'loop', takesArgs: true },
  { name: 'race', hint: 'Give the same request to 2–4 models and keep the best', action: 'race', takesArgs: true },
  { name: 'schedules', hint: 'What runs by itself in this session', action: 'schedules' },
  { name: 'hooks', hint: 'Permission rules and hooks for this project', action: 'hooks' },
  { name: 'mcp', hint: 'MCP servers and their tools', action: 'mcp' },
  { name: 'agents', hint: 'Named agents Primnox can hand work to', action: 'agents' },
  { name: 'plugins', hint: 'Install and turn on plugins', action: 'plugins' },
  { name: 'memory', hint: 'Edit the project’s or your own instructions', action: 'memory' },
  { name: 'worktree', hint: 'Merge or remove this session’s worktree', action: 'worktree' },
  { name: 'usage', hint: 'Tokens and requests in this session', action: 'usage' },
  {
    name: 'handoff',
    hint: 'Write a summary another session can carry on from',
    prompt:
      'Write a handoff note for whoever continues this work: the goal, what is done (with file paths), what is left, decisions made and why, and anything that is broken or uncertain. Be specific and short. Do not change any files.',
  },
];

/* "# use pnpm, not npm" (Claude Code's #): one "#", a space, then the line. */
const REMEMBER = /^#\s+(\S[^\n]*)$/;

const useStyles = makeStyles({
  wrap: { position: 'relative', boxSizing: 'border-box', width: '100%', // The words' own width (CodeView's column, less its padding): the box stood 20px out on either side of them.
    maxWidth: '800px', margin: '0 auto' },
  composer: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXS,
    padding: tokens.spacingHorizontalS,
    borderRadius: tokens.borderRadiusXLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow8,
  },
  textarea: {
    '::after': { display: 'none' },
    '& textarea': { maxHeight: '240px', fontSize: tokens.fontSizeBase300, lineHeight: tokens.lineHeightBase300 },
  },
  row: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS, minWidth: 0, flexWrap: 'wrap' },
  spacer: { flex: 1 },
  chips: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalXS, padding: `0 ${tokens.spacingHorizontalXS}` },
  chip: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXXS,
    maxWidth: '220px',
    padding: `2px ${tokens.spacingHorizontalXS} 2px ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground3,
    fontSize: tokens.fontSizeBase200,
  },
  chipBad: { color: tokens.colorPaletteRedForeground1 },
  chipName: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  mode: { color: tokens.colorNeutralForeground2, fontWeight: tokens.fontWeightRegular, minWidth: 0 },
  modePlan: { color: tokens.colorBrandForeground1 },
  modeEdits: { color: tokens.colorPaletteDarkOrangeForeground1 },
  rememberHint: {
    display: 'flex',
    alignItems: 'center',
    gap: '6px',
    padding: '6px 12px 0',
    color: 'var(--pnx-light, #c2c4ef)',
  },
  modeHint: { display: 'block', color: tokens.colorNeutralForeground3, maxWidth: '260px', whiteSpace: 'normal' },

  pop: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 'calc(100% + 6px)',
    zIndex: 10,
    maxHeight: '300px',
    overflowY: 'auto',
    padding: tokens.spacingVerticalXS,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow16,
  },
  popDown: { bottom: 'auto', top: 'calc(100% + 6px)' },
  popHead: { display: 'block', padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`, color: tokens.colorNeutralForeground3 },
  popItem: {
    display: 'flex',
    alignItems: 'baseline',
    gap: tokens.spacingHorizontalM,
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
  popActive: { backgroundColor: tokens.colorSubtleBackgroundHover },
  popName: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200, flexShrink: 0, minWidth: '88px' },
  popPath: {
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    direction: 'rtl',
    textAlign: 'left',
    minWidth: 0,
  },
  popSource: { color: tokens.colorNeutralForeground4 },
  popHint: { color: tokens.colorNeutralForeground3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 },
});

export function ModePicker({ mode, onChange, disabled }: { mode: CodeMode; onChange: (m: CodeMode) => void; disabled?: boolean }) {
  const s = useStyles();
  const current = MODES.find((m) => m.value === mode) ?? MODES[0];
  return (
    <Menu
      checkedValues={{ mode: [mode] }}
      onCheckedValueChange={(_, d) => d.checkedItems[0] && onChange(d.checkedItems[0] as CodeMode)}
    >
      <MenuTrigger disableButtonEnhancement>
        <Tooltip content={`${current.hint} Shift+Tab switches mode.`} relationship="description">
          <Button
            appearance="subtle"
            size="small"
            disabled={disabled}
            icon={current.icon}
            className={mergeClasses(s.mode, mode === 'plan' && s.modePlan, (mode === 'edits' || mode === 'auto') && s.modeEdits)}
            aria-label={`Mode: ${current.label}`}
          >
            {current.short} <PnxChevronDown12 />
          </Button>
        </Tooltip>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          {MODES.map((m) => (
            <MenuItemRadio key={m.value} name="mode" value={m.value} icon={m.icon}>
              {m.label}
              <Caption1 className={s.modeHint}>{m.hint}</Caption1>
            </MenuItemRadio>
          ))}
        </MenuList>
      </MenuPopover>
    </Menu>
  );
}

/* How hard the model thinks (tracker 9.16). 'auto' sends nothing new: the
   model's own default and Settings' thinking choice apply. */
export const EFFORTS: { value: CodeEffort; label: string; short: string; hint: string }[] = [
  { value: 'auto', label: 'Auto', short: 'Auto', hint: "The model's own default, and Settings' thinking choice." },
  { value: 'low', label: 'Low', short: 'Low', hint: 'No thinking first. Quickest, for small, clear edits.' },
  { value: 'medium', label: 'Medium', short: 'Medium', hint: 'Thinks before it answers.' },
  { value: 'high', label: 'High', short: 'High', hint: 'Thinks longest. Slower and uses more tokens, for hard problems.' },
];

export function EffortPicker({ effort, onChange, disabled }: { effort: CodeEffort; onChange: (e: CodeEffort) => void; disabled?: boolean }) {
  const s = useStyles();
  const current = EFFORTS.find((e) => e.value === effort) ?? EFFORTS[0];
  return (
    <Menu
      checkedValues={{ effort: [current.value] }}
      onCheckedValueChange={(_, d) => d.checkedItems[0] && onChange(d.checkedItems[0] as CodeEffort)}
    >
      <MenuTrigger disableButtonEnhancement>
        <Tooltip content={`Effort: ${current.hint} Models that can't think ignore it.`} relationship="description">
          <Button
            appearance="subtle"
            size="small"
            disabled={disabled}
            icon={<PnxMemory16 />}
            className={mergeClasses(s.mode, current.value === 'high' && s.modePlan)}
            aria-label={`Effort: ${current.label}`}
          >
            {current.value === 'auto' ? undefined : current.short}
          </Button>
        </Tooltip>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          {EFFORTS.map((e) => (
            <MenuItemRadio key={e.value} name="effort" value={e.value}>
              {e.label}
              <Caption1 className={s.modeHint}>{e.hint}</Caption1>
            </MenuItemRadio>
          ))}
        </MenuList>
      </MenuPopover>
    </Menu>
  );
}

type Attachment = { localId: string; id: string | null; name: string; status: 'uploading' | 'ready' | 'failed' };

/* The "@" or "/" being typed at the caret, if any. */
function tokenAt(text: string, caret: number): { kind: '@' | '/'; query: string; start: number } | null {
  const before = text.slice(0, caret);
  const at = before.match(/(^|\s)@([^\s@]*)$/);
  if (at) return { kind: '@', query: at[2], start: caret - at[2].length - 1 };
  const slash = before.match(/^\/([a-z0-9:_.-]*)$/i);
  if (slash) return { kind: '/', query: slash[1].toLowerCase(), start: 0 };
  return null;
}

export type ComposerHandle = { insert: (text: string) => void; focus: () => void };

export function CodeComposer({
  sessionId,
  value,
  onChange,
  lastPrompt,
  onSend,
  onCommand,
  onRemember,
  running = false,
  onStop,
  onRewind,
  mode,
  onMode,
  placeholder,
  leading,
  trailing,
  footer,
  autoFocus,
  busy,
  handle,
  rows = 2,
  dropDown = false,
  without,
}: {
  /** Built-in commands this session doesn't have. Typed all the same, they are sent as they are. */
  without?: ReadonlySet<string>;
  /** Null on the start screen: no folder to list files from yet. */
  sessionId: string | null;
  value: string;
  onChange: (v: string) => void;
  /** The last message sent in this session, brought back by Up in an empty box. */
  lastPrompt?: string | null;
  /** Resolves false when nothing was sent (attachments are then kept). */
  onSend: (text: string, assetIds: string[]) => Promise<boolean | void> | boolean | void;
  onCommand?: (action: string, args?: string) => void;
  /** "# use pnpm": a line for the project's instructions file, not a message. */
  onRemember?: (text: string) => Promise<unknown> | void;
  running?: boolean;
  onStop?: () => void;
  /** Esc twice in an empty box, as in Claude Code: undo file changes. */
  onRewind?: () => void;
  mode: CodeMode;
  onMode: (m: CodeMode) => void;
  placeholder: string;
  /** Controls before the mode picker (the folder). */
  leading?: React.ReactNode;
  /** Controls between the model picker and Send (usage). */
  trailing?: React.ReactNode;
  footer?: React.ReactNode;
  autoFocus?: boolean;
  busy?: boolean;
  handle?: React.MutableRefObject<ComposerHandle | null>;
  rows?: number;
  /** Open the "@" and "/" lists below the composer (it sits high on the screen). */
  dropDown?: boolean;
}) {
  const s = useStyles();
  const ref = useRef<HTMLTextAreaElement>(null);
  /* As tall as its text. It counted line breaks, so a paragraph typed without one was
     edited through two lines however long it got. */
  const width = useElementWidth(ref);
  useAutoGrow(ref, [value, width, rows]);
  const lastEsc = useRef(0);
  /* The project's own commands, after the built-in ones (which win a name). */
  const [projectCommands, setProjectCommands] = useState<SlashCommand[]>([]);
  useEffect(() => {
    setProjectCommands([]);
    if (!sessionId) return;
    let live = true;
    api
      .codeCommands(sessionId)
      .then((r) => {
        if (!live) return;
        const taken = new Set(COMMANDS.map((c) => c.name));
        setProjectCommands(
          r.commands
            .filter((c) => !taken.has(c.name))
            .map((c) => ({
              name: c.name,
              hint: `${c.description}${c.argument_hint ? ` ${c.argument_hint}` : ''}`,
              template: c.body,
              source: c.source,
            })),
        );
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [sessionId]);
  const fileInput = useRef<HTMLInputElement>(null);
  const [caret, setCaret] = useState(0);
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [files, setFiles] = useState<string[]>([]);
  const [active, setActive] = useState(0);
  const [dismissed, setDismissed] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const token = tokenAt(value, caret);
  const tokenKey = token ? `${token.kind}${token.start}` : null;
  const showFiles = token?.kind === '@' && !!sessionId && dismissed !== tokenKey;
  const commands = useMemo(
    () =>
      token?.kind === '/'
        ? [...COMMANDS.filter((c) => (sessionId || !c.action) && !without?.has(c.name)), ...projectCommands].filter((c) => c.name.toLowerCase().startsWith(token.query) || (!!token.query && !!c.also?.startsWith(token.query)))
        : [],
    [token?.kind, token?.query, sessionId, projectCommands, without],
  );
  const showCommands = token?.kind === '/' && commands.length > 0 && dismissed !== tokenKey;

  useEffect(() => {
    if (handle)
      handle.current = {
        insert: (text) => {
          const el = ref.current;
          const at = el?.selectionStart ?? value.length;
          const next = value.slice(0, at) + text + value.slice(at);
          onChange(next);
          requestAnimationFrame(() => {
            el?.focus();
            el?.setSelectionRange(at + text.length, at + text.length);
            setCaret(at + text.length);
          });
        },
        focus: () => ref.current?.focus(),
      };
  });

  useEffect(() => {
    if (autoFocus) ref.current?.focus();
  }, [autoFocus]);

  /* Files for "@", asked for as the query changes; a slow answer for an old
     query never replaces a newer one. */
  const query = showFiles ? token!.query : null;
  useEffect(() => {
    if (query == null || !sessionId) return undefined;
    let live = true;
    const t = window.setTimeout(() => {
      api
        .codeFiles(sessionId, query, 12)
        .then((r) => live && (setFiles(r.files), setActive(0)))
        .catch(() => live && setFiles([]));
    }, 80);
    return () => {
      live = false;
      window.clearTimeout(t);
    };
  }, [query, sessionId]);

  const attach = (list: File[]) => {
    for (const file of list) {
      const localId = `${Date.now()}-${Math.random()}`;
      setAttachments((a) => [...a, { localId, id: null, name: file.name, status: 'uploading' }]);
      api
        .upload(file, sessionId ?? undefined)
        .then((asset: { id: string }) =>
          setAttachments((a) => a.map((x) => (x.localId === localId ? { ...x, id: asset.id, status: 'ready' } : x))),
        )
        .catch(() => setAttachments((a) => a.map((x) => (x.localId === localId ? { ...x, status: 'failed' } : x))));
    }
  };
  const remove = (a: Attachment) => {
    setAttachments((list) => list.filter((x) => x.localId !== a.localId));
    if (a.id) api.deleteAsset(a.id).catch(() => undefined);
  };
  const uploading = attachments.some((a) => a.status === 'uploading');

  const replaceToken = (text: string) => {
    if (!token) return;
    const end = caret;
    const next = value.slice(0, token.start) + text + value.slice(end);
    onChange(next);
    const at = token.start + text.length;
    requestAnimationFrame(() => {
      ref.current?.focus();
      ref.current?.setSelectionRange(at, at);
      setCaret(at);
    });
  };

  const runCommand = (c: SlashCommand) => {
    const rest = value.replace(/^\/\S*\s*/, '').trim();
    if (c.mode) {
      onMode(c.mode);
      onChange(rest);
      return;
    }
    if (c.action && c.takesArgs) {
      onChange('');
      onCommand?.(c.action, rest);
      return;
    }
    if (c.action && !(c.prompt && rest)) {
      onChange(rest);
      onCommand?.(c.action);
      return;
    }
    if (c.template !== undefined) {
      onChange('');
      void submit(expandCommand(c.template, rest));
      return;
    }
    if (c.prompt) {
      onChange('');
      void submit(rest ? `${c.prompt}\n\n${rest}` : c.prompt, false);
    }
  };

  const submit = async (text = value, typed = text === value) => {
    // "/name args" typed out and sent: a prompt command is filled in here.
    const m = typed ? /^\/([a-z0-9:_.-]+)(?:\s+([\s\S]*))?$/i.exec(text.trim()) : null;
    const known = m && [...COMMANDS.filter((c) => !without?.has(c.name)), ...projectCommands].find((c) => c.name.toLowerCase() === m[1].toLowerCase());
    if (m && known?.action && known.takesArgs && onCommand) {
      onChange('');
      onCommand(known.action, (m[2] ?? '').trim());
      return;
    }
    if (m && known?.action && !(m[2] ?? '').trim() && onCommand) {
      onChange('');
      onCommand(known.action);
      return;
    }
    if (known && (known.template !== undefined || known.prompt)) {
      const rest = (m[2] ?? '').trim();
      onChange('');
      return submit(known.template !== undefined ? expandCommand(known.template, rest) : rest ? `${known.prompt}\n\n${rest}` : known.prompt!, false);
    }
    const note = typed && onRemember && !attachments.length ? REMEMBER.exec(text) : null;
    if (note) {
      onChange('');
      await onRemember!(note[1].trim());
      return;
    }
    if (!text.trim() && !attachments.length) return;
    if (uploading) {
      setError('Wait for the attachments to finish uploading.');
      return;
    }
    const failed = attachments.find((a) => a.status === 'failed');
    if (failed) {
      setError(`${failed.name} didn't upload. Remove it or attach it again.`);
      return;
    }
    setError(null);
    try {
      const sent = await onSend(text.trim(), attachments.map((a) => a.id!).filter(Boolean));
      if (sent !== false) setAttachments([]);
    } catch (e) {
      setError(codeError(e));
    }
  };

  const popCount = showFiles ? files.length : showCommands ? commands.length : 0;
  const pick = (i: number) => {
    if (showFiles && files[i]) replaceToken(`@${files[i]} `);
    else if (showCommands && commands[i]) runCommand(commands[i]);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.nativeEvent.isComposing) return;
    if (popCount) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        setActive((a) => (a + (e.key === 'ArrowDown' ? 1 : popCount - 1)) % popCount);
        return;
      }
      if (e.key === 'Enter' || e.key === 'Tab') {
        e.preventDefault();
        pick(active);
        return;
      }
      if (e.key === 'Escape') {
        e.preventDefault();
        setDismissed(tokenKey);
        return;
      }
    }
    if (wantsRecall(e, value) && lastPrompt) {
      e.preventDefault();
      onChange(lastPrompt);
      const el = e.currentTarget;
      requestAnimationFrame(() => {
        el.selectionStart = el.selectionEnd = el.value.length;
      });
      return;
    }
    if (e.key === 'Tab' && e.shiftKey) {
      e.preventDefault();
      onMode(nextMode(mode));
    } else if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void submit();
    } else if (e.key === 'Escape' && running) {
      e.preventDefault();
      onStop?.();
    } else if (e.key === 'Escape') {
      // Esc twice: clears a draft, or (in an empty box) offers to rewind.
      const now = Date.now();
      const twice = now - lastEsc.current < 600;
      lastEsc.current = twice ? 0 : now;
      if (!twice) return;
      e.preventDefault();
      if (value) onChange('');
      else onRewind?.();
    }
  };

  return (
    <div className={s.wrap}>
      {showFiles && (
        <div className={mergeClasses(s.pop, dropDown && s.popDown)} role="listbox" aria-label="Files">
          <Caption1 className={s.popHead}>{files.length ? 'Files' : token!.query ? 'No matching files' : 'Type to find a file'}</Caption1>
          {files.map((f, i) => (
            <button
              key={f}
              type="button"
              role="option"
              aria-selected={i === active}
              className={mergeClasses(s.popItem, i === active && s.popActive)}
              onMouseEnter={() => setActive(i)}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(i)}
            >
              <PnxDocument16 style={{ flexShrink: 0, alignSelf: 'center' }} />
              <span className={s.popPath} title={f}>
                {f}
              </span>
            </button>
          ))}
        </div>
      )}
      {showCommands && (
        <div className={mergeClasses(s.pop, dropDown && s.popDown)} role="listbox" aria-label="Commands">
          {commands.map((c, i) => (
            <button
              key={c.name}
              type="button"
              role="option"
              aria-selected={i === active}
              className={mergeClasses(s.popItem, i === active && s.popActive)}
              onMouseEnter={() => setActive(i)}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(i)}
            >
              <span className={s.popName}>/{c.name}</span>
              <span className={s.popHint} title={c.source}>
                {c.hint}
                {c.source && <span className={s.popSource}> · {c.source.startsWith('.claude/skills') || c.source.startsWith('.primnox/skills') ? 'skill' : 'project'}</span>}
              </span>
            </button>
          ))}
        </div>
      )}
      <div
        /* The chat's composer: pnx-composer gives the rounded box, glass and
           focus ring, and the plan and drop states are its data attributes
           (fluid-surfaces.css), so the two composers look like one thing. */
        className={mergeClasses('pnx-composer', s.composer)}
        data-plan={mode === 'plan' || undefined}
        data-dropping={dragging || undefined}
        onDragOver={(e) => {
          if (e.dataTransfer.types.includes('Files')) {
            e.preventDefault();
            setDragging(true);
          }
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          setDragging(false);
          if (e.dataTransfer.files.length) {
            e.preventDefault();
            attach([...e.dataTransfer.files]);
          }
        }}
      >
        {attachments.length > 0 && (
          <div className={s.chips}>
            {attachments.map((a) => (
              <span key={a.localId} className={mergeClasses(s.chip, a.status === 'failed' && s.chipBad)} title={a.name}>
                {a.status === 'uploading' ? <GooSpinner size="extra-tiny" /> : <PnxDocument16 />}
                <span className={s.chipName}>{a.name}</span>
                <Button size="small" appearance="transparent" icon={<PnxDismiss12 />} aria-label={`Remove ${a.name}`} onClick={() => remove(a)} />
              </span>
            ))}
          </div>
        )}
        {onRemember && REMEMBER.test(value) && !attachments.length && (
          <Caption1 className={mergeClasses(s.rememberHint, 'pnx-pop')}>
            <PnxDocumentEdit16 /> Enter adds this line to the project's instructions, for every session here
          </Caption1>
        )}
        <Textarea
          ref={ref}
          className={s.textarea}
          appearance="filled-lighter"
          resize="none"
          rows={rows}
          value={value}
          placeholder={placeholder}
          aria-label="Message"
          onChange={(e, d) => {
            onChange(d.value);
            setCaret((e.target as HTMLTextAreaElement).selectionStart ?? d.value.length);
            setActive(0);
          }}
          onSelect={(e) => setCaret((e.target as HTMLTextAreaElement).selectionStart ?? 0)}
          onKeyDown={onKeyDown}
          onPaste={(e) => {
            const pasted = [...e.clipboardData.files];
            if (pasted.length) {
              e.preventDefault();
              attach(pasted);
            }
          }}
        />
        <div className={s.row}>
          <input
            ref={fileInput}
            type="file"
            multiple
            hidden
            onChange={(e) => {
              attach([...(e.target.files ?? [])]);
              e.target.value = '';
            }}
          />
          <Tooltip content="Attach files or images" relationship="label">
            <Button appearance="subtle" size="small" icon={<PnxAttach20 />} onClick={() => fileInput.current?.click()} />
          </Tooltip>
          {leading}
          <ModePicker mode={mode} onChange={onMode} />
          <span className={s.spacer} />
          {trailing}
          {running && onStop ? (
            <Tooltip content="Stop (Esc)" relationship="label">
              <Button appearance="secondary" shape="circular" className="pnx-jelly pnx-stop" icon={<PnxStopFilled20 />} onClick={onStop} />
            </Tooltip>
          ) : null}
          <Tooltip content={running ? 'Send now: Primnox reads it at its next step (Enter)' : 'Send (Enter)'} relationship="label">
            <Button
              appearance="primary"
              shape="circular"
              className="pnx-jelly pnx-send"
              icon={busy ? <GooSpinner size="tiny" /> : <PnxArrowUp20 />}
              disabled={busy || (!value.trim() && !attachments.length) || uploading}
              onClick={() => void submit()}
            />
          </Tooltip>
        </div>
      </div>
      {error && (
        <Caption1 role="alert" style={{ display: 'block', color: tokens.colorPaletteRedForeground1, marginTop: tokens.spacingVerticalXS }}>
          {error}
        </Caption1>
      )}
      {footer}
    </div>
  );
}
