import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  MessageBarTitle,
  Tag,
  TagGroup,
  Textarea,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { ArrowClockwiseRegular, CheckmarkRegular, ChevronLeftRegular, ChevronRightRegular, CopyRegular, DocumentSearchRegular, EditRegular, RecordRegular, WarningRegular } from '@fluentui/react-icons';
import { STATUS_COPY, formatElapsed, useElapsed, GooSpinner, QueuedLoader, TurnLoader, busyButtonClass } from '@primnox/ui';

import { api, type ConversationState } from '../../lib/crs';
import { CanvasBlock } from '../CanvasBlock';
import { ChatHome } from '../ChatHome';
import { ComposerActions } from '../ComposerActions';
import { FilePreviewDialog, type PreviewTarget } from '../FilePreviewDialog';
import { fileIcon } from '../fileIcons';
import { MarkdownMessage } from '../MarkdownMessage';
import { extractOutline, hasStructure } from '@primnox/ui';
import { CommandPalette, SLASH_COMMANDS, type SlashCommand } from '../CommandPalette';
import { ContextPanel } from '../ContextPanel';
import { ModelPicker } from '../ModelPicker';
import { PrivacyBadge } from '../PrivacyBadge';
import { TopBar } from '../TopBar';
import { useElementWidth } from '../useWidth';
import { TraceDialog } from '../TraceDialog';
import { SecretCard } from '../SecretCard';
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
/* A turn sent in the last few seconds springs in (styles/motion.css); the
   history of a chat being opened does not, or every chat you switched to
   would arrive as a cascade of bubbles. */
const FRESH_MS = 8000;
const isFresh = (createdAt: number) => createdAt > 0 && Date.now() - createdAt < FRESH_MS;

function PendingStatus({ status, since, waitingAhead = 0, task }: {
  status: string; since: number; waitingAhead?: number; task?: { step: number; maxSteps: number } | null;
}) {
  const styles = useStyles();
  const seconds = useElapsed(since, true);
  /* Waiting for a free slot on the local model is said as such, with the
     length of the line: "Thinking…" there was the one state where nothing at
     all was happening yet. */
  const label = waitingAhead > 0
    ? `Waiting for the local model · ${waitingAhead} ${waitingAhead === 1 ? 'reply' : 'replies'} ahead`
    : task
      ? `Background task · ${STATUS_COPY[status] ?? 'Working'} · step ${task.step} of ${task.maxSteps}`
      : `${STATUS_COPY[status] ?? 'Working'}…`;
  return (
    <div className={styles.pending}>
      {/* Each stage has its own loader (Q2, G1b, T4, R1 from the user's picks). */}
      {waitingAhead > 0 ? <QueuedLoader /> : <TurnLoader status={status} />}
      <Caption1 aria-live="polite">{label}</Caption1>
      {seconds > 0 && (
        <Caption1 aria-hidden="true" className={styles.elapsed}>{formatElapsed(seconds)}</Caption1>
      )}
    </div>
  );
}

