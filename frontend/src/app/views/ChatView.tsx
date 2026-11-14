import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  Avatar,
  Body1,
  Body1Strong,
  Button,
  Caption1,
  Link,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  MessageBarTitle,
  Spinner,
  Tag,
  TagGroup,
  Text,
  Textarea,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { ArrowClockwiseRegular, CheckmarkRegular, CopyRegular, DocumentSearchRegular, PlayRegular, RecordRegular, VideoClipRegular, WarningRegular } from '@fluentui/react-icons';
import { PrimnoxMark, STATUS_COPY, formatElapsed, useElapsed } from '@primnox/ui';

import { api, type ConversationState } from '../../lib/crs';
import { CanvasBlock } from '../CanvasBlock';
import { AnimatePresence, motion } from 'motion/react';
import { FADE, createFollower } from '../motionKit';
import { ChatHome } from '../ChatHome';
import { ComposerActions } from '../ComposerActions';
import { HeardBar, MicButton, ReadAloudButton, useReadAloud, useVoiceInput, type VoiceMeta } from '../VoiceInput';
import { FilePreviewDialog, type PreviewTarget } from '../FilePreviewDialog';
import { fileIcon } from '../fileIcons';
import { MarkdownMessage } from '../MarkdownMessage';
import { extractOutline, hasStructure } from '@primnox/ui';
import { CommandPalette, SLASH_COMMANDS, type SlashCommand } from '../CommandPalette';
import { ContextPanel } from '../ContextPanel';
import { ModelPicker } from '../ModelPicker';
import { PrivacyBadge } from '../PrivacyBadge';
import { TopBar } from '../TopBar';
import { TraceDialog } from '../TraceDialog';
import {
  AssetChips,
  COMPUTER_TOOLS,
  ComputerTimeline,
  ExecutionRun,
  PermissionPrompt,
  PlanNote,
  PrivacyMirror,
  QuestionPrompt,
  Reasoning,
  SaveToMenu,
  TERMINAL,
  ToolCallRow,
} from '@primnox/ui';

/* The line a reply shows before its first word: the turn's own stage in
   plain words ("Queued", "Gathering context", "Thinking", "Running a tool")
   and the seconds since it started. It was a fixed "Thinking…", which said
   the same thing while the turn waited behind another reply as while a
   local model read the prompt, and with no count a slow reply on a CPU
   looked exactly like a hung one. Same rule as TurnBlock's LiveStatus in
   packages/ui: the number carries the information, and only the word is
   announced. */
function PendingStatus({ status, since, waitingAhead = 0, progress }: {
  status: string; since: number; waitingAhead?: number; progress?: { step: number; budget: number };
}) {
  const styles = useStyles();
  const seconds = useElapsed(since, true);
  /* Waiting for a free slot on the local model is said as such, with the
     length of the line: "Thinking…" there was the one state where nothing at
     all was happening yet. */
  const label = waitingAhead > 0
    ? `Waiting for the local model · ${waitingAhead} ${waitingAhead === 1 ? 'reply' : 'replies'} ahead`
    : `${STATUS_COPY[status] ?? 'Working'}…${progress && progress.step > 0 ? ` · step ${progress.step} of ${progress.budget}` : ''}`;
  return (
    <div className={styles.pending}>
      <Spinner size="tiny" />
      <Caption1 aria-live="polite">{label}</Caption1>
      {seconds > 0 && (
        <Caption1 aria-hidden="true" className={styles.elapsed}>{formatElapsed(seconds)}</Caption1>
      )}
    </div>
  );
}

const useStyles = makeStyles({
  recording: { display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground2 },
  frame: { position: 'relative', flex: 1, display: 'flex', minHeight: 0, minWidth: 0 },
  /* Below a laptop's width the context panel floats over the transcript
     instead of taking 300px from it — beside the rail it left the
     conversation a 200px strip, and at phone width 79px. */
  panelScrim: { position: 'absolute', inset: 0, zIndex: 19, backgroundColor: tokens.colorBackgroundOverlay },
  panelOverlay: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    zIndex: 20,
    display: 'flex',
    maxWidth: '100%',
    boxShadow: tokens.shadow28,
    backgroundColor: tokens.colorNeutralBackground3,
  },
  stopped: { color: tokens.colorNeutralForeground3, fontStyle: 'italic' },
  notice: { marginTop: tokens.spacingVerticalXS },
  root: { flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0, minWidth: 0 },
  empty: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingVerticalXL,
    padding: tokens.spacingHorizontalXXXL,
  },
  hero: { textAlign: 'center' },
  suggestions: { display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap', justifyContent: 'center' },
  transcript: {
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
    padding: `${tokens.spacingVerticalXL} ${tokens.spacingHorizontalXXXL}`,
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalL,
  },
  turn: {
    maxWidth: '680px',
    width: '100%',
    marginLeft: 'auto',
    marginRight: 'auto',
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalM,
  },
  /* Fluent v9 has no chat-bubble primitive, so the bubble itself is the one
     surface here still built by hand — but from Fluent's own tokens (brand
     surface, corner radius, spacing ramp), not invented values. Everything
     around it is a real component: Avatar for authorship, MessageBar for
     failures, Spinner for in-flight turns, and the Body/Caption type ramp. */
  /* Both sides of the conversation share one row shape, as in the reference:
     avatar, name and time, then the message. A right-aligned bubble collapsed
     the user's line breaks and forced long text into a narrow column. */
  messageHead: { display: 'flex', alignItems: 'baseline', gap: tokens.spacingHorizontalS },
  messageTime: { color: tokens.colorNeutralForeground3 },
  userText: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', color: tokens.colorNeutralForeground1 },
  assistantRow: { display: 'flex', gap: tokens.spacingHorizontalM, alignItems: 'flex-start' },
  assistantBody: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  assistantText: { whiteSpace: 'pre-wrap' },
  pending: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  elapsed: { color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums' },
  composerWrap: { padding: `0 ${tokens.spacingHorizontalXXXL} ${tokens.spacingVerticalXL}` },
  composer: {
    position: 'relative',
    maxWidth: '680px',
    margin: '0 auto',
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXS,
    border: `1px solid ${tokens.colorNeutralStroke1}`,
    borderRadius: tokens.borderRadiusXLarge,
    backgroundColor: tokens.colorNeutralBackground1,
    padding: tokens.spacingHorizontalM,
  },
  composerActions: { display: 'flex', alignItems: 'center', justifyContent: 'space-between' },
  /* The home composer is the reference's larger card: it sits under the
     greeting as the page's main object rather than docked at the bottom. */
  composerWrapHome: { padding: 0 },
  composerHome: {
    maxWidth: 'none',
    minHeight: '140px',
    gap: tokens.spacingVerticalM,
    padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalL} ${tokens.spacingVerticalL}`,
    borderRadius: '18px',
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow8,
  },
  textareaHome: {
    border: 'none',
    backgroundColor: 'transparent',
    '::after': { display: 'none' },
    '& textarea': { fontSize: tokens.fontSizeBase500, lineHeight: tokens.lineHeightBase500, padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalXS}` },
  },
  composerHint: {
    maxWidth: '680px',
    margin: `${tokens.spacingVerticalXS} auto 0`,
    display: 'flex',
    alignItems: 'center',
    padding: `0 ${tokens.spacingHorizontalXS}`,
    fontSize: tokens.fontSizeBase100,
    color: tokens.colorNeutralForeground3,
  },
  composerHintSpacer: { flex: 1 },
  composerHintGap: { display: "flex", alignItems: "center", gap: tokens.spacingHorizontalM },
  tagIcon: { width: '16px', height: '16px' },
  turnFooter: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXXS, marginTop: tokens.spacingVerticalXXS },
  retryAll: { maxWidth: '680px', width: '100%', marginLeft: 'auto', marginRight: 'auto' },
  runRow: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    color: tokens.colorNeutralForeground2,
  },
  runFailed: { color: tokens.colorPaletteRedForeground1 },
  failedTag: { color: tokens.colorPaletteRedForeground1 },
});