const useStyles = makeStyles({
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
  /* Turns are spaced well apart and the two halves of a turn closer
     together, so each exchange reads as one unit. At 16px between turns and
     12px within one, the transcript was an even column of text with nothing
     to say where one question ended and the next began. */
  transcript: {
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
    padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalXXXL}`,
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXXXL,
  },
  // A phone-width window keeps its width for the words, not for margins.
  transcriptNarrow: { padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalM}`, gap: tokens.spacingVerticalXXL },
  turn: {
    maxWidth: '680px',
    width: '100%',
    marginLeft: 'auto',
    marginRight: 'auto',
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXL,
  },
  /* Your words in a bubble on the right, the reply as plain text across the
     column — the user chose this over the reference's rows (2026-11-22),
     where an avatar, name and time headed every message on both sides, so
     nothing told what you said apart from what came back.
     Fluent v9 has no chat-bubble primitive; this is built from its tokens:
     the composer's own surface (what you typed it in), a hairline, and the
     radius ramp. pre-wrap keeps your line breaks, and the bubble may run to
     85% of the column, so a long message is not squeezed. */
  userRow: { display: 'flex', justifyContent: 'flex-end', alignItems: 'flex-start', gap: tokens.spacingHorizontalXS },
  editButton: { marginTop: tokens.spacingVerticalXS, color: tokens.colorNeutralForeground3 },
  editBox: { width: '85%', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  editActions: { display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  versions: { display: 'inline-flex', alignItems: 'center', gap: tokens.spacingHorizontalXXS },
  replaceError: { color: tokens.colorPaletteRedForeground1 },
  userBubble: {
    maxWidth: '85%',
    minWidth: 0,
    boxSizing: 'border-box',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalL}`,
    borderRadius: tokens.borderRadius3XLarge,
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: `inset 0 0 0 ${tokens.strokeWidthThin} ${tokens.colorNeutralStroke2}`,
  },
  userText: { display: 'block', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', color: tokens.colorNeutralForeground1 },
  // Who said what, for a screen reader: there are no visible names any more.
  speaker: {
    position: 'absolute',
    width: '1px',
    height: '1px',
    margin: '-1px',
    overflow: 'hidden',
    clip: 'rect(0 0 0 0)',
    whiteSpace: 'nowrap',
  },
  messageTime: { color: tokens.colorNeutralForeground3, marginLeft: tokens.spacingHorizontalXS },
  assistantBody: { position: 'relative', minWidth: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  assistantText: { whiteSpace: 'pre-wrap' },
  pending: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  elapsed: { color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums' },
  composerWrap: { padding: `0 ${tokens.spacingHorizontalXXXL} ${tokens.spacingVerticalL}` },
  composerWrapNarrow: { padding: `0 ${tokens.spacingHorizontalM} ${tokens.spacingVerticalM}` },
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
    /* Focus is the whole field's, so it shows on the card: Fluent's own focus
       colour for inputs, around the card rather than as the Textarea's
       underline, which drew a line across the middle of the card above the
       buttons (and was already hidden on home). */
    ':focus-within': { border: `1px solid ${tokens.colorCompoundBrandStroke}` },
  },
  textarea: { '::after': { display: 'none' } },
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
    margin: `${tokens.spacingVerticalS} auto 0`,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: `0 ${tokens.spacingHorizontalXS}`,
    color: tokens.colorNeutralForeground3,
  },
  composerError: { maxWidth: '680px', margin: `${tokens.spacingVerticalS} auto 0` },
  composerHintGap: { display: "flex", alignItems: "center", gap: tokens.spacingHorizontalM },
  tagIcon: { width: '16px', height: '16px' },
  /* Copy, trace and the time, in one quiet row under the reply. The copy
     icon used to sit alone on its own line under every message. */
  turnFooter: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXXS,
    minHeight: '24px',
    marginLeft: `calc(-1 * ${tokens.spacingHorizontalXS})`,
    color: tokens.colorNeutralForeground3,
  },
  /* flexShrink 0: in the scrolling transcript column, MessageBar's
     overflow: hidden let flexbox squash it to one line, and Retry all hung
     outside the bar, on top of the first message. */
  retryAll: { maxWidth: '680px', width: '100%', marginLeft: 'auto', marginRight: 'auto', flexShrink: 0 },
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
  /* A correction sent from the computer-use panel while the turn worked. */
  noteRow: { color: tokens.colorNeutralForeground3 },
});

const NOTE_FATE: Record<string, string> = {
  pending: 'on its way',
  delivered: 'read before the next step',
  missed: 'sent as a new message',
};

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
  onCancel,
  onRetry,
  onRetryFocused,
  onRegenerate,
  onEdit,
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
  onOpenLesson,
  notice,
}: {
  state: ConversationState;
  conversationTitle: string;
  onSend: (text: string, assetIds?: string[]) => Promise<void>;
  onCancel: (turnId: string) => Promise<unknown>;
  onRetry: (turnId: string) => Promise<unknown>;
  /* Same question again, held to what was asked. Optional: without it the
     drift notice still shows but offers no focused retry. */
  onRetryFocused?: (turnId: string) => Promise<unknown>;
  /* The latest exchange again, or with the message edited. Each makes a new
     turn that replaces it; the old one stays, as an earlier version. */
  onRegenerate?: (turnId: string) => Promise<unknown>;
  onEdit?: (turnId: string, text: string) => Promise<unknown>;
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
  /** Open Study on a lesson about `topic` (a chat's "Open as a lesson"). */
  onOpenLesson?: (topic: string) => void;
  /** A message about this window rather than this chat (another chat failed
      to open), shown under the top bar. */
  notice?: React.ReactNode;
}) {
  const styles = useStyles();
  /* Sized by the chat's own width, not the window's: the rail and the context
     panel both take from it. */
  const frameRef = useRef<HTMLDivElement>(null);
  const frameWidth = useElementWidth(frameRef);
  const narrow = frameWidth < 640;
  const [draft, setDraft] = useState('');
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
  // The quick-ask shortcut (App.tsx) asks for the cursor here.
  useEffect(() => {
    const onFocus = () => focusComposer();
    window.addEventListener('pnx-focus-composer', onFocus);
    return () => window.removeEventListener('pnx-focus-composer', onFocus);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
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
  // How each turn's Study offer was answered here. An offer only shows on the
  // latest turn: moving on without opening it counts as a no (study/chat_offers.py).
  const [studyAnswers, setStudyAnswers] = useState<Record<string, 'opened' | 'declined'>>({});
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
  /* Versions. A regenerated or edited turn replaces the one before it; the
     chain root -> ... -> newest is shown as one exchange with a "2 / 3"
     switcher, newest first. Only the newest of the last exchange can be
     replaced again (the backend refuses anything else). */
  const shownTurns = useMemo(() => {
    const byId = new Map(state.turns.map((t) => [t.id, t]));
    const replaced = new Set(state.turns.map((t) => t.replaces?.turnId).filter(Boolean) as string[]);
    const out: { head: string; chain: typeof state.turns }[] = [];
    for (const t of state.turns) {
      if (replaced.has(t.id)) continue;
      const chain = [t];
      const seen = new Set([t.id]);
      let prev = t.replaces ? byId.get(t.replaces.turnId) : undefined;
      while (prev && !seen.has(prev.id)) {
        chain.unshift(prev);
        seen.add(prev.id);
        prev = prev.replaces ? byId.get(prev.replaces.turnId) : undefined;
      }
      out.push({ head: t.id, chain });
    }
    return out;
  }, [state.turns]);
  const [versionPick, setVersionPick] = useState<Record<string, number>>({});
  const [editing, setEditing] = useState<{ turnId: string; text: string } | null>(null);
  const [replacing, setReplacing] = useState<string | null>(null);
  const [replaceError, setReplaceError] = useState<{ turnId: string; message: string } | null>(null);
  const replaceTurn = async (turnId: string, run: () => Promise<unknown>) => {
    setReplacing(turnId);
    setReplaceError(null);
    try {
      await run();
      setEditing(null);
    } catch (e) {
      setReplaceError({ turnId, message: e instanceof Error ? e.message : 'That did not go through. Try again.' });
    } finally {
      setReplacing(null);
    }
  };

  const retried = useMemo(() => new Set(state.turns.map((t) => t.retryOf).filter(Boolean) as string[]), [state.turns]);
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
  const onTranscriptScroll = () => {
    const el = transcriptRef.current;
    if (el) followEnd.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  };
  useLayoutEffect(() => {
    followEnd.current = true;
  }, [state.id]);
  useLayoutEffect(() => {
    const el = transcriptRef.current;
    if (el && followEnd.current) el.scrollTop = el.scrollHeight;
  }, [state.id, state.turns]);
  /* Some of a turn arrives after its render: the run rows fetched afterwards,
     a footer that appears once the turn settles, an image that loads. Measured
     on a 14-turn chat, that left the view 56px short of the end. Follow those
     too, under the same rule. */
  const onHome = !state.id || state.turns.length === 0;
  useEffect(() => {
    const el = transcriptRef.current;
    if (!el || typeof MutationObserver === 'undefined') return;
    const stick = () => {
      if (followEnd.current) el.scrollTop = el.scrollHeight;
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
    setDraft('');
    setAttachments([]);
    setComposerError(null);
    try {
      await onSend(text, ids);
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

  /* The box grows with what is typed, up to Fluent's own cap for the size
     (260px), and scrolls past that. Fluent's Textarea does not grow: it held
     three lines whatever was pasted, so a long draft was edited through a
     slot with its first line cut off at the top. Re-measured when the width
     changes, since the same text wraps onto more lines in a narrower box. */
  useLayoutEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${el.scrollHeight}px`;
  }, [draft, frameWidth, isHome]);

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
    <div className={mergeClasses(styles.composerWrap, narrow && styles.composerWrapNarrow, isHome && styles.composerWrapHome)}>
      <div className={mergeClasses('pnx-composer', styles.composer, isHome && styles.composerHome)}>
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
                      <GooSpinner size="extra-tiny" />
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
          className={mergeClasses(styles.textarea, isHome && styles.textareaHome)}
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
          compact
          /* Privacy and model sit inside the composer on both screens. In a
             conversation they used to drop below it in 10px type beside the
             keyboard hint, so the same control moved and shrank between home
             and the first reply. */
          extras={
            <>
              <PrivacyBadge compact />
              <ModelPicker onManage={onManageModels} />
            </>
          }
        />
      </div>
      {composerError && (
        <MessageBar intent="error" layout="multiline" className={styles.composerError}>
          <MessageBarBody>{composerError}</MessageBarBody>
        </MessageBar>
      )}
      {/* A keyboard hint is noise on a phone-width window. */}
      {!isHome && !narrow && (
        <div className={styles.composerHint}>
          <Caption1>Enter to send · Shift+Enter for a new line</Caption1>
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
        {notice}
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
        {notice}
        <div className={mergeClasses(styles.transcript, narrow && styles.transcriptNarrow)} ref={transcriptRef} onScroll={onTranscriptScroll}>
          {retryableFailed.length > 1 && (
            <MessageBar intent="warning" layout="multiline" className={styles.retryAll}>
              <MessageBarBody>
                <MessageBarTitle>{retryableFailed.length} replies failed</MessageBarTitle>
                {retryingAll ? `Retrying ${retryingAll.done} of ${retryingAll.total}…` : 'They can be retried together, one after another.'}
              </MessageBarBody>
              <MessageBarActions>
                <Button size="small" className={busyButtonClass('retry', !!retryingAll)} icon={<ArrowClockwiseRegular />} disabled={!!retryingAll} onClick={retryAll}>
                  Retry all
                </Button>
              </MessageBarActions>
            </MessageBar>
          )}
          {shownTurns.map(({ head, chain }, position) => {
            const index = Math.min(versionPick[head] ?? chain.length - 1, chain.length - 1);
            const t = chain[index];
            const replaceable =
              position === shownTurns.length - 1 && index === chain.length - 1 && TERMINAL.includes(t.status);
            const isEditing = editing?.turnId === t.id;
            return (
            <div key={t.id} className={mergeClasses('pnx-turn', styles.turn)}>
              <div className={styles.userRow}>
                {isEditing ? (
                  <div className={styles.editBox}>
                    <Textarea
                      aria-label="Edit your message"
                      resize="vertical"
                      value={editing.text}
                      autoFocus
                      onChange={(_, d) => setEditing({ turnId: t.id, text: d.value })}
                      onKeyDown={(e) => {
                        if (e.key === 'Escape') setEditing(null);
                        if (e.key === 'Enter' && !e.shiftKey && onEdit && editing.text.trim()) {
                          e.preventDefault();
                          void replaceTurn(t.id, () => onEdit(t.id, editing.text));
                        }
                      }}
                    />
                    <div className={styles.editActions}>
                      <Caption1 className={styles.messageTime}>Sending replaces this exchange. The old one stays as version {chain.length}.</Caption1>
                      <Button size="small" appearance="secondary" onClick={() => setEditing(null)} disabled={replacing === t.id}>
                        Cancel
                      </Button>
                      <Button
                        size="small"
                        appearance="primary"
                        className={busyButtonClass('retry', replacing === t.id)}
                        disabled={!editing.text.trim() || editing.text.trim() === t.userText.trim() || replacing === t.id}
                        onClick={() => onEdit && void replaceTurn(t.id, () => onEdit(t.id, editing.text))}
                      >
                        Send
                      </Button>
                    </div>
                  </div>
                ) : (
                  <>
                    {replaceable && onEdit && (
                      <Tooltip content="Edit and send again" relationship="label">
                        <Button
                          size="small"
                          appearance="subtle"
                          className={styles.editButton}
                          icon={<EditRegular />}
                          onClick={() => setEditing({ turnId: t.id, text: t.userText })}
                        />
                      </Tooltip>
                    )}
                    <div className={mergeClasses('pnx-you', styles.userBubble, isFresh(t.createdAt) && 'pnx-bubble-in')}>
                      <span className={styles.speaker}>You:</span>
                      <Body1 className={styles.userText} dir="auto">
                        {t.userText}
                      </Body1>
                    </div>
                  </>
                )}
              </div>

              {/* Queued turns get the row too: a follow-up sent while a reply
                  is still running used to show nothing under it, so waiting
                  behind the other reply looked like being ignored. It now
                  says "Queued…" and counts, until it starts. */}
              <div className={isFresh(t.createdAt) ? 'pnx-reply-in' : undefined}>
                <div className={styles.assistantBody}>
                  <span className={styles.speaker}>Primnox:</span>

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
                  {(t.notes ?? []).map((n) => (
                    <Caption1 key={n.id} block className={styles.noteRow}>
                      You, while it worked: “{n.text}” · {NOTE_FATE[n.status] ?? n.status}
                    </Caption1>
                  ))}
                  {/* The steps hang on a thin liquid thread (fluid-surfaces.css). */}
                  {t.toolCalls.some((c) => !COMPUTER_TOOLS.has(c.name)) && (
                    <div className="pnx-thread">
                      {t.toolCalls
                        .filter((c) => !COMPUTER_TOOLS.has(c.name))
                        .map((c, i) => (
                          <ToolCallRow key={`${c.name}-${i}`} call={c} />
                        ))}
                    </div>
                  )}
                  {t.toolCalls
                    .flatMap((c) => (c.secret ? [c.secret] : []))
                    .map((x) => (
                      <SecretCard key={x.id} id={x.id} label={x.label} />
                    ))}
                  {t.executions.map((x) => (
                    <ExecutionRun
                      key={x.id}
                      execution={x}
                      onOpenArtifact={(id, name) => setPreview({ id, name })}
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
                    ) : t.status === 'completed' ? (
                      /* Finished, but with nothing at all to show: no text,
                         no steps, no files. Under the question there was only
                         a timestamp, which read as the reply failing to load.
                         A turn that only used tools is not this. */
                      !t.toolCalls.length &&
                      !t.computer.length &&
                      !t.executions.length &&
                      !t.assets.length &&
                      !t.workspaces.length &&
                      !t.permissions.length &&
                      !t.questions.length && <Caption1 className={styles.stopped}>Finished without writing a reply.</Caption1>
                    ) : (
                      !TERMINAL.includes(t.status) && (
                        <PendingStatus status={t.status} since={t.createdAt} waitingAhead={t.waitingAhead} task={t.taskProgress} />
                      )
                    ))
                  )}

                  {(t.notices ?? []).map((n, i) => {
                    // Study, reached from the chat (backend study/chat_offers.py).
                    if (n.code === 'study_open' || n.code === 'study_offer') {
                      if (!onOpenLesson || state.incognito) return null;
                      const answer = studyAnswers[t.id];
                      if (n.code === 'study_offer' && (answer === 'declined' || t.id !== state.turns[state.turns.length - 1]?.id)) return null;
                      const opened = n.code === 'study_open' || answer === 'opened';
                      return (
                        <MessageBar key={`${n.code}-${i}`} intent="info" layout="multiline" className={styles.notice} data-study-offer={n.code}>
                          <MessageBarBody>
                            {opened ? <>“{n.message}” is a lesson in Study.</> : <>This could be a lesson: “{n.message}”.</>}
                          </MessageBarBody>
                          <MessageBarActions>
                            <Button size="small" onClick={() => {
                              setStudyAnswers((a) => ({ ...a, [t.id]: 'opened' }));
                              if (state.id) void api.acceptChatOffer(state.id).catch(() => undefined);
                              onOpenLesson(n.message);
                            }}>
                              {opened ? 'Open in Study' : 'Open as a lesson'}
                            </Button>
                            {!opened && (
                              <Button size="small" appearance="transparent" onClick={() => {
                                setStudyAnswers((a) => ({ ...a, [t.id]: 'declined' }));
                                if (state.id) void api.declineChatOffer(state.id).catch(() => undefined);
                              }}>
                                Not now
                              </Button>
                            )}
                          </MessageBarActions>
                        </MessageBar>
                      );
                    }
                    return (
                      <MessageBar key={`${n.code}-${i}`} intent="info" layout="multiline" className={styles.notice}>
                        <MessageBarBody>{n.message}</MessageBarBody>
                      </MessageBar>
                    );
                  })}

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
                            className={busyButtonClass('retry', retrying === t.id)}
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
                          <Button
                            size="small"
                            icon={<ArrowClockwiseRegular />}
                            className={busyButtonClass('retry', retrying === t.id)}
                            disabled={retrying === t.id}
                            onClick={() => retry(t.id)}
                          >
                            Retry
                          </Button>
                        </MessageBarActions>
                      )}
                    </MessageBar>
                  )}

                  <div className={mergeClasses('pnx-turn-footer', styles.turnFooter)}>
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
                    {chain.length > 1 && (
                      <span className={styles.versions} role="group" aria-label="Versions of this exchange">
                        <Button
                          size="small"
                          appearance="subtle"
                          icon={<ChevronLeftRegular />}
                          aria-label="Earlier version"
                          disabled={index === 0}
                          onClick={() => setVersionPick((v) => ({ ...v, [head]: index - 1 }))}
                        />
                        <Caption1 aria-live="polite">
                          {index + 1} / {chain.length}
                        </Caption1>
                        <Button
                          size="small"
                          appearance="subtle"
                          icon={<ChevronRightRegular />}
                          aria-label="Later version"
                          disabled={index === chain.length - 1}
                          onClick={() => setVersionPick((v) => ({ ...v, [head]: index + 1 }))}
                        />
                      </span>
                    )}
                    {replaceable && onRegenerate && t.status !== 'failed' && (
                      <Tooltip content="Ask again for a new reply. This one is kept as an earlier version." relationship="description">
                        <Button
                          size="small"
                          appearance="subtle"
                          className={busyButtonClass('retry', replacing === t.id)}
                          icon={<ArrowClockwiseRegular />}
                          disabled={replacing === t.id}
                          onClick={() => replaceTurn(t.id, () => onRegenerate(t.id))}
                        >
                          Regenerate
                        </Button>
                      </Tooltip>
                    )}
                    {replaceError?.turnId === t.id && (
                      <Caption1 role="alert" className={styles.replaceError}>
                        {replaceError.message}
                      </Caption1>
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
                    {t.createdAt > 0 && <Caption1 className={styles.messageTime}>{messageStamp(t.createdAt)}</Caption1>}
                  </div>
                </div>
              </div>
            </div>
            );
          })}
        </div>
        {composer}
      </div>
    );

  return (
    <div className={styles.frame} ref={frameRef}>
      {body}
      {contextOpen && !isHome && contextOverlay && (
        <div className={styles.panelScrim} onClick={onToggleContext} aria-hidden="true" />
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
      <FilePreviewDialog target={preview} onClose={() => setPreview(null)} />
      <TraceDialog turnId={traceTurn} onClose={() => setTraceTurn(null)} />
    </div>
  );
}