/* An attachment is on the server the moment it is chosen (upload returns as
   soon as the bytes are hashed; extraction is a job). `localId` keys the chip
   before the server has named it. */
/* A stored run from GET /turns/{id}/executions — the durable record, without
   the output the live event carried. */
type HistoryRun = { id: string; runtime: string; status: string; exit_code: number | null; backend: string | null };
const HISTORY_RUN_TURNS = 30;
/* "destroyed" is the sandbox's word for a normal teardown after the run. */
const RUN_STATUS: Record<string, string> = { destroyed: 'finished', completed: 'finished' };

const timeFormat = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });
const dayTimeFormat = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
const fullFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

/* A time alone only for today. Reopening yesterday's chat showed "11:48 PM"
   with nothing to say it was not this evening. */
export function messageStamp(ms: number, now = new Date()): string {
  const d = new Date(ms);
  if (d.toDateString() === now.toDateString()) return timeFormat.format(d);
  if (d.getFullYear() === now.getFullYear()) return dayTimeFormat.format(d);
  return fullFormat.format(d);
}

/* The "Take back control" button on a window's timeline: this conversation
 * lets go of every window it controls. */
const takeBackFor = (conversationId: string) => () => void api.takeBackControl(conversationId);

type PendingAttachment = {
  localId: string;
  id: string | null;
  name: string;
  status: 'uploading' | 'ready' | 'failed';
  error?: string;
};

export function ChatView({
  state,
  conversationTitle,
  onSend,
  onContinue,
  onCancel,
  onRetry,
  onRetryFocused,
  onOpenSearch,
  onOpenMemory,
  contextOpen,
  onToggleContext,
  accountName,
  resumeTitle,
  onResume,
  onEndIncognito,
  onManageModels,
  onRenameConversation,
  onStartIncognito,
  onDeleteConversation,
  railCollapsed,
  onExpandRail,
  onOpenToolSettings,
  contextOverlay = false,
  onOpenDocument,
}: {
  state: ConversationState;
  conversationTitle: string;
  onSend: (text: string, assetIds?: string[], voice?: VoiceMeta) => Promise<void>;
  /** Pick up a task that stopped at its step limit, from its checkpoint. */
  onContinue?: (turnId: string) => Promise<unknown>;
  onCancel: (turnId: string) => Promise<unknown>;
  onRetry: (turnId: string) => Promise<unknown>;
  /* Same question again, held to what was asked. Optional: without it the
     drift notice still shows but offers no focused retry. */
  onRetryFocused?: (turnId: string) => Promise<unknown>;
  onOpenSearch: () => void;
  onOpenMemory: () => void;
  contextOpen: boolean;
  onToggleContext: () => void;
  accountName?: string;
  resumeTitle?: string;
  onResume: () => void;
  onEndIncognito: () => void;
  onManageModels: () => void;
  onRenameConversation: (title: string) => Promise<unknown>;
  onStartIncognito: () => void;
  onDeleteConversation: () => void;
  railCollapsed: boolean;
  onExpandRail: () => void;
  onOpenToolSettings: () => void;
  /** Float the context panel over the transcript rather than beside it. */
  contextOverlay?: boolean;
  /** Open a document in Notes. */
  onOpenDocument?: (id: string) => void;
}) {
  const styles = useStyles();
  const [draft, setDraft] = useState('');
  /* Speech goes into the message box to be read before sending; a re-run in
     another language replaces what the last run put there. */
  const voice = useVoiceInput(useCallback((text: string, previous: string | null) => {
    setDraft((d) => (previous && d.includes(previous) ? d.replace(previous, text) : d.trim() ? `${d} ${text}` : text));
  }, []));
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const paletteId = useId();

  /* Each conversation keeps its own unsent text. One draft used to follow you
     from chat to chat — typed in one, it sat in the next one's composer, and
     Enter sent it there; typed in an incognito chat, it landed in a saved one.
     An incognito chat's draft is never kept at all. */
  const drafts = useRef(new Map<string, string>());
  const draftOwner = useRef<{ id: string | null; incognito: boolean }>({ id: state.id, incognito: state.incognito });
  const draftNow = useRef(draft);
  draftNow.current = draft;
  useLayoutEffect(() => {
    const prev = draftOwner.current;
    if (prev.id === state.id) {
      prev.incognito = state.incognito;
      return;
    }
    if (prev.id && !prev.incognito) drafts.current.set(prev.id, draftNow.current);
    if (prev.id && prev.incognito) drafts.current.delete(prev.id);
    draftOwner.current = { id: state.id, incognito: state.incognito };
    setDraft((state.id && drafts.current.get(state.id)) || '');
  }, [state.id, state.incognito]);

  /* Choosing a tool, a starter or a command puts text in the composer; the
     caret has to follow it. Focus used to stay on the button that was
     pressed, so the next keystrokes went nowhere — or, once they reached the
     box, landed in front of the inserted text. After the menu has restored
     focus to its trigger, so this one wins. */
  const focusComposer = () =>
    requestAnimationFrame(() =>
      window.setTimeout(() => {
        const el = inputRef.current;
        if (!el) return;
        el.focus();
        const end = el.value.length;
        el.setSelectionRange(end, end);
      }, 0),
    );
  const refocusAfterSend = useRef(false);
  const [paletteActiveIndex, setPaletteActiveIndex] = useState(0);
  const [attachments, setAttachments] = useState<PendingAttachment[]>([]);
  const [composerError, setComposerError] = useState<string | null>(null);
  const [preview, setPreview] = useState<PreviewTarget | null>(null);
  const [retrying, setRetrying] = useState<string | null>(null);
  const sendingRef = useRef(false);
  /* An attachment is extracted before the turn starts, so no asset.ready
     event names it during the turn — history carries it, the live stream
     does not. The files this view itself sent are known for certain, so they
     are listed straight away instead of only after a reload. */
  const [sentFiles, setSentFiles] = useState<{ id: string; name: string; kind: string }[]>([]);

  /* Files attached in one conversation must not ride along into the next.
     They were uploaded against the one they were chosen in, and nothing was
     sent with them, so the server copy is removed too — deleteAsset is a
     no-op for anything a turn already references. */
  const attachmentsRef = useRef(attachments);
  attachmentsRef.current = attachments;
  /* The chat on screen now, for work that finishes later (an upload). An
     upload that lands after a switch belongs to the chat it was chosen in:
     its chip is gone and nothing will ever send or delete it. */
  const openIdRef = useRef(state.id);
  openIdRef.current = state.id;
  useEffect(() => {
    return () => {
      for (const a of attachmentsRef.current) if (a.id) api.deleteAsset(a.id).catch(() => undefined);
      setAttachments([]);
      setSentFiles([]);
      setComposerError(null);
    };
  }, [state.id]);

  const attach = async (files: File[]) => {
    if (!state.id) return;
    const chosenIn = state.id;
    setComposerError(null);
    for (const file of files) {
      const localId = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
      setAttachments((list) => [...list, { localId, id: null, name: file.name, status: 'uploading' }]);
      try {
        const asset = await api.upload(file, chosenIn);
        if (openIdRef.current !== chosenIn) {
          // Switched away mid-upload: nothing will send this, so don't keep it.
          api.deleteAsset(asset.id).catch(() => undefined);
          continue;
        }
        setAttachments((list) =>
          list.map((a) =>
            a.localId === localId ? { ...a, id: asset.id, name: asset.original_name ?? file.name, status: 'ready' } : a,
          ),
        );
      } catch (e) {
        if (openIdRef.current !== chosenIn) continue;   // that chat's problem, not this one's
        const message = e instanceof Error ? e.message : 'Upload failed.';
        setAttachments((list) => list.map((a) => (a.localId === localId ? { ...a, status: 'failed', error: message } : a)));
        setComposerError(`${file.name}: ${message}`);
      }
    }
  };

  const removeAttachment = (localId: string) => {
    const target = attachments.find((a) => a.localId === localId);
    setAttachments((list) => list.filter((a) => a.localId !== localId));
    if (target?.id) api.deleteAsset(target.id).catch(() => undefined);
    if (target?.status === 'failed') setComposerError(null);
  };

  const uploading = attachments.some((a) => a.status === 'uploading');
  const failedUpload = attachments.find((a) => a.status === 'failed');
  /* Every turn still in flight, oldest first. The newest one used to be the
     only one Stop knew about — with a follow-up queued behind a streaming
     reply, Stop cancelled the queued message and the reply carried on. */
  const inFlight = state.turns.filter((t) => !TERMINAL.includes(t.status));
  const readAloud = useReadAloud(state.turns, voice.status);
  const runningTurn = inFlight[inFlight.length - 1];

  /* Every file the conversation has touched, for the Context panel — the
     turn's own list is filled from asset.ready events and from history. */
  const conversationFiles = useMemo(() => {
    const seen = new Map<string, { id: string; name: string; kind: string }>();
    for (const t of state.turns) for (const a of t.assets) if (!seen.has(a.id)) seen.set(a.id, a);
    for (const t of state.turns)
      for (const x of t.executions)
        for (const a of x.artifacts) if (a.asset_id && !seen.has(a.asset_id)) seen.set(a.asset_id, { id: a.asset_id, name: a.name, kind: '' });
    for (const a of sentFiles) if (!seen.has(a.id)) seen.set(a.id, a);
    return [...seen.values()];
  }, [state.turns, sentFiles]);

  /* Changes whenever this conversation writes or forgets a memory, or a turn
     settles (memory is also extracted after a turn). The Memory tab keyed its
     re-read on the number of turns, which does not move while a turn saves
     four memories — they appeared only after leaving and coming back. */
  const memoryVersion = useMemo(() => {
    let n = 0;
    for (const t of state.turns) {
      if (TERMINAL.includes(t.status)) n += 1;
      for (const c of t.toolCalls)
        if ((c.name === 'remember' || c.name === 'forget_memory') && c.status !== 'running') n += 1000;
    }
    return n;
  }, [state.turns]);

  /* Pages the web tools searched or opened in this conversation, newest
     first. An opened page outranks a search result for the same address. */
  const conversationLinks = useMemo(() => {
    const seen = new Map<string, { title: string; url: string; opened: boolean }>();
    for (const t of [...state.turns].reverse()) {
      for (const c of [...t.toolCalls].reverse()) {
        for (const l of c.links ?? []) {
          const opened = c.name === 'fetch_url';
          const prev = seen.get(l.url);
          if (!prev) seen.set(l.url, { title: l.title, url: l.url, opened });
          else if (opened && !prev.opened) seen.set(l.url, { title: l.title || prev.title, url: l.url, opened });
        }
      }
    }
    return [...seen.values()];
  }, [state.turns]);

  /* Whether every turn is traced. Read once per conversation: it is a global
     setting and the Trace control only needs to know whether to offer itself. */
  const [tracingOn, setTracingOn] = useState(false);
  const [watched, setWatched] = useState<Set<string>>(new Set());
  const [traceTurn, setTraceTurn] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [retryingAll, setRetryingAll] = useState<{ done: number; total: number } | null>(null);
  const [dismissedDrift, setDismissedDrift] = useState<Set<string>>(new Set());
  useEffect(() => {
    api
      .settings()
      .then((d) => setTracingOn(d.stored?.['diagnostics.trace'] === '1'))
      .catch(() => setTracingOn(false));
  }, [state.id]);

  /* Code runs are stored per turn, but a history read doesn't carry them — so
     a reopened conversation lost every run it had made. For finished turns
     that show no live runs, ask the backend what ran. Only the latest turns,
     since each is its own request. */
  const [historyRuns, setHistoryRuns] = useState<Record<string, HistoryRun[]>>({});
  /* Turns already asked about, for this conversation. The effect below runs on
     every token of a streaming reply; without this it threw away the answers
     in flight and asked again for every finished turn — up to thirty requests
     per token, for the whole length of the reply. */
  const askedRuns = useRef<{ conversation: string | null; ids: Set<string> }>({ conversation: null, ids: new Set() });
  useEffect(() => {
    setHistoryRuns({});
    askedRuns.current = { conversation: state.id, ids: new Set() };
  }, [state.id]);
  useEffect(() => {
    const asked = askedRuns.current;
    const conversation = state.id;
    const candidates = state.turns
      .slice(-HISTORY_RUN_TURNS)
      .filter((t) => TERMINAL.includes(t.status) && t.executions.length === 0 && !asked.ids.has(t.id));
    if (candidates.length === 0) return;
    for (const t of candidates) asked.ids.add(t.id);
    Promise.all(
      candidates.map((t) =>
        api
          .executions(t.id)
          .then((d: { executions?: HistoryRun[] }) => [t.id, d.executions ?? []] as const)
          .catch(() => [t.id, [] as HistoryRun[]] as const),
      ),
    ).then((pairs) => {
      // Still the same conversation? Then the answers are still wanted.
      if (askedRuns.current.conversation === conversation) {
        setHistoryRuns((prev) => ({ ...prev, ...Object.fromEntries(pairs) }));
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.turns]);

  /* One at a time on purpose: the backend already serialises model work per
     conversation, so firing every retry at once only queues behind itself, and
     sequential gives the counter something honest to report. */
  /* A retry is a new turn that names the failed one; the failed one stays
     failed for the record. Offering Retry on it again only made duplicates. */
  const retried = useMemo(() => new Set(state.turns.map((t) => t.retryOf).filter(Boolean) as string[]), [state.turns]);
  /* Continue picks up a task that stopped at its step limit. Only on the
     latest turn: once anything follows it, the checkpoint is out of date. */
  const lastTurnId = state.turns[state.turns.length - 1]?.id;
  const [continued, setContinued] = useState<Set<string>>(() => new Set());
  const carryOn = async (turnId: string) => {
    if (!onContinue) return;
    setContinued((s) => new Set(s).add(turnId));
    try {
      await onContinue(turnId);
    } catch {
      setContinued((s) => {
        const next = new Set(s);
        next.delete(turnId);
        return next;
      });
    }
  };
  const retryableFailed = state.turns.filter(
    (t) => t.status === 'failed' && t.error?.retryable !== false && !retried.has(t.id),
  );
  const retryAll = async () => {
    const targets = [...retryableFailed];
    setRetryingAll({ done: 0, total: targets.length });
    for (const [i, turn] of targets.entries()) {
      try {
        await onRetry(turn.id);
      } catch {
        /* one failure must not stop the batch */
      }
      setRetryingAll({ done: i + 1, total: targets.length });
    }
    setRetryingAll(null);
  };

  const [copyFailed, setCopyFailed] = useState<string | null>(null);
  const copyReply = async (turnId: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      // Permission-gated, and refused in some windows. Silence read as
      // "copied" and left an empty clipboard to paste.
      setCopyFailed(turnId);
      return;
    }
    setCopyFailed(null);
    setCopied(turnId);
    window.setTimeout(() => setCopied((c) => (c === turnId ? null : c)), 1600);
  };

  /* A focused retry is a new turn like any other retry; the reply it replaces
     stays in the transcript, so the two can be compared. */
  const retry = async (turnId: string, { focused = false }: { focused?: boolean } = {}) => {
    const send = focused ? onRetryFocused : onRetry;
    if (!send) return;
    setRetrying(turnId);
    try {
      await send(turnId);
    } catch (e) {
      setComposerError(e instanceof Error ? `Retry failed: ${e.message}` : 'Retry failed.');
    } finally {
      setRetrying(null);
    }
  };

  /* The most recent reply that is actually sectioned drives the Plan rail.
     Scanning backwards rather than taking the last turn means a short
     follow-up ("thanks") doesn't tear down the plan you are working through. */
  const outline = useMemo(() => {
    for (let i = state.turns.length - 1; i >= 0; i--) {
      const turn = state.turns[i];
      if (!turn.assistantText) continue;
      const items = extractOutline(turn.assistantText, turn.id);
      if (hasStructure(items)) return items;
    }
    return [];
  }, [state.turns]);

  /* Scrolls the transcript explicitly rather than calling scrollIntoView.
     scrollIntoView picks its own scroll container, and here it picked one that
     never moved — the jump silently did nothing. Walking up to the element
     that actually overflows and setting scrollTop is unambiguous. */
  /* The transcript used to open at its first message and never move: a long
     chat showed its oldest turn, and a new reply streamed in below the fold.
     It now opens at the end and follows new text — unless the person has
     scrolled up to read, which must not be yanked away from them. */
  const transcriptRef = useRef<HTMLDivElement>(null);
  const followEnd = useRef(true);
  /* Streaming text is followed in one glide (motionKit's follower) rather
     than a jump per word. Opening a chat still lands at its end at once.
     While the glide runs, only a scroll UP is the person reading back. */
  const follower = useRef<ReturnType<typeof createFollower> | null>(null);
  const lastTop = useRef(0);
  const onTranscriptScroll = () => {
    const el = transcriptRef.current;
    if (!el) return;
    const up = el.scrollTop < lastTop.current - 2;
    lastTop.current = el.scrollTop;
    if (follower.current?.running() && !up) return;
    followEnd.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
    if (!followEnd.current) follower.current?.stop();
  };
  useLayoutEffect(() => {
    followEnd.current = true;
    const el = transcriptRef.current;
    follower.current?.stop();
    follower.current = el ? createFollower(el, () => followEnd.current) : null;
    follower.current?.jump();
  }, [state.id]);
  useLayoutEffect(() => {
    if (followEnd.current) follower.current?.follow();
  }, [state.turns]);
  /* Some of a turn arrives after its render: the run rows fetched afterwards,
     a footer that appears once the turn settles, an image that loads. Measured
     on a 14-turn chat, that left the view 56px short of the end. Follow those
     too, under the same rule. */
  const onHome = !state.id || state.turns.length === 0;
  useEffect(() => {
    const el = transcriptRef.current;
    if (!el || typeof MutationObserver === 'undefined') return;
    if (!follower.current) follower.current = createFollower(el, () => followEnd.current);
    const stick = () => {
      if (followEnd.current) follower.current?.follow();
    };
    const observer = new MutationObserver(stick);
    observer.observe(el, { childList: true, subtree: true, characterData: true });
    el.addEventListener('load', stick, true);         // images: `load` doesn't bubble, but it captures
    return () => {
      observer.disconnect();
      el.removeEventListener('load', stick, true);
    };
  }, [state.id, onHome]);

  const jumpToSection = (id: string) => {
    const target = document.getElementById(id);
    if (!target) return;

    let scroller = target.parentElement;
    while (scroller && scroller.scrollHeight <= scroller.clientHeight) {
      scroller = scroller.parentElement;
    }
    if (!scroller) return;

    const delta = target.getBoundingClientRect().top - scroller.getBoundingClientRect().top;
    scroller.scrollTo({ top: scroller.scrollTop + delta, behavior: 'smooth' });
  };

  // The palette is open purely as a function of the draft's shape — "/"
  // plus an optional filter fragment with no space yet. Typing a space (or
  // anything past the trigger) reads as "the user is writing a real
  // message that happens to start with /", so it closes.
  const paletteOpen = /^\/[^\s]*$/.test(draft);
  const paletteFilter = paletteOpen ? draft.slice(1) : '';

  /* The draft and chips are cleared before the request so a second Enter in
     the same tick has nothing to send, and handed back if the send fails —
     a failed send must never swallow what was typed. */
  const submit = async () => {
    const text = draft.trim();
    if (!text || uploading || sendingRef.current) return;
    if (failedUpload) {
      // The red chip was the only sign it hadn't uploaded, and Send cleared
      // it: the message went without the file the person meant to include.
      setComposerError(`${failedUpload.name} didn't upload. Remove it or attach it again before sending.`);
      return;
    }
    sendingRef.current = true;
    followEnd.current = true;                         // your own message is always shown
    // The first message from home swaps the home composer for the chat's;
    // the one you were typing in is unmounted and focus fell to <body>.
    refocusAfterSend.current = document.activeElement === inputRef.current;
    const sent = attachments;
    const ids = sent.filter((a) => a.status === 'ready' && a.id).map((a) => a.id as string);
    const spoken = voice.meta;
    setDraft('');
    setAttachments([]);
    setComposerError(null);
    try {
      await onSend(text, ids, spoken);
      voice.clear();
      setSentFiles((list) => [
        ...list,
        ...sent.filter((a) => a.status === 'ready' && a.id).map((a) => ({ id: a.id as string, name: a.name, kind: '' })),
      ]);
    } catch (e) {
      setDraft(text);
      setAttachments(sent);
      setComposerError(e instanceof Error ? `Couldn't send: ${e.message}` : "Couldn't send that message.");
    } finally {
      sendingRef.current = false;
    }
  };

  const runCommand = (command: SlashCommand) => {
    if (command.id === 'find') {
      setDraft('');
      onOpenSearch();
      return;
    }
    setDraft(command.template ?? '');
    setPaletteActiveIndex(0);
    focusComposer();
  };

  const isHome = !state.id || state.turns.length === 0;
  useEffect(() => {
    if (!isHome && refocusAfterSend.current) {
      refocusAfterSend.current = false;
      focusComposer();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isHome]);

  /* A lead-in from the Tools menu or a starter card replaces an empty draft
     and is prepended to one that has text, so choosing one never throws away
     what was typed. The starter cards used to replace it outright. */
  const insertLeadIn = (text: string) => {
    setDraft((d) => (d.trim() ? `${text}${d}` : text));
    focusComposer();
  };

  const paletteMatches = paletteOpen
    ? SLASH_COMMANDS.filter((c) => c.label.toLowerCase().includes(paletteFilter.trim().toLowerCase()))
    : [];
  const activeCommand = paletteMatches[paletteActiveIndex];

  const composer = (
    <div className={mergeClasses(styles.composerWrap, isHome && styles.composerWrapHome)}>
      <div className={mergeClasses(styles.composer, isHome && styles.composerHome)}>
        {paletteOpen && (
          <CommandPalette
            id={paletteId}
            filter={paletteFilter}
            activeIndex={paletteActiveIndex}
            onActiveIndexChange={setPaletteActiveIndex}
            onSelect={runCommand}
          />
        )}
        {attachments.length > 0 && (
          <TagGroup
            aria-label="Attached files"
            size="small"
            onDismiss={(_, d) => removeAttachment(d.value as string)}
          >
            {attachments.map((a) => (
              <Tooltip
                key={a.localId}
                content={a.status === 'failed' ? a.error ?? 'Upload failed' : a.name}
                relationship="description"
              >
                <Tag
                  value={a.localId}
                  dismissible
                  dismissIcon={{ 'aria-label': `Remove ${a.name}` }}
                  className={a.status === 'failed' ? styles.failedTag : undefined}
                  media={
                    a.status === 'uploading' ? (
                      <Spinner size="extra-tiny" />
                    ) : a.status === 'failed' ? (
                      <WarningRegular />
                    ) : (
                      <img src={fileIcon('', a.name)} alt="" aria-hidden="true" className={styles.tagIcon} />
                    )
                  }
                >
                  {a.name}
                </Tag>
              </Tooltip>
            ))}
          </TagGroup>
        )}
        <Textarea
          ref={inputRef}
          value={draft}
          dir="auto"
          aria-label="Message"
          // The "/" menu is announced as a list whose highlighted entry the
          // screen reader follows; it was a purely visual highlight.
          aria-autocomplete="list"
          aria-controls={paletteOpen && paletteMatches.length ? paletteId : undefined}
          aria-activedescendant={paletteOpen && activeCommand ? `${paletteId}-${activeCommand.id}` : undefined}
          onChange={(_, data) => setDraft(data.value)}
          onKeyDown={(e) => {
            // Enter that confirms an IME candidate (Chinese, Japanese, Korean
            // input) is part of typing, not a request to send half a word.
            if (e.nativeEvent.isComposing || e.keyCode === 229) return;
            if (paletteOpen) {
              const matches = SLASH_COMMANDS.filter((c) => c.label.toLowerCase().includes(paletteFilter.trim().toLowerCase()));
              if (e.key === 'ArrowDown') {
                e.preventDefault();
                setPaletteActiveIndex((i) => (i + 1) % Math.max(matches.length, 1));
                return;
              }
              if (e.key === 'ArrowUp') {
                e.preventDefault();
                setPaletteActiveIndex((i) => (i - 1 + matches.length) % Math.max(matches.length, 1));
                return;
              }
              if (e.key === 'Enter' && matches[paletteActiveIndex]) {
                e.preventDefault();
                runCommand(matches[paletteActiveIndex]);
                return;
              }
              if (e.key === 'Escape') {
                e.preventDefault();
                setDraft('');
                return;
              }
            }
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder={state.id ? (isHome ? 'Ask anything…' : 'Ask anything… (try / for commands)') : 'Start a new chat to begin…'}
          resize="none"
          appearance="filled-lighter"
          className={isHome ? styles.textareaHome : undefined}
          disabled={!state.id}
        />
        <ComposerActions
          canSend={!!state.id && !!draft.trim() && !uploading && !failedUpload}
          onSend={submit}
          onAttach={attach}
          attachDisabledReason={
            !state.id
              ? 'Start a chat to attach files'
              : state.incognito
                ? 'Attachments are stored on disk, so they are unavailable in an incognito chat'
                : undefined
          }
          running={!!runningTurn}
          onStop={() => {
            for (const t of inFlight) onCancel(t.id).catch(() => undefined);
          }}
          onInsert={insertLeadIn}
          onOpenToolSettings={onOpenToolSettings}
          size={isHome ? 'large' : 'medium'}
          voice={
            <>
              <MicButton phase={voice.phase} onClick={voice.toggle} large={isHome} disabled={!state.id} />
              <ReadAloudButton on={readAloud.on} onToggle={readAloud.toggle} large={isHome} />
            </>
          }
          extras={
            isHome ? (
              <>
                <PrivacyBadge />
                <ModelPicker onManage={onManageModels} />
              </>
            ) : undefined
          }
        />
      </div>
      <HeardBar voice={voice} />
      {composerError && (
        <MessageBar intent="error" layout="multiline" className={styles.composerHint}>
          <MessageBarBody>{composerError}</MessageBarBody>
        </MessageBar>
      )}
      {!isHome && (
        <div className={styles.composerHint}>
          <Text size={100}>Enter to send · Shift+Enter for new line</Text>
          <div className={styles.composerHintSpacer} />
          <PrivacyBadge />
          <ModelPicker onManage={onManageModels} />
        </div>
      )}
    </div>
  );

  const topBar = (
    <TopBar
      title={conversationTitle}
      home={isHome}
      onOpenSearch={onOpenSearch}
      contextOpen={contextOpen}
      onToggleContext={onToggleContext}
      incognito={state.incognito}
      onEndIncognito={onEndIncognito}
      onRename={state.id ? onRenameConversation : undefined}
      onStartIncognito={onStartIncognito}
      onDelete={state.id ? onDeleteConversation : undefined}
      railCollapsed={railCollapsed}
      onExpandRail={onExpandRail}
    />
  );

  const body =
    isHome ? (
      <div className={styles.root}>
        {topBar}
        <ChatHome
          accountName={accountName}
          resumeTitle={resumeTitle}
          onResume={onResume}
          onPickSuggestion={insertLeadIn}
          disabled={!state.id}
          composer={composer}
        />
      </div>
    ) : (
      <div className={styles.root}>
        {topBar}
        <div className={styles.transcript} ref={transcriptRef} onScroll={onTranscriptScroll}>
          {retryableFailed.length > 1 && (
            <MessageBar intent="warning" layout="multiline" className={styles.retryAll}>
              <MessageBarBody>
                <MessageBarTitle>{retryableFailed.length} replies failed</MessageBarTitle>
                {retryingAll ? `Retrying ${retryingAll.done} of ${retryingAll.total}…` : 'They can be retried together, one after another.'}
              </MessageBarBody>
              <MessageBarActions>
                <Button size="small" icon={<ArrowClockwiseRegular />} disabled={!!retryingAll} onClick={retryAll}>
                  Retry all
                </Button>
              </MessageBarActions>
            </MessageBar>
          )}
          {state.turns.map((t) => (
            <div key={t.id} className={mergeClasses(styles.turn, 'pmx-turn')}>
              <div className={styles.assistantRow}>
                <Avatar size={28} name={accountName ?? 'You'} color="colorful" aria-hidden="true" />
                <div className={styles.assistantBody}>
                  <div className={styles.messageHead}>
                    <Body1Strong>You</Body1Strong>
                    {t.createdAt > 0 && <Caption1 className={styles.messageTime}>{messageStamp(t.createdAt)}</Caption1>}
                  </div>
                  <Body1 className={styles.userText} dir="auto">
                    {t.userText}
                  </Body1>
                </div>
              </div>

              {/* Queued turns get the row too: a follow-up sent while a reply
                  is still running used to show nothing under it, so waiting
                  behind the other reply looked like being ignored. It now
                  says "Queued…" and counts, until it starts. */}
              <div className={styles.assistantRow}>
                <Avatar size={28} name="Primnox" icon={<PrimnoxMark size={16} />} color="brand" aria-label="Primnox" />
                <div className={styles.assistantBody}>
                  <div className={styles.messageHead}>
                    <Body1Strong>Primnox</Body1Strong>
                    {t.createdAt > 0 && <Caption1 className={styles.messageTime}>{messageStamp(t.createdAt)}</Caption1>}
                  </div>

                  {/* Everything the runtime reported about the turn, in the
                      order the CRT TurnBlock established: evidence and
                      process first, the answer last. Reading the reply
                      before the tool calls that produced it inverts cause
                      and effect. Each of these was populated on every turn
                      and rendered on none of them after the rewrite. */}
                  <PrivacyMirror items={t.privacyScrub} />
                  <Reasoning thinking={t.thinking} live={!TERMINAL.includes(t.status)} />
                  {t.plan && <PlanNote plan={t.plan} />}
                  {t.permissions.map((p) => (
                    <PermissionPrompt key={p.id} request={p} onResolve={api.resolvePermission} />
                  ))}
                  {t.questions.map((q) => (
                    <QuestionPrompt key={q.id} question={q} onAnswer={api.resolvePermission} />
                  ))}
                  {/* Desktop tools are left out of the generic rows because
                      each already appears in its window's timeline — as an
                      action against the thing it touched, which a bare
                      `type_into` row cannot say. */}
                  {t.computer.map((s) => (
                    <ComputerTimeline
                      key={s.id}
                      session={s}
                      onTakeBack={state.id ? takeBackFor(state.id) : undefined}
                    />
                  ))}
                  {(t.recordings ?? []).map((r) => (
                    <div key={r.assetId} className={styles.recording}>
                      <VideoClipRegular />
                      <Link onClick={() => setPreview({ id: r.assetId, name: r.name })}>
                        Screen recording · {Math.floor(r.seconds / 60)}:{String(Math.round(r.seconds % 60)).padStart(2, '0')}
                      </Link>
                      <SaveToMenu name={r.name} onSave={async (folder) => (await api.saveAsset(r.assetId, folder)).saved} />
                    </div>
                  ))}
                  {t.toolCalls
                    .filter((c) => !COMPUTER_TOOLS.has(c.name))
                    .map((c, i) => (
                      <ToolCallRow key={`${c.name}-${i}`} call={c} />
                    ))}
                  {t.executions.map((x) => (
                    <ExecutionRun
                      key={x.id}
                      execution={x}
                      onOpenArtifact={(id, name) => setPreview({ id, name })}
                      onSaveArtifact={async (id, _name, folder) => (await api.saveAsset(id, folder)).saved}
                    />
                  ))}
                  {(historyRuns[t.id] ?? []).map((run) => (
                    <div key={run.id} className={mergeClasses(styles.runRow, run.status === 'failed' && styles.runFailed)}>
                      <Caption1>
                        {run.runtime} run · {RUN_STATUS[run.status] ?? run.status}
                        {run.exit_code != null ? ` · exit ${run.exit_code}` : ''}
                        {run.backend ? ` · ${run.backend}` : ''}
                      </Caption1>
                    </div>
                  ))}
                  <AssetChips assets={t.assets} onOpen={(id, name) => setPreview({ id, name })} />
                  {t.workspaces.map((w) => (
                    <CanvasBlock
                      key={w.id}
                      id={w.id}
                      title={w.title}
                      version={w.version}
                      pinned
                      onOpen={onOpenDocument ? () => onOpenDocument(w.id) : undefined}
                    />
                  ))}

                  {t.assistantText ? (
                    <>
                      <MarkdownMessage text={t.assistantText} turnId={t.id} streaming={!TERMINAL.includes(t.status)} />
                      {/* A reply cut short with Stop ended mid-word with
                          nothing to say so, before and after a reload. */}
                      {t.status === 'cancelled' && (
                        <Caption1 className={styles.stopped}>Stopped — this reply is incomplete.</Caption1>
                      )}
                    </>
                  ) : (
                    /* A failed turn has no text and never will — showing the
                       spinner next to its own error message left it
                       "Thinking…" forever. */
                    !t.error &&
                    (t.status === 'cancelled' ? (
                      <Caption1>Stopped before replying.</Caption1>
                    ) : (
                      !TERMINAL.includes(t.status) && (
                        <PendingStatus status={t.status} since={t.createdAt} waitingAhead={t.waitingAhead} progress={t.progress} />
                      )
                    ))
                  )}

                  {(t.notices ?? []).map((n, i) => (
                    <MessageBar key={`${n.code}-${i}`} intent="info" layout="multiline" className={styles.notice}>
                      <MessageBarBody>{n.message}</MessageBarBody>
                      {n.code === 'step_limit' && onContinue && t.id === lastTurnId && (
                        <MessageBarActions>
                          <Button size="small" icon={<PlayRegular />} disabled={continued.has(t.id)} onClick={() => carryOn(t.id)}>
                            Continue
                          </Button>
                        </MessageBarActions>
                      )}
                    </MessageBar>
                  ))}

                  {/* Non-blocking: the reply above stays as it is. The notice only
                      offers a second try held to the question; once a retry exists
                      (focused or not) it is out of date and goes. */}
                  {t.driftNotice && !dismissedDrift.has(t.id) && !retried.has(t.id) && (
                    <MessageBar intent="info" layout="multiline" className={styles.notice}>
                      <MessageBarBody>{t.driftNotice.message}</MessageBarBody>
                      <MessageBarActions>
                        {onRetryFocused && (
                          <Button
                            size="small"
                            icon={<ArrowClockwiseRegular />}
                            disabled={retrying === t.id}
                            onClick={() => retry(t.id, { focused: true })}
                          >
                            Retry focused
                          </Button>
                        )}
                        <Button
                          size="small"
                          appearance="subtle"
                          onClick={() => setDismissedDrift((prev) => new Set(prev).add(t.id))}
                        >
                          Dismiss
                        </Button>
                      </MessageBarActions>
                    </MessageBar>
                  )}

                  {/* layout="multiline" is load-bearing: provider errors are
                      full sentences, and MessageBar's default single-line
                      layout does not wrap them — it overflows the whole
                      transcript horizontally instead. */}
                  {t.error && (
                    <MessageBar intent="error" layout="multiline">
                      <MessageBarBody>
                        <MessageBarTitle>Couldn't complete that</MessageBarTitle>
                        {t.error.message ?? 'Something went wrong.'}
                      </MessageBarBody>
                      {/* Retry makes a new turn that references this one
                          (§5.2.3); an error the runtime marked
                          non-retryable gets no button, since pressing it
                          would only fail the same way. */}
                      {t.error.retryable !== false && !retried.has(t.id) && (
                        <MessageBarActions>
                          {t.error.code === 'step_limit' && onContinue && t.id === lastTurnId && (
                            <Button size="small" icon={<PlayRegular />} disabled={continued.has(t.id)} onClick={() => carryOn(t.id)}>
                              Continue
                            </Button>
                          )}
                          <Button
                            size="small"
                            icon={<ArrowClockwiseRegular />}
                            disabled={retrying === t.id}
                            onClick={() => retry(t.id)}
                          >
                            Retry
                          </Button>
                        </MessageBarActions>
                      )}
                    </MessageBar>
                  )}

                  <div className={styles.turnFooter}>
                    {copyFailed === t.id && (
                      <Caption1 role="status">Couldn't copy — select the text and copy it instead.</Caption1>
                    )}
                    {t.assistantText && TERMINAL.includes(t.status) && (
                      <Tooltip content={copied === t.id ? 'Copied' : 'Copy reply'} relationship="label">
                        <Button
                          size="small"
                          appearance="subtle"
                          icon={copied === t.id ? <CheckmarkRegular /> : <CopyRegular />}
                          onClick={() => copyReply(t.id, t.assistantText)}
                        />
                      </Tooltip>
                    )}
                    {(tracingOn || watched.has(t.id)) && (
                      <Tooltip content="What happened in this turn, step by step" relationship="description">
                        <Button size="small" appearance="subtle" icon={<DocumentSearchRegular />} onClick={() => setTraceTurn(t.id)}>
                          Trace
                        </Button>
                      </Tooltip>
                    )}
                    {!tracingOn && !watched.has(t.id) && !TERMINAL.includes(t.status) && (
                      <Tooltip content="Record a trace of this turn while it runs" relationship="description">
                        <Button
                          size="small"
                          appearance="subtle"
                          icon={<RecordRegular />}
                          onClick={() =>
                            api
                              .watchTrace(t.id)
                              .then(() => setWatched((w) => new Set(w).add(t.id)))
                              .catch(() => undefined)
                          }
                        >
                          Record trace
                        </Button>
                      </Tooltip>
                    )}
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
        {composer}
      </div>
    );

  return (
    <div className={styles.frame}>
      {body}
      <AnimatePresence>
      {contextOpen && !isHome && contextOverlay && (
        <motion.div key="scrim" className={styles.panelScrim} onClick={onToggleContext} aria-hidden="true"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={FADE} />
      )}
      {contextOpen && !isHome && (
        <div className={contextOverlay ? styles.panelOverlay : undefined} style={contextOverlay ? undefined : { display: 'contents' }}>
          <ContextPanel
            conversationId={state.id}
            conversationTitle={conversationTitle}
            turnCount={state.turns.length}
            memoryVersion={memoryVersion}
            incognito={state.incognito}
            files={conversationFiles}
            links={conversationLinks}
            onOpenFile={(id, name) => setPreview({ id, name })}
            onOpenMemory={onOpenMemory}
            outline={outline}
            onJump={jumpToSection}
            onClose={onToggleContext}
          />
        </div>
      )}
      </AnimatePresence>
      <FilePreviewDialog target={preview} onClose={() => setPreview(null)} />
      <TraceDialog turnId={traceTurn} onClose={() => setTraceTurn(null)} />
    </div>
  );
}
