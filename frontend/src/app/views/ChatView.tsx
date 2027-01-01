import { markdownToPlain } from '../plainText';
import { FinishAnnouncer } from '../finishAnnounce';
import { WebSourcesContext, sourceIndex } from '../webSources';
import { useReadAloud } from '../speech';
import { useTranscriptJumps } from '../transcriptJump';
import { FindBar, openFind } from '../findInTranscript';
import { useNotifyChat } from '../notifyChat';
import { askToNotify } from '../notifyAway';
import { startTransition, useCallback, useContext, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  MessageBarTitle,
  Menu,
  MenuDivider,
  MenuGroup,
  MenuGroupHeader,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  Textarea,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { PnxArrowDown, PnxBookmark, PnxBranch, PnxCheck, PnxCollapse, PnxExpand, PnxLightbulb, PnxPaintbrush, PnxChevronDown, PnxChevronLeft, PnxChevronRight, PnxCopy, PnxDocumentSearch, PnxEdit, PnxQuote, PnxRecord, PnxRefresh, PnxSpeaker, PnxTextLines, PnxThumbDown, PnxThumbDownFilled, PnxThumbUp, PnxThumbUpFilled } from '@primnox/ui';
import { quoteForReply } from '../../lib/quote';
import { STATUS_COPY, pastRuns, type PastRun, useElapsed, GooSpinner, busyButtonClass, toolWords, WorkMark, workKindOf, type ToolCall, type WorkKind } from '@primnox/ui';

import { api, errorText, type Adjust, type ConversationState, type TurnFeedback, type Turn, } from '../../lib/crs';
import { IS_WEB } from '../../lib/platform';
import { ArtifactCard } from '../ArtifactCard';
import { ArtifactPanel } from '../artifactScreen';
import { lastFileOf } from '../workspace/tabs';
import { freshName, fromComputer, type NewFile } from '../workspace/newFiles';
import { pastedAsFile } from '../../lib/longPaste';
import { readDismissed, rememberDismissed } from '../../lib/dismissedNotices';
import { unsentFiles } from '../../lib/unsentFiles';
import { retryVersions } from '../../lib/retryVersions';
import { Frozen } from '../../lib/Frozen';
import { dayMarks } from '../../lib/dayMarks';
import { addMark, markAt, placeOfPoint, placeOfRange, rangeOfPlace, removeMark, useMarks, type Mark } from '../../lib/marks';
import { canMark, drawOver, useMarkers } from '../markers';
import { MarginNotes, useMargin, type NoteDraft } from '../MarginNotes';
import { Listed } from '../Listed';
import { Remembered, useRemembered } from '../Remembered';
import { knownColour } from '../desk/colours';
import { replyTitle } from '../../lib/replyTitle';
import { chatAsMarkdown } from '../../lib/exportChat';
import { ShareChat } from '../ShareChat';
import { saveArtifact } from '../artifactMeta';
import { CanvasBlock } from '../CanvasBlock';
import { ChatHome } from '../ChatHome';
import { Cover, wordCount } from '../desk/Cover';
import { DeskContext } from '../desk/Desk';
import { SmoothTextarea } from '../SmoothTextarea';
import { ComposerActions } from '../ComposerActions';
import { ChatDrop } from '../ChatDrop';
import { HiddenWords } from '../HiddenWords';
import { LongMessage } from '../LongMessage';
import { askInWords } from '../askInWords';
import { byItself } from '../../lib/byItself';
import { StepsDone, WorkLine } from '../WorkLine';
import { ThinkStage } from '../liquid/ThinkStage';
import { stepsSaid } from '../../lib/stepsSaid';
import { FilePreviewDialog, type PreviewTarget } from '../FilePreviewDialog';
import { fixesPages, worthFixing } from '../../lib/autoFix';
import { madeByScript, madeFiles, newFilesToOpen } from '../../lib/autoOpenFiles';
import { SaveAsArtifactContext } from '../saveAsArtifact';
import { MarkdownMessage } from '../MarkdownMessage';
import { MadePictures, PICTURE } from '../MadePictures';
import { SayContext } from '../ReplyCards';
import { cardsInWords } from '../cards';
import { lastPrompt, wantsRecall } from '../promptRecall';
import { usePersistedDraft } from '../data/draftStore';
import { ANSWER_TEXT, extractOutline, hasStructure } from '@primnox/ui';
import { glide, travel } from '../../lib/morph';
import { prefersReducedMotion, scrollBehavior } from '../../lib/motionPrefs';
import { useAutoGrow } from '../../lib/useAutoGrow';
import { QuietNotice } from '../QuietNotice';
import { withinAttachLimit } from '../../lib/attachLimit';
import { CommandDialog } from '../CommandDialog';
import { CommandPalette, NEW_COMMAND, commandsWith, matching, type SlashCommand } from '../CommandPalette';
import { useMyCommands } from '../myCommands';
import { ChatMap } from '../ChatMap';
import { printChat } from '../printChat';
import { ContextPanel } from '../ContextPanel';
import { ModelPicker } from '../ModelPicker';
import { onModelChange } from '../../lib/modelLabel';
import { PrivacyBadge } from '../PrivacyBadge';
import { AskedLine } from '../AskedLine';
import { FileTiles } from '../files/FileTiles';
import { SentFiles } from '../SentFiles';
import { TopBar } from '../TopBar';
import { useElementWidth } from '../useWidth';
import { TraceDialog } from '../TraceDialog';
import { PlainTurn, SafetyNet } from '../SafetyNet';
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
  SHOWN_ELSEWHERE,
} from '@primnox/ui';
import { failed } from '../../lib/notice';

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

/* A queued turn with an unfinished turn above it is waiting for that reply:
   the engine answers one message of a conversation at a time, so the next
   one is written with the answer before it (tracker 2.7). */
export function waitsForReplyAbove(turns: { status: string }[], index: number): boolean {
  if (turns[index]?.status !== 'queued') return false;
  return turns.slice(0, index).some((t) => !(TERMINAL as readonly string[]).includes(t.status));
}

function PendingStatus({
  status,
  toolCalls,
  since,
  waitingAhead = 0,
  checking,
  behindReply = false,
  onSendNow,
  onEdit,
  onRemove,
}: {
  status: string;
  toolCalls: ToolCall[];
  since: number;
  waitingAhead?: number;
  checking?: number;
  behindReply?: boolean;
  /** For the first message waiting its turn: stop the reply ahead of it and go now. */
  onSendNow?: () => void;
  /** For a message still waiting its turn: take it back to change it, or drop it. */
  onEdit?: () => void;
  onRemove?: () => void;
}) {
  const styles = useStyles();
  const running = [...toolCalls].reverse().find((c) => c.status === 'running');
  const doing = running && toolWords(running.name, 'running', running.arguments);
  /* The time is this step's own, as the words are: "Searching the web… 6s". A step says when it began
     (`at`, in seconds, live only); what comes between two steps began when the last one arrived or,
     seen from here, when the stage changed. */
  const stage = running ? `step-${toolCalls.length}` : `${status}-${toolCalls.length}`;
  const lastStep = Math.max(0, ...toolCalls.map((c) => (c.at ?? 0) * 1000));
  const began = useRef({ stage, at: Math.max(since, lastStep) });
  if (began.current.stage !== stage) began.current = { stage, at: running?.at ? running.at * 1000 : Date.now() };
  const seconds = useElapsed(began.current.at, true);
  /* Waiting for a free slot on the local model is said as such, with the
     length of the line: "Thinking…" there was the one state where nothing at
     all was happening yet. */
  const label = behindReply
    ? 'Waiting for the reply above…'
    : waitingAhead > 0
      ? `Waiting for the local model · ${waitingAhead} ${waitingAhead === 1 ? 'reply' : 'replies'} ahead`
      // Nothing has been sent yet: a long text is read for names and numbers first, on this computer.
      : checking !== undefined ? `Checking for private details · ${checking}%`
      // A long search is already cut short with dots: not twice.
      : doing?.text.replace(/…”…$/, '…”') ?? `${STATUS_COPY[status] ?? 'Working'}…`;
  const kind: WorkKind = waitingAhead > 0 || behindReply || status === 'queued'
    ? 'wait'
    : checking !== undefined ? 'gather' : doing ? workKindOf(doing.icon) : status === 'building_context' ? 'gather' : status === 'tool_running' ? 'run' : 'think';
  const steps = toolCalls.filter((c) => stepShown(c));
  const waits = behindReply || waitingAhead > 0 || status === 'queued';
  return (
    <div className={styles.pending}>
      {!waits && <ThinkStage used={toolCalls.map((c, i) => ({ key: `${c.name}-${i}`, words: toolWords(c.name, c.status, c.arguments, c.code).text, done: c.status !== 'running' }))} />}
      <WorkLine
        mark={<WorkMark kind={kind} />}
        label={label}
        vague={status === 'tool_running' && !doing}
        secs={seconds}
        steps={steps.length ? <div className="pnx-thread">{steps.map((c, i) => <ToolCallRow key={`${c.name}-${i}`} call={c} />)}</div> : undefined}
      />
      {behindReply && (onSendNow || onEdit || onRemove) && (
        <span className={styles.pendingActs}>
          {onSendNow && (
            <Button size="small" appearance="subtle" aria-label="Send now, stopping the reply above" onClick={onSendNow}>Send now</Button>
          )}
          {onEdit && (
            <Button size="small" appearance="subtle" aria-label="Edit waiting message" onClick={onEdit}>Edit</Button>
          )}
          {onRemove && (
            <Button size="small" appearance="subtle" aria-label="Remove waiting message" onClick={onRemove}>Remove</Button>
          )}
        </span>
      )}
    </div>
  );
}

/* A chat longer than this is opened newest first (ChatView `firstShown`). */
const LONG_CHAT = 16;
const SHOWN_FIRST = 10;

/* How long the engine may be unreachable before the composer says so. */
export const OFFLINE_GRACE_MS = 2000;

/* A step line, unless a card of its own already shows it (an artifact) or
   the computer-use timeline does. */
const stepShown = (c: { name: string; status: string }) =>
  !COMPUTER_TOOLS.has(c.name) && !(SHOWN_ELSEWHERE.has(c.name) && c.status !== 'error');

/** Attached by you, not made by the reply. On the web every file in a message is. */
const wasSent = (a: { sent?: boolean }) => (IS_WEB ? a.sent !== false : !!a.sent);
/** A message by its words or, when it is only files, by their names. */
const saidOrSent = (t: Turn) => (t.userText.trim() ? t.userText : t.assets.filter(wasSent).map((a) => a.name).join(', '));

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
  stoppedRow: { display: 'inline-flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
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
    /* Each reply ends in its row of buttons, hidden until pointed at but always
       holding its 28px: 32px more on top left a hole between exchanges. */
    gap: tokens.spacingVerticalL,
  },
  // A phone-width window keeps its width for the words, not for margins.
  transcriptNarrow: { padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalM}`, gap: tokens.spacingVerticalM },
  turn: {
    maxWidth: '760px',
    width: '100%',
    marginLeft: 'auto',
    marginRight: 'auto',
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXL,
  },
  dropRow: { gap: 0, marginTop: '-8px' },
  /* What you said stands on a tile in the chat's colour (.pnx-you, desk.css). pre-wrap keeps your line breaks. */
  userRow: { display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: tokens.spacingHorizontalXS },
  userBubble: {
    '--fontSizeBase300': 'calc(16px * var(--pnx-text, 1))',
    '--lineHeightBase300': 'calc(24px * var(--pnx-text, 1))',
    minWidth: 0,
    boxSizing: 'border-box',
  },
  editBox: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, width: '100%',
    // As tall as the message: a long one was changed through three lines of it.
    '& .fui-Textarea': { maxHeight: 'none' },
    '& textarea': { fieldSizing: 'content', minHeight: '76px', maxHeight: '50vh' } },
  editActions: { display: 'flex', justifyContent: 'flex-end', gap: tokens.spacingHorizontalXS },
  byItself: { display: 'block', color: tokens.colorNeutralForeground3 },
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
  messageTime: { whiteSpace: 'nowrap', color: tokens.colorNeutralForeground3, marginLeft: tokens.spacingHorizontalXS },
  assistantBody: { position: 'relative', minWidth: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  assistantText: { whiteSpace: 'pre-wrap' },
  // From the top: the steps open under the line, and the buttons stay beside it, or go under it on a phone.
  pending: { display: 'flex', flexWrap: 'wrap', alignItems: 'flex-start', gap: tokens.spacingHorizontalS, minWidth: 0 },
  pendingActs: { display: 'flex', gap: tokens.spacingHorizontalXS, '& > .fui-Button': { whiteSpace: 'nowrap' } },
  composerWrap: { padding: `0 ${tokens.spacingHorizontalXXXL} ${tokens.spacingVerticalL}` },
  composerWrapNarrow: { padding: `0 ${tokens.spacingHorizontalM} ${tokens.spacingVerticalM}` },
  composer: {
    position: 'relative',
    maxWidth: '760px',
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
  /* Docked: one line tall until there is more to say (Fluent's 52px minimum
     left a band of empty space between the text and the tool row). */
  textarea: { '::after': { display: 'none' }, minHeight: '32px', '& textarea': { minHeight: '32px' } },
  composerActions: { display: 'flex', alignItems: 'center', justifyContent: 'space-between' },
  /* The home composer is the reference's larger card: it sits under the
     greeting as the page's main object rather than docked at the bottom. */
  composerWrapHome: { padding: 0 },
  composerHome: {
    /* Larger than the docked composer, but not the page's full width: it is
       the same box you keep typing in, so sending doesn't snap it to a third
       of its size. */
    maxWidth: '760px',
    minHeight: '140px',
    gap: tokens.spacingVerticalM,
    padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalL} ${tokens.spacingVerticalL}`,
    borderRadius: '16px',
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow8,
  },
  textareaHome: {
    border: 'none',
    backgroundColor: 'transparent',
    '::after': { display: 'none' },
    minHeight: '52px',
    '& textarea': { minHeight: '52px', fontSize: tokens.fontSizeBase500, lineHeight: tokens.lineHeightBase500, padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalXS}` },
  },
  offlineHint: { columnGap: tokens.spacingHorizontalS },
  composerFoot: { height: tokens.spacingVerticalL },
  composerHint: {
    maxWidth: '760px',
    margin: `${tokens.spacingVerticalS} auto 0`,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: `0 ${tokens.spacingHorizontalXS}`,
    color: tokens.colorNeutralForeground3,
  },
  /* Zero-height so the button floats over the transcript's last line without
     moving the composer. */
  quoteFloat: { position: 'fixed', zIndex: 10 },
  jumpDock: { position: 'relative', height: 0, zIndex: 1 },
  /* What Alt+↑/↓ did (transcriptJump.ts), floating above the composer. */
  jumpNote: {
    position: 'absolute',
    bottom: '56px',
    left: '50%',
    translate: '-50% 0',
    padding: '4px 12px',
    borderRadius: tokens.borderRadiusCircular,
    backgroundColor: tokens.colorNeutralBackground3,
    border: '1px solid color-mix(in srgb, var(--pnx-main, #8e95e1) 35%, transparent)',
    whiteSpace: 'nowrap',
    pointerEvents: 'none',
  },
  /* One day's messages from the next's: a quiet word between two hairlines. */
  day: {
    flex: 'none',
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    width: '100%',
    maxWidth: '760px',
    margin: '0 auto',
    color: tokens.colorNeutralForeground3,
    '::before': { content: '""', flex: 1, height: '1px', backgroundColor: tokens.colorNeutralStroke2 },
    '::after': { content: '""', flex: 1, height: '1px', backgroundColor: tokens.colorNeutralStroke2 },
  },
  jump: { position: 'absolute', left: 'calc(50% - 16px)', bottom: tokens.spacingVerticalM },
  composerError: { maxWidth: '760px', margin: `${tokens.spacingVerticalS} auto 0` },
  composerHintGap: { display: "flex", alignItems: "center", gap: tokens.spacingHorizontalM },
  /* Wrapped, and each name cut to fit: one long name ran off a phone with its cross. */
  /* Copy, trace and the time, in one quiet row under the reply. The copy
     icon used to sit alone on its own line under every message. */
  copyPair: { display: 'inline-flex', alignItems: 'center' },
  whyRow: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS, marginTop: tokens.spacingVerticalXS },
  /* The chevron is half a button: it belongs to Copy, it isn't a peer of it. */
  copyMore: { minWidth: '20px', width: '20px', paddingLeft: 0, paddingRight: 0, '& svg': { width: '12px', height: '12px' } },
  versions: { display: 'inline-flex', alignItems: 'center', gap: '2px', color: tokens.colorNeutralForeground3 },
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
  retryAll: { maxWidth: '760px', width: '100%', marginLeft: 'auto', marginRight: 'auto', flexShrink: 0 },
  runRow: { marginTop: tokens.spacingVerticalXS, color: tokens.colorNeutralForeground3 },
  runFailed: { color: tokens.colorPaletteRedForeground1 },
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
/* A stored run from GET /turns/{id}/executions: the durable record, without
   the output the live event carried. */
const HISTORY_RUN_TURNS = 30;

const timeFormat = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });
const dayTimeFormat = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
const fullFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

/* A time alone only for today. Reopening yesterday's chat showed "11:48 PM"
   with nothing to say it was not this evening. */
/* Reasons for a thumbs down; stored as their ids (chat/feedback.py REASONS). */
const ADJUST: [Adjust, string, React.ReactElement][] = [
  ['shorter', 'Shorter', <PnxCollapse />],
  ['longer', 'More detail', <PnxExpand />],
  ['simpler', 'Simpler words', <PnxLightbulb />],
];
const WHY: [string, string][] = [
  ['wrong', 'Wrong'],
  ['too_long', 'Too long'],
  ['not_what_asked', "Not what I asked"],
  ['other', 'Something else'],
];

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
  kind?: string;
  bytes?: number;
  /* The same file was here already: taking it off the message doesn't delete it. */
  here?: boolean;
  status: 'uploading' | 'ready' | 'failed';
  error?: string;
};

export function ChatView({
  state,
  conversationTitle,
  projectName,
  onSend,
  onCancel,
  onRetry,
  onBranch,
  onFork,
  onRetryFocused,
  onOpenSearch,
  onOpenMemory,
  onOpenTodo,
  contextOpen,
  onToggleContext,
  accountName,
  resumeTitle,
  onResume,
  onEndIncognito,
  onManageModels,
  onRenameConversation,
  onAutoRename,
  toTry,
  onTried,
  onStartIncognito,
  onDeleteConversation,
  railCollapsed,
  onExpandRail,
  nothingSaid = false,
  onOpenToolSettings,
  onSetMemoryOff,
  contextOverlay = false,
  onOpenDocument,
  onOpenLesson,
  artifactRequest,
  onArtifactRequestHandled,
  notice,
}: {
  state: ConversationState;
  conversationTitle: string;
  /** The project this chat is in, said on its empty home. */
  projectName?: string;
  onSend: (text: string, assetIds?: string[]) => Promise<void>;
  onCancel: (turnId: string) => Promise<unknown>;
  onRetry: (turnId: string, editedText?: string, modelProfile?: string, adjust?: Adjust) => Promise<unknown>;
  /** "Continue in a new chat" from this reply. */
  onFork?: (turnId: string) => Promise<unknown>;
  /** Editing an older message. Without it only the newest can be edited. */
  onBranch?: (turnId: string, text: string) => Promise<unknown>;
  /* Same question again, held to what was asked. Optional: without it the
     drift notice still shows but offers no focused retry. */
  onRetryFocused?: (turnId: string) => Promise<unknown>;
  onOpenSearch: () => void;
  onOpenMemory: () => void;
  onOpenTodo?: () => void;
  contextOpen: boolean;
  onToggleContext: () => void;
  accountName?: string;
  resumeTitle?: string;
  onResume: () => void;
  onEndIncognito: () => void;
  onManageModels: () => void;
  onRenameConversation: (title: string) => Promise<unknown>;
  onAutoRename: () => void;
  onStartIncognito: () => void;
  toTry?: string | null;
  onTried?: () => void;
  onDeleteConversation: () => void;
  railCollapsed: boolean;
  onExpandRail: () => void;
  /** The list says this chat has no messages. Its turns arrive later, so they can't say it. */
  nothingSaid?: boolean;
  onOpenToolSettings: () => void;
  /** Turn memory off (or back on) for this chat; only offered before its first message. */
  onSetMemoryOff?: (off: boolean) => Promise<void>;
  /** Float the context panel over the transcript rather than beside it. */
  contextOverlay?: boolean;
  /** Open a document in Notes. */
  onOpenDocument?: (id: string) => void;
  /** Open Study on a lesson about `topic` (a chat's "Open as a lesson"). */
  onOpenLesson?: (topic: string) => void;
  /** Open this artifact's panel once its conversation is the open one (the
      Library's "Open in its chat"). */
  artifactRequest?: { id: string; conversationId: string; /** Asked while it was open on its own. */ ask?: string } | null;
  onArtifactRequestHandled?: () => void;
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
  /* A floating panel under this would leave a strip of the chat too thin to
     read, with words cut mid-way, so it takes the whole width instead. */
  const overlayWidth = frameWidth < 900 ? '100%' : '560px';
  const [draft, setDraft] = useState('');
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const paletteId = useId();

  /* Each conversation keeps its own unsent text. One draft used to follow you
     from chat to chat — typed in one, it sat in the next one's composer, and
     Enter sent it there; typed in an incognito chat, it landed in a saved one.
     An incognito chat's draft is never kept at all. */
  const drafts = useRef(new Map<string, string>());
  const draftOwner = useRef<{ id: string | null; incognito: boolean }>({ id: state.id, incognito: state.incognito });
  /* What's in the box right now. In a long chat `draft` reaches this component a
     moment after the letter is on screen (SmoothTextarea), and Enter must send the
     words the person sees, so it asks the box itself. */
  const boxText = () => inputRef.current?.value ?? draft;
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
  /* …and across restarts (data/draftStore.ts). */
  usePersistedDraft(state.id, state.incognito, draft, setDraft);

  /* Said once a message, with its first letter, so the message doesn't wait for what can be
     got ready while it is written. Primnox Web has nothing to get ready. */
  const begun = !!draft.trim();
  useEffect(() => {
    if (begun && state.id && !IS_WEB) void api.writing(state.id);
  }, [begun, state.id]);

  /* A skill's example, put in the box to be sent or changed. */
  useEffect(() => {
    if (!toTry) return;
    setDraft(toTry);
    onTried?.();
    focusComposer();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [toTry]);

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
  /* The saved models other than the one in use, for "Ask again with another
     model". Read when the chat opens and when the model changes; none means no menu. */
  const [otherModels, setOtherModels] = useState<{ name: string; model: string }[]>([]);
  useEffect(() => {
    let live = true;
    const look = () => void api.models().then((d) => {
      if (live) setOtherModels((d.profiles ?? []).filter((p: { active: boolean }) => !p.active).map((p: { name: string; model: string }) => ({ name: p.name, model: p.model })));
    }).catch(() => undefined);
    look();
    const stop = onModelChange(look);
    return () => { live = false; stop(); };
  }, []);
  const sendingRef = useRef(false);
  /* An attachment is extracted before the turn starts, so no asset.ready
     event names it during the turn — history carries it, the live stream
     does not. The files this view itself sent are known for certain, so they
     are listed straight away instead of only after a reload. */
  const [sentFiles, setSentFiles] = useState<{ id: string; name: string; kind: string }[]>([]);

  /* Files attached in one conversation must not ride along into the next, and
     must still be there on coming back, like the typed draft. */
  const attachmentsRef = useRef(attachments);
  attachmentsRef.current = attachments;
  /* The chat on screen now, for work that finishes later (an upload). An
     upload that lands after a switch updates the chat it was chosen in. */
  const openIdRef = useRef(state.id);
  openIdRef.current = state.id;
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);
  useEffect(() => {
    const id = state.id;
    setAttachments((id && unsentFiles.get<PendingAttachment>(id)) || []);
    return () => {
      if (id) unsentFiles.keep(id, attachmentsRef.current);
      setAttachments([]);
      setSentFiles([]);
      setComposerError(null);
    };
  }, [state.id]);

  const attach = async (files: File[]) => {
    if (!state.id) return;
    const chosenIn = state.id;
    setComposerError(null);
    // All the chips first: added one by one, the second file of a drop could
    // land in whatever chat was opened while the first was uploading.
    const chips = files.map((file) => ({
      file, localId: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
    }));
    setAttachments((list) => [
      ...list,
      ...chips.map(({ file, localId }) => ({ localId, id: null, name: file.name, bytes: file.size, status: 'uploading' as const })),
    ]);
    const here = () => mounted.current && openIdRef.current === chosenIn;
    const settle = (localId: string, change: Partial<PendingAttachment>) => {
      const apply = (list: PendingAttachment[]) => list.map((a) => (a.localId === localId ? { ...a, ...change } : a));
      if (here()) setAttachments(apply);
      else unsentFiles.keep(chosenIn, apply(unsentFiles.get<PendingAttachment>(chosenIn) ?? []));
    };
    for (const { file, localId } of chips) {
      try {
        const asset = await api.upload(file, chosenIn);
        settle(localId, { id: asset.id, here: asset.deduplicated, name: asset.original_name ?? file.name, kind: asset.kind, status: 'ready' });
      } catch (e) {
        const message = errorText(e, 'Upload failed.');
        settle(localId, { status: 'failed', error: message });
        // Most of these name the file already.
        if (here()) setComposerError(message.startsWith(file.name) ? message : `${file.name}: ${message}`);
      }
    }
  };

  const attachBlocked = !state.id
    ? 'Start a chat to attach files'
    : state.incognito
      ? 'Attachments are stored on disk, so they are unavailable in an incognito chat'
      : undefined;
  /* Files dragged onto the composer, or pasted into it (a screenshot), go the
     same way as the + button. Only a drag that carries files lights it up, so
     dragging selected text around stays ordinary text editing. */
  const [dropping, setDropping] = useState(false);
  const carriesFiles = (e: React.DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes('Files');
  const takeFiles = (files: File[]) => {
    if (!files.length) return;
    if (attachBlocked) {
      setComposerError(attachBlocked);
      return;
    }
    const { take, message } = withinAttachLimit(files, attachments.length);
    if (message) setComposerError(message);
    if (take.length) void attach(take);
  };
  const dropProps = {
    onDragOver: (e: React.DragEvent) => {
      if (!carriesFiles(e)) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = attachBlocked ? 'none' : 'copy';
      if (!dropping) setDropping(true);
    },
    onDragLeave: (e: React.DragEvent) => {
      // Leaving for one of the composer's own children is not leaving.
      if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDropping(false);
    },
    onDrop: (e: React.DragEvent) => {
      if (!carriesFiles(e)) return;
      e.preventDefault();
      setDropping(false);
      takeFiles(Array.from(e.dataTransfer.files));
    },
  };

  const removeAttachment = (localId: string) => {
    const target = attachments.find((a) => a.localId === localId);
    setAttachments((list) => list.filter((a) => a.localId !== localId));
    // One that was in the Library before it was attached stays there: its chat may be deleted, and this was the only copy.
    if (target?.id && !target.here && !attachments.some((a) => a !== target && a.id === target.id)) api.deleteAsset(target.id).catch(() => undefined);
    if (target?.status === 'failed') setComposerError(null);
  };

  const uploading = attachments.some((a) => a.status === 'uploading');
  const [sendWhenReady, setSendWhenReady] = useState(false);
  /* Uploaded fine, then couldn't be read (assets/service.py::fail_asset). The
     chip turns red with the reason instead of sending a file that will fail the reply. */
  const failedAssets = state.failedAssets;
  useEffect(() => {
    if (!failedAssets) return;
    setAttachments((list) =>
      list.some((a) => a.id && failedAssets[a.id] && a.status !== 'failed')
        ? list.map((a) => (a.id && failedAssets[a.id] ? { ...a, status: 'failed', error: failedAssets[a.id] } : a))
        : list,
    );
  }, [failedAssets]);
  const failedUpload = attachments.find((a) => a.status === 'failed');
  /* Every turn still in flight, oldest first. The newest one used to be the
     only one Stop knew about — with a follow-up queued behind a streaming
     reply, Stop cancelled the queued message and the reply carried on. */
  const inFlight = state.turns.filter((t) => !TERMINAL.includes(t.status));
  const runningTurn = inFlight[inFlight.length - 1];
  /** With its words, or a message that was only a picture would be gone. */
  const filesBackInBox = (turns: Turn[]) => {
    const files = turns.flatMap((t) => t.assets.filter(wasSent));
    if (!files.length) return;
    setAttachments((list) => [
      ...files.filter((f) => !list.some((a) => a.id === f.id)).map((f) => ({ localId: `back-${f.id}`, id: f.id, name: f.name, kind: f.kind, bytes: f.bytes, status: 'ready' as const })),
      ...list,
    ]);
  };
  const stopReply = () => {
    // A follow-up still waiting its turn is the person's own words, so
    // stopping puts them back in the box instead of losing them.
    const waiting = inFlight.slice(1).filter((t) => t.status === 'queued');
    const words = waiting.map((t) => t.userText).filter(Boolean);
    if (words.length) setDraft((d) => [...words, d.trim()].filter(Boolean).join('\n\n'));
    filesBackInBox(waiting);
    for (const t of inFlight) onCancel(t.id).catch(() => undefined);
  };
  /* Escape stops the reply after a click on the chat too, not only from the
     message box (which handles its own). Elsewhere, a panel or a field, Escape
     keeps its own meaning. */
  useEffect(() => {
    if (!runningTurn) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return;
      const at = e.target as Node;
      if (at !== document.body && !transcriptRef.current?.contains(at)) return;
      if ((at as Element).closest?.('input, textarea')) return;
      if (document.querySelector('.fui-MenuPopover, [role="dialog"][aria-modal="true"]')) return;
      e.preventDefault();
      stopReply();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  });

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
    const seen = new Map<string, { title: string; url: string; snippet?: string; opened: boolean }>();
    for (const t of [...state.turns].reverse()) {
      for (const c of [...t.toolCalls].reverse()) {
        for (const l of c.links ?? []) {
          const opened = c.name === 'fetch_url' || c.name === 'look_at_page';
          const prev = seen.get(l.url);
          // Merged both ways: a page opened after it was found by a search
          // has no title or snippet of its own and keeps the search's (the
          // browser run showed an MDN preview with neither).
          if (!prev) seen.set(l.url, { title: l.title, url: l.url, snippet: l.snippet, opened });
          else
            seen.set(l.url, {
              title: prev.title || l.title,
              url: l.url,
              snippet: prev.snippet || l.snippet,
              opened: prev.opened || opened,
            });
        }
      }
    }
    return [...seen.values()];
  }, [state.turns]);
  /* The same map until a link is added: it reaches every reply through a context. */
  const linkKey = conversationLinks.map((l) => `${l.url} ${l.title} ${l.snippet ?? ''} ${l.opened}`).join('\n');
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const sourceMap = useMemo(() => sourceIndex(conversationLinks), [linkKey]);
  const speech = useReadAloud(state.id ?? '');

  /* Whether every turn is traced. Read once per conversation: it is a global
     setting and the Trace control only needs to know whether to offer itself. */
  const [tracingOn, setTracingOn] = useState(false);
  const [watched, setWatched] = useState<Set<string>>(new Set());
  const [traceTurn, setTraceTurn] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [retryingAll, setRetryingAll] = useState<{ done: number; total: number } | null>(null);
  const [dismissedDrift, setDismissedDrift] = useState<Set<string>>(readDismissed);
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
  const [historyRuns, setPastRuns] = useState<Record<string, PastRun[]>>({});
  /* Turns already asked about, for this conversation. The effect below runs on
     every token of a streaming reply; without this it threw away the answers
     in flight and asked again for every finished turn — up to thirty requests
     per token, for the whole length of the reply. */
  const askedRuns = useRef<{ conversation: string | null; ids: Set<string> }>({ conversation: null, ids: new Set() });
  useEffect(() => {
    setPastRuns({});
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
          .then((d: { executions?: PastRun[] }) => [t.id, d.executions ?? []] as const)
          .catch(() => [t.id, [] as PastRun[]] as const),
      ),
    ).then((pairs) => {
      // Still the same conversation? Then the answers are still wanted.
      if (askedRuns.current.conversation === conversation) {
        setPastRuns((prev) => ({ ...prev, ...Object.fromEntries(pairs) }));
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
  const [pickedVersion, setPickedVersion] = useState<Record<string, { id: string; of: number }>>({});
  const { hidden: otherVersions, versions } = useMemo(
    () => retryVersions(state.turns, pickedVersion),
    [state.turns, pickedVersion],
  );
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
  /* One click copies the reply as written (Markdown); the menu beside it
     copies it as plain text, for places that don't read Markdown (1.7). */
  const [copiedPlain, setCopiedPlain] = useState(false);

  /* Thumbs on a finished reply (tracker 1.10): kept on this machine, shown
     beside each model in Usage. Not offered in incognito, which keeps nothing. */
  const [rated, setRated] = useState<Record<string, TurnFeedback>>({});
  const [askingWhy, setAskingWhy] = useState<string | null>(null);
  const [rateError, setRateError] = useState<string | null>(null);
  useEffect(() => {
    setRated({});
    setAskingWhy(null);
    if (!state.id || state.incognito) return;
    let live = true;
    api
      .conversationFeedback(state.id)
      // Anything but a map (an older backend, an odd reply) is no ratings.
      .then((r) => live && setRated(r && typeof r.feedback === 'object' && r.feedback ? r.feedback : {}))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [state.id, state.incognito]);
  const rate = async (turnId: string, rating: 1 | -1, reason?: string) => {
    const before = rated[turnId];
    const clearing = !reason && before?.rating === rating;
    setRated((r) => {
      const next = { ...r };
      if (clearing) delete next[turnId];
      else next[turnId] = { rating, reason: reason ?? null };
      return next;
    });
    setRateError(null);
    setAskingWhy(!clearing && rating === -1 && !reason ? turnId : null);
    try {
      await api.turnFeedback(turnId, clearing ? null : rating, reason);
    } catch {
      setRated((r) => {
        const next = { ...r };
        if (before) next[turnId] = before;
        else delete next[turnId];
        return next;
      });
      setAskingWhy(null);
      setRateError(turnId);
    }
  };
  const copyReply = async (turnId: string, text: string, plain = false) => {
    try {
      await navigator.clipboard.writeText(plain ? markdownToPlain(text) : cardsInWords(text));
      setCopiedPlain(plain);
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
  const retry = async (turnId: string, { focused = false, profile, adjust }: { focused?: boolean; profile?: string; adjust?: Adjust } = {}) => {
    const send = focused ? onRetryFocused : adjust ? (id: string) => onRetry(id, undefined, undefined, adjust) : profile ? (id: string) => onRetry(id, undefined, profile) : onRetry;
    if (!send) return;
    setRetrying(turnId);
    try {
      await send(turnId);
    } catch (e) {
      setComposerError(`Retry failed. ${errorText(e, 'Try again.')}`);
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
  const jumped = useTranscriptJumps(transcriptRef);
  useNotifyChat(conversationTitle, state.incognito, state.turns);
  const followEnd = useRef(true);
  /* Scrolled up to read, the view stays put — and nothing said that the reply
     carried on below. A button over the composer brings you back and resumes
     following. */
  const [awayFromEnd, setAwayFromEnd] = useState(false);
  /* Where you were reading in each chat, kept while you look at another, as
     drafts are. Only a place scrolled up to: a chat left at its end opens at
     its end and follows, as before. Not kept for incognito chats. */
  const readingAt = useRef(new Map<string, number>());
  const restoreTo = useRef<number | null>(null);
  const lastTop = useRef(0);
  /* The chat's head already says its name; the bar says it once that has scrolled away. */
  const [pastCover, setPastCover] = useState(false);
  const coverShown = !pastCover && !state.incognito && !!state.turns[0]?.userText && wordCount(state.turns[0].userText) !== 'many';
  const onTranscriptScroll = () => {
    const el = transcriptRef.current;
    if (!el) return;
    setPastCover(el.scrollTop > 150);
    setQuoteAt(null);      // its anchor moved with the text
    const gap = el.scrollHeight - el.scrollTop - el.clientHeight;
    const movedUp = el.scrollTop < lastTop.current;
    lastTop.current = el.scrollTop;
    // Any scroll up is someone reading, however small: within the old 80px
    // allowance the next words pulled them straight back down. Coming back
    // down near the end follows again.
    followEnd.current = gap <= 1 || (!movedUp && gap < 80);
    setAwayFromEnd(!followEnd.current);
    if (state.id && !state.incognito && restoreTo.current === null && state.turns.length > 0) {
      if (followEnd.current) readingAt.current.delete(state.id);
      else readingAt.current.set(state.id, el.scrollTop);
    }
  };
  const jumpToEnd = () => {
    const el = transcriptRef.current;
    if (!el) return;
    followEnd.current = true;
    setAwayFromEnd(false);
    el.scrollTo({ top: el.scrollHeight, behavior: scrollBehavior() });
  };
  useLayoutEffect(() => {
    const kept = state.id ? readingAt.current.get(state.id) : undefined;
    restoreTo.current = kept ?? null;
    followEnd.current = kept === undefined;
    setAwayFromEnd(kept !== undefined);
    setPastCover(false);
  }, [state.id]);
  useLayoutEffect(() => {
    const el = transcriptRef.current;
    if (!el) return;
    if (restoreTo.current !== null) {
      if (state.turns.length === 0) return;      // the chat's turns are still on their way
      el.scrollTop = restoreTo.current;
      restoreTo.current = null;
      return;
    }
    if (followEnd.current) el.scrollTop = el.scrollHeight;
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
    // A longer message, or files on it, make the box taller and this shorter: the end stays in view.
    const sized = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(stick);
    sized?.observe(el);
    return () => {
      sized?.disconnect();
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
    scroller.scrollTo({ top: scroller.scrollTop + delta, behavior: scrollBehavior() });
  };

  // The palette is open purely as a function of the draft's shape — "/"
  // plus an optional filter fragment with no space yet. Typing a space (or
  // anything past the trigger) reads as "the user is writing a real
  // message that happens to start with /", so it closes.
  // Escape closes the menu and leaves what was typed; typing more reopens it.
  const [paletteDismissed, setPaletteDismissed] = useState<string | null>(null);
  const paletteOpen = /^\/[^\s]*$/.test(draft) && draft !== paletteDismissed;
  const paletteFilter = paletteOpen ? draft.slice(1) : '';

  /* A question from the artifact panel (Try fixing, Edit or Explain on a
     selection) goes to the chat as the next message. While a reply is still
     running it goes into the composer instead, to send when that is done —
     and nothing already typed there is thrown away. */
  const askFromArtifact = (text: string) => void sayFromCard(text);
  /** The same for a card's button, which is told whether it went. */
  const sayFromCard = async (text: string): Promise<boolean> => {
    if (runningTurn || draft.trim()) {
      setDraft((d) => (d.trim() ? `${d.trim()}\n\n${text}` : text));
      inputRef.current?.focus();
      return false;
    }
    followEnd.current = true;
    try {
      await onSend(text);
      return true;
    } catch (e) {
      setDraft(text);
      setComposerError(`Couldn\u2019t send. ${errorText(e, 'Try again.')}`);
      return false;
    }
  };

  /* The draft and chips are cleared before the request so a second Enter in
     the same tick has nothing to send, and handed back if the send fails —
     a failed send must never swallow what was typed. */
  const submit = async () => {
    const text = boxText().trim();
    // A file by itself is a message too: a photo, a screenshot, a page to read.
    const something = !!text || attachments.length > 0;
    if (something && uploading && !sendingRef.current) {
      // Enter while a file is still uploading used to do nothing at all, as if
      // the key were broken. Send it the moment the upload finishes instead.
      setSendWhenReady(true);
      return;
    }
    if (something && sendingRef.current) {
      // The message before this one is still being saved. Enter was ignored then, and
      // the words sat in the box as if the key were broken. They go next.
      sendNext.current = true;
      return;
    }
    if (!something || uploading) return;
    if (failedUpload) {
      // The red chip was the only sign it hadn't uploaded, and Send cleared
      // it: the message went without the file the person meant to include.
      setComposerError(`${failedUpload.name}: ${(failedUpload.error ?? "didn't upload").replace(/\.$/, '')}. Remove it or attach it again before sending.`);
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
      askToNotify();
      /* It has asked something and waits: what is typed now is the answer. Sent as a
         message it stood in line behind its own question, for up to ten minutes. */
      const asked = ids.length || text.startsWith('/') ? undefined : runningTurn?.questions.find((q) => !q.answered);
      if (!asked || !(await api.resolvePermission(asked.id, ANSWER_TEXT, text)).ok) await onSend(text, ids);
      setSentFiles((list) => [
        ...list,
        ...sent.filter((a) => a.status === 'ready' && a.id).map((a) => ({ id: a.id as string, name: a.name, kind: '' })),
      ]);
    } catch (e) {
      sendNext.current = false; // it would send this same one again, unasked
      setDraft(text);
      setAttachments(sent);
      // In words, not the browser's "Failed to fetch" when the engine is down.
      setComposerError(`Couldn\u2019t send. ${errorText(e, 'Try again.')}`);
    } finally {
      sendingRef.current = false;
      if (sendNext.current) setSentCount((n) => n + 1);
    }
  };
  const sendNext = useRef(false);
  const [sentCount, setSentCount] = useState(0);
  // After a render, so it sees the box as it is now, not as it was when the last one left.
  useEffect(() => {
    if (!sendNext.current) return;
    sendNext.current = false;
    void submit();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sentCount]);
  // The send asked for while a file uploaded: go once it is up, or give up
  // quietly if the person cleared the box or the upload failed (its red chip
  // and the send-time check say why).
  useEffect(() => {
    if (!sendWhenReady || uploading) return;
    setSendWhenReady(false);
    if ((draft.trim() || attachments.length) && !failedUpload) void submit();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sendWhenReady, uploading]);

  const mine = useMyCommands();
  const [makingCommand, setMakingCommand] = useState<{ text: string } | null>(null);
  const commands = useMemo(() => commandsWith(mine.list), [mine.list]);
  const runCommand = (command: SlashCommand) => {
    if (command.id === NEW_COMMAND) {
      setDraft('');
      setMakingCommand({ text: '' });
      return;
    }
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
  /* What a starter on the desk would write, while it is pointed at. */
  const [ghost, setGhost] = useState<string | null>(null);
  const onDesk = !!useContext(DeskContext) && isHome && !state.incognito;

  /* The artifact open beside the chat. A different conversation starts without
     one — unless it was opened FOR one (the Library), in which case the request
     below fills it in straight after. Declared in this order on purpose. */
  const [artifactId, setArtifactId] = useState<string | null>(null);
  /* Opened by the person (not by a running turn): focus goes into the panel,
     and comes back to what opened it when the panel closes. */
  const artifactOpener = useRef<HTMLElement | null>(null);
  const [artifactFocus, setArtifactFocus] = useState(0);
  const openArtifact = (id: string) => {
    artifactOpener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setArtifactFocus((n) => n + 1);
    setArtifactId(id);
  };
  /* "Save as artifact" on a diagram in a reply: saved to this chat, then
     opened, so the person sees where it went. */
  const saveAsArtifact = useCallback(async (title: string, kind: 'svg' | 'mermaid' | 'html' | 'markdown', content: string) => {
    if (!state.id) return;
    const art = await api.saveAsArtifact(state.id, title, kind, content);
    openArtifact(art.id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.id]);
  /** A chat nobody has spoken in is called after the file in it, or the list says "New chat" for each. */
  const nameAfter = (title: string) => {
    if (!state.incognito && state.turns.length === 0 && /^new chat$/i.test(conversationTitle)) onRenameConversation(title).catch(() => undefined);
  };
  // Opened again with nothing said in it, its file is all there is to see.
  const fileToShow = () => (nothingSaid && state.id && !state.incognito ? lastFileOf(state.id) : null);
  useEffect(() => {
    const last = fileToShow();
    if (last) setArtifactId(last);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the chat this opened with; another is below
  }, []);
  const startFile = async (f: NewFile) => {
    if (!state.id) return;
    try {
      const made = await api.startArtifact(state.id, f.title ?? freshName(chatArtifacts.map((a) => a.title)), f.kind, f.content);
      // Not openArtifact: that puts the keys on the panel's tabs, and a new page takes them itself.
      artifactOpener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      setArtifactId(made.id);
      if (f.left) setComposerError(f.left);
      if (f.title) nameAfter(f.title);
    } catch (e) {
      setComposerError(errorText(e, 'Could not make a new file.'));
    }
  };
  const closeArtifact = () => {
    const back = artifactOpener.current;
    artifactOpener.current = null;
    glide(() => setArtifactId(null), 'fold');
    requestAnimationFrame(() => {
      if (back?.isConnected) back.focus();
      else focusComposer();
    });
  };
  const artifactConv = useRef(state.id);
  const autoOpened = useRef<Set<string>>(new Set());
  const sawRunning = useRef<Set<string>>(new Set());
  useEffect(() => {
    if (artifactConv.current === state.id) return;
    artifactConv.current = state.id;
    setArtifactId(fileToShow());
    autoOpened.current = new Set();
    sawRunning.current = new Set();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- when a chat is opened, not when it changes
  }, [state.id]);
  useEffect(() => {
    if (artifactRequest && artifactRequest.conversationId === state.id) {
      setArtifactId(artifactRequest.id);
      if (artifactRequest.ask) askFromArtifact(artifactRequest.ask);
      onArtifactRequestHandled?.();
    }
    // The handler only clears the request in the parent.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [artifactRequest, state.id]);
  /* A new artifact made while a turn is running opens itself, as the reply is
     written, and one a later turn changes opens again. One from history, or one
     the person closed during the turn that made it, does not.
     A turn counts if it was ever seen running here: when the artifact is the last
     thing in a reply, "made" and "finished" reach React in one render, so asking
     whether it is running now missed it and nothing opened. */
  useEffect(() => {
    for (const t of state.turns) {
      if (!(TERMINAL as readonly string[]).includes(t.status)) sawRunning.current.add(t.id);
      else if (!sawRunning.current.has(t.id)) continue;
      for (const a of t.artifacts ?? []) {
        const key = `${t.id} ${a.id}`;
        if (autoOpened.current.has(key)) continue;
        autoOpened.current.add(key);
        setArtifactId(a.id);
      }
    }
  }, [state.turns]);
  /* A file a running reply makes (a deck, a PDF, a chart) opens beside the
     chat by itself, like a page does. It takes the side slot from a page, and
     a page made later takes it back. Files from history stay closed. */
  const [dockedFile, setDockedFile] = useState<PreviewTarget | null>(null);
  const filesShown = useRef<Set<string>>(new Set());
  useEffect(() => {
    // On the web a message's files are the ones you just sent: nothing to show you.
    if (IS_WEB) return;
    const fresh = newFilesToOpen(state.turns, filesShown.current);
    if (!fresh.length) return;
    for (const f of fresh) filesShown.current.add(f.id);
    setDockedFile(fresh[fresh.length - 1]);
    setArtifactId(null);
  }, [state.turns]);
  useEffect(() => {
    setDockedFile(null);
    filesShown.current = new Set();
  }, [state.id]);
  useEffect(() => {
    if (artifactId) setDockedFile(null);
  }, [artifactId]);
  /* The newest version the transcript knows of, so the panel re-reads when a
     turn changes the artifact it is showing. */
  const chatArtifacts = useMemo(() => {
    const byId = new Map<string, { id: string; title: string; kind: string; language?: string | null }>();
    for (const t of state.turns)
      for (const a of t.artifacts ?? []) byId.set(a.id, { id: a.id, title: a.title, kind: a.kind, language: a.language });
    return [...byId.values()];
  }, [state.turns]);
  const artifactLatest = (id: string) =>
    state.turns.reduce((n, t) => Math.max(n, (t.artifacts ?? []).find((a) => a.id === id)?.version ?? 0), 0) || undefined;
  // Lost the engine for more than a moment: say so where the key hint sits.
  // The grace stops a flash at launch and on a reconnect that takes a blink.
  const [offline, setOffline] = useState(false);
  useEffect(() => {
    if (state.connected) {
      setOffline(false);
      return;
    }
    const t = setTimeout(() => setOffline(true), OFFLINE_GRACE_MS);
    return () => clearTimeout(t);
  }, [state.connected]);

  /* The context panel floating over a narrow conversation closes on Escape,
     like any panel over content, and focus goes back to its button. Escape
     that something else already handled (the slash menu, a menu or dialog
     inside) is left alone. */
  const panelFloating = contextOpen && !isHome && contextOverlay;
  useEffect(() => {
    if (!panelFloating) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return;
      if (document.querySelector('.fui-MenuPopover, [role="dialog"][aria-modal="true"]')) return;
      onToggleContext();
      requestAnimationFrame(() => document.querySelector<HTMLElement>('[aria-label="Show context panel"]')?.focus());
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [panelFloating, onToggleContext]);

  /* The box grows with what is typed, up to Fluent's own cap for the size
     (260px), and scrolls past that. Fluent's Textarea does not grow: it held
     three lines whatever was pasted, so a long draft was edited through a
     slot with its first line cut off at the top. Re-measured when the width
     changes, since the same text wraps onto more lines in a narrower box. */
  useAutoGrow(inputRef, [draft, frameWidth, isHome]);

  /* The message box is one thing: sending the first message carries it from the
     middle of home down to the foot of the chat, and New chat carries it back. Where
     it was is read while rendering, since by the time an effect runs it has moved. */
  const boxWas = useRef<{ home: boolean; at: DOMRect | null }>({ home: isHome, at: null });
  if (boxWas.current.home !== isHome) {
    boxWas.current = { home: isHome, at: frameRef.current?.querySelector('.pnx-composer')?.getBoundingClientRect() ?? null };
  }
  useLayoutEffect(() => {
    travel(frameRef.current?.querySelector<HTMLElement>('.pnx-composer'), boxWas.current.at);
    boxWas.current.at = null;
  }, [isHome]);

  /* Another chat's messages float up into place. Not the first message of a new
     chat: its bubble has its own way in. */
  const chatShown = useRef<string | null | undefined>(undefined);
  const hasTurns = state.turns.length > 0;
  useLayoutEffect(() => {
    if (!hasTurns || chatShown.current === state.id) return;
    chatShown.current = state.id;
    if (isFresh(state.turns[0].createdAt) || prefersReducedMotion()) return;
    transcriptRef.current?.animate?.([{ opacity: 0, translate: '0 10px' }, { opacity: 1, translate: '0 0' }], { duration: 300, easing: 'cubic-bezier(0.23, 1, 0.32, 1)' });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.id, hasTurns]);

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

  /* Your newest message, changed where it stands. Sending makes a new version
     of the exchange; the arrows under the reply go back to the old one, since a
     finished turn is a permanent record (CRS §5.2.3). */
  const [editing, setEditing] = useState<{ id: string; text: string; older?: boolean } | null>(null);
  const savingEdit = useRef(false);
  const [forking, setForking] = useState(false);
  const fork = async (turnId: string) => {
    if (!onFork) return;
    setForking(true);
    try {
      await onFork(turnId);
    } catch (e) {
      setComposerError(`Couldn’t continue in a new chat. ${errorText(e, 'Try again.')}`);
    } finally {
      setForking(false);
    }
  };
  const saveEdit = async () => {
    const text = editing?.text.trim();
    // Enter pressed twice in one tick would otherwise send the edit twice.
    if (!editing || !text || savingEdit.current) return;
    savingEdit.current = true;
    const { id, older } = editing;
    setEditing(null);
    try {
      await (older && onBranch ? onBranch(id, text) : onRetry(id, text));
    } catch (e) {
      setEditing({ id, text, older });
      setComposerError(`Couldn't send the edit. ${errorText(e, 'Try again.')}`);
    } finally {
      savingEdit.current = false;
    }
  };

  /* Select words in a reply and a small "Ask about this" appears above them.
     It quotes the selection into the composer, so a follow-up can point at
     the exact sentence instead of describing where it was. Replies only: the
     person's own words are already theirs to retype. */
  /* The same pill marks the words, or takes a mark off again (lib/marks.ts). */
  const [quoteAt, setQuoteAt] = useState<{ x: number; y: number; below: boolean; text: string; turn?: string; place?: Mark; range?: Range; marked?: Mark; note?: string } | null>(null);
  const onMark = useRef(false);
  const margin = useMargin(state.id, !!state.incognito);
  const keptBefore = useRemembered(state.id, !!state.incognito);
  const notesNow = useRef(margin.notes);
  notesNow.current = margin.notes;
  const [noteDraft, setNoteDraft] = useState<NoteDraft | null>(null);
  const [openNote, setOpenNote] = useState<string | null>(null);
  useEffect(() => {
    setNoteDraft(null);
    setOpenNote(null);
  }, [state.id]);
  useMarkers(transcriptRef, state.id, !isHome, state.id ? knownColour(state.id) : undefined, margin.notes);
  useEffect(() => {
    const read = (e?: MouseEvent) => {
      const sel = window.getSelection();
      const text = sel?.toString() ?? '';
      onMark.current = false;
      const inReply = (n: Node | null) => (n instanceof Element ? n : n?.parentElement)?.closest('[data-reply]');
      const turnOf = (reply: Element) => reply.closest<HTMLElement>('[data-turn]')?.dataset.turn;
      const pill = (reply: Element, range: Range, words: string, marked?: Mark, note?: string) => {
        const rect = range.getBoundingClientRect();
        const below = rect.top < 96;          // no room above, under the top bar
        const turn = canMark() && !state.incognito && !reply.classList.contains('pnx-streaming') ? turnOf(reply) : undefined;
        setQuoteAt({ x: rect.left + rect.width / 2, y: below ? rect.bottom + 8 : rect.top - 8, below, text: words, turn, range, marked, note, place: turn ? marked ?? placeOfRange(reply, range) ?? undefined : undefined });
      };
      if (!sel || sel.isCollapsed || !text.trim() || sel.rangeCount === 0) {
        // A press on marked words: the pill for that mark.
        const reply = e && !(e.target as Element).closest?.('a,button,[role="button"]') ? inReply(sel?.anchorNode ?? null) : null;
        const turn = reply && turnOf(reply);
        const here = turn && sel?.rangeCount ? placeOfPoint(reply, sel.getRangeAt(0)) : null;
        const mark = turn && here ? markAt(turn, here.at, here.of) : undefined;
        const note = here && notesNow.current.find((n) => n.turn_id === turn && n.of === here.of && here.at >= n.at && here.at < n.at + n.size);
        const range = reply && (mark || note) ? rangeOfPlace(reply, mark ?? note!) : null;
        // Only where the press was on the words, not on the empty end of their line.
        const on = range && e && [...range.getClientRects()].some((r) => e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom);
        if (!reply || !range || !on) return setQuoteAt(null);
        onMark.current = true;
        return pill(reply, range, range.toString(), mark, note?.id);
      }
      const reply = inReply(sel.anchorNode);
      if (!reply || reply !== inReply(sel.focusNode)) return setQuoteAt(null);
      return pill(reply, sel.getRangeAt(0).cloneRange(), text);
    };
    // After the browser settles the selection. A press on the pill itself is not a press on the page.
    const onUp = (e: MouseEvent | KeyboardEvent) => {
      if ((e.target as Element | null)?.closest?.('.pnx-quote')) return;
      window.setTimeout(() => read(e instanceof MouseEvent ? e : undefined), 0);
    };
    const onChange = () => {
      if (window.getSelection()?.isCollapsed && !onMark.current) setQuoteAt(null);
    };
    document.addEventListener('mouseup', onUp);
    document.addEventListener('keyup', onUp);
    document.addEventListener('selectionchange', onChange);
    return () => {
      document.removeEventListener('mouseup', onUp);
      document.removeEventListener('keyup', onUp);
      document.removeEventListener('selectionchange', onChange);
    };
  }, [state.incognito]);
  const markSelection = () => {
    if (!quoteAt?.turn || !quoteAt.place) return;
    const { turn, place, range, marked } = quoteAt;
    setQuoteAt(null);
    window.getSelection()?.removeAllRanges();
    if (marked) removeMark(turn, marked);
    else if (range) drawOver(range, () => addMark(turn, place));
    else addMark(turn, place);
  };
  const askAboutSelection = () => {
    if (!quoteAt) return;
    const quote = quoteForReply(quoteAt.text);
    setQuoteAt(null);
    window.getSelection()?.removeAllRanges();
    if (quote) insertLeadIn(quote);
  };

  const paletteMatches = paletteOpen ? matching(commands, paletteFilter) : [];
  const activeCommand = paletteMatches[paletteActiveIndex];

  const composer = (
    <div className={mergeClasses(styles.composerWrap, narrow && styles.composerWrapNarrow, isHome && styles.composerWrapHome)}>
      <div
        className={mergeClasses('pnx-composer', styles.composer, isHome && styles.composerHome, onDesk && 'pnx-askbox')}
        data-long={onDesk && draft.length > 70 ? '' : undefined}
        data-dropping={dropping || undefined}
        data-working={runningTurn && !isHome ? '' : undefined}
      >
        <span className="pnx-orbit" aria-hidden="true"><i /><b /></span>
        {paletteOpen && (
          <CommandPalette
            id={paletteId}
            filter={paletteFilter}
            commands={commands}
            activeIndex={paletteActiveIndex}
            onActiveIndexChange={setPaletteActiveIndex}
            onSelect={runCommand}
          />
        )}
        {attachments.length > 0 && (
          <FileTiles files={attachments} onOpen={(id, name) => setPreview({ id, name })} onRemove={(a) => removeAttachment(a.localId)} onEmpty={() => inputRef.current?.focus()} />
        )}
        <SmoothTextarea
          ref={inputRef}
          value={draft}
          // A command ("/…") is matched as it's typed, so that stays in step.
          smooth={state.turns.length > 12 && !draft.startsWith('/')}
          dir="auto"
          aria-label="Message"
          // The "/" menu is announced as a list whose highlighted entry the
          // screen reader follows; it was a purely visual highlight.
          aria-autocomplete="list"
          aria-controls={paletteOpen && paletteMatches.length ? paletteId : undefined}
          aria-activedescendant={paletteOpen && activeCommand ? `${paletteId}-${activeCommand.id}` : undefined}
          onText={(text) => setDraft(text)}
          onPaste={(e) => {
            // Pasted files become chips, and so does a very long text, unless
            // files can't be attached here: then the text stays in the box.
            const files = Array.from(e.clipboardData?.files ?? []);
            if (!files.length) {
              const long = attachBlocked ? null : pastedAsFile(e.clipboardData?.getData?.('text/plain') ?? '');
              if (!long) return;
              files.push(long);
            }
            e.preventDefault();
            takeFiles(files);
          }}
          onKeyDown={(e) => {
            // Enter that confirms an IME candidate (Chinese, Japanese, Korean
            // input) is part of typing, not a request to send half a word.
            if (e.nativeEvent.isComposing || e.keyCode === 229) return;
            if (paletteOpen) {
              const matches = paletteMatches;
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
                setPaletteDismissed(draft);
                return;
              }
            }
            if (e.key === 'Escape' && runningTurn) {
              e.preventDefault();
              stopReply();
              return;
            }
            if (wantsRecall(e, boxText())) {
              const last = lastPrompt(state.turns.map((t) => t.userText));
              if (last) {
                e.preventDefault();
                setDraft(last);
                // Caret to the end, after React has put the text in.
                requestAnimationFrame(() => {
                  const el = inputRef.current;
                  if (el) el.selectionStart = el.selectionEnd = el.value.length;
                });
              }
              return;
            }
            // Ctrl/Cmd+Enter while a reply is running cuts it off and sends the
            // new message now, instead of queueing it behind the reply.
            if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && runningTurn && (boxText().trim() || attachments.length)) {
              e.preventDefault();
              for (const t of inFlight) onCancel(t.id).catch(() => undefined);
              submit();
              return;
            }
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder={state.id ? (isHome || narrow ? 'Ask anything…' : 'Ask anything… (try / for commands)') : 'Start a new chat to begin…'}
          ghost={isHome ? ghost : null}
          rows={isHome ? 2 : 1}
          resize="none"
          appearance="filled-lighter"
          className={mergeClasses(styles.textarea, isHome && styles.textareaHome)}
          disabled={!state.id}
        />
        <ComposerActions
          canSend={!!state.id && (!!draft.trim() || attachments.length > 0) && !uploading && !failedUpload}
          onSend={submit}
          onAttach={takeFiles}
          attachDisabledReason={attachBlocked}
          running={!!runningTurn}
          onStop={stopReply}
          onInsert={insertLeadIn}
          onOpenToolSettings={onOpenToolSettings}
          onNewFile={state.id && !state.incognito && !artifactId ? (f) => void startFile(f) : undefined}
          filesHere={state.id && !state.incognito && !artifactId ? () => api.artifacts({ conversationId: state.id! }).then((r) => r.artifacts) : undefined}
          onOpenFile={(x) => setArtifactId(x)}
          onOpenSheet={state.id && !state.incognito && !artifactId ? (f) => void fromComputer(f).then(startFile, (e) => setComposerError(errorText(e, 'That file could not be opened.'))) : undefined}
          memoryOff={!!state.memoryOff}
          onToggleMemory={
            state.id && !state.incognito && state.turns.length === 0
              ? () => {
                  onSetMemoryOff?.(!state.memoryOff).catch(() => undefined);
                }
              : undefined
          }
          size={isHome ? 'large' : 'medium'}
          compact
          /* Privacy and model sit inside the composer on both screens. In a
             conversation they used to drop below it in 10px type beside the
             keyboard hint, so the same control moved and shrank between home
             and the first reply. */
          extras={
            <>
              {/* No Privacy Mirror on the web (ARCHITECTURE_WEB D7): promising it would be false. */}
              {!IS_WEB && <PrivacyBadge compact />}
              <ModelPicker onManage={onManageModels} withEffort />
            </>
          }
        />
      </div>
      {sendWhenReady && uploading && (
        <Caption1 role="status" className={styles.composerError}>Sends when the file finishes uploading.</Caption1>
      )}
      {composerError && (
        <MessageBar intent="error" layout="multiline" className={styles.composerError}>
          <MessageBarBody>{composerError}</MessageBarBody>
        </MessageBar>
      )}
      {offline ? (
        <div className="pnx-flow" role="status">
          <div className={mergeClasses(styles.composerHint, styles.offlineHint)}>
            <GooSpinner size="extra-tiny" />
            <Caption1>Reconnecting to Primnox’s background service…</Caption1>
          </div>
        </div>
      ) : (
        /* No standing keyboard hint under the composer: it was the one line of
           instructions on an otherwise quiet screen, and every shortcut is in
           Ctrl+/ and on the rail's rows. Only room to breathe below. */
        <div className={styles.composerFoot} aria-hidden="true" />
      )}
    </div>
  );

  const [sharing, setSharing] = useState(false);
  const shown = useMemo(() => state.turns.filter((t) => !otherVersions.has(t.id)), [state.turns, otherVersions]);
  const topBar = (<>
    <TopBar
      title={conversationTitle}
      home={isHome}
      said={coverShown}
      onOpenSearch={onOpenSearch}
      contextOpen={contextOpen}
      onToggleContext={onToggleContext}
      incognito={state.incognito}
      memoryOff={state.memoryOff}
      onEndIncognito={onEndIncognito}
      onRename={state.id ? onRenameConversation : undefined}
      onAutoRename={state.id && state.turns.length > 0 ? onAutoRename : undefined}
      chatId={state.id}
      onStartIncognito={onStartIncognito}
      onDelete={state.id ? onDeleteConversation : undefined}
      onExport={() => saveArtifact(
        conversationTitle, 'markdown', null,
        chatAsMarkdown(conversationTitle, state.turns.filter((t) => !otherVersions.has(t.id))),
      )}
      onShare={state.id && state.turns.length ? () => setSharing(true) : undefined}
      onFind={() => openFind()}
      onPrint={() => printChat(
        conversationTitle || 'Chat',
        state.turns.filter((t) => !otherVersions.has(t.id)),
        transcriptRef.current,
      )}
      railCollapsed={railCollapsed}
      onExpandRail={onExpandRail}
    />
    {state.id && !state.incognito && (
      <ShareChat open={sharing} onClose={() => setSharing(false)} conversationId={state.id} title={conversationTitle} turns={shown} />
    )}
  </>);
  const days = useMemo(() => dayMarks(state.turns.filter((t) => !otherVersions.has(t.id))), [state.turns, otherVersions]);
  const marks = useMarks();
  const mapItems = useMemo(
    () => state.turns.filter((t) => !otherVersions.has(t.id) && saidOrSent(t)).map((t) => ({ id: t.id, text: saidOrSent(t), marked: !!marks[t.id] || margin.notes.some((n) => n.turn_id === t.id) })),
    [state.turns, otherVersions, marks, margin.notes],
  );

  const askedLines = useMemo(
    () => state.turns.filter(saidOrSent).map((t) => ({ id: t.id, text: byItself(saidOrSent(t)).words, files: t.userText.trim() ? t.assets.filter(wasSent).length : 0 })),
    [state.turns],
  );

  /* Whether a message is done changing, and everything its drawing reads (lib/Frozen.tsx).
     The newest one is never frozen, nor is another version of it: they carry what
     depends on being last (Ask again, Continue). Adding something to a message that can
     change means adding it here. */
  const lastId = state.turns[state.turns.length - 1]?.id;

  /* A long chat opens on its newest messages, where you land anyway, and the older ones
     are drawn a moment later, above, without holding up a click or a key. Not when you
     left it part-way up: then the place you were reading has to be there at once. */
  const [wholeChat, setWholeChat] = useState<string | null>(null);
  const firstShown =
    state.turns.length > LONG_CHAT && wholeChat !== state.id && !(state.id && readingAt.current.has(state.id))
      ? state.turns.length - SHOWN_FIRST
      : 0;
  useEffect(() => {
    const id = state.id;
    if (!id || wholeChat === id) return undefined;
    if (firstShown === 0) {
      // An empty one too: the chat left for it is then no longer the whole one.
      setWholeChat(id);
      return undefined;
    }
    const t = window.setTimeout(() => startTransition(() => setWholeChat(id)), 50);
    return () => window.clearTimeout(t);
  }, [state.id, state.turns.length, wholeChat, firstShown]);
  const settled = (t: ConversationState['turns'][number]): { frozen: boolean; deps: readonly unknown[] } => {
    const v = versions.get(t.id);
    const busy = editing?.id === t.id || t.id === lastId || !!v?.ids.includes(lastId ?? '') || !TERMINAL.includes(t.status);
    const arts = t.artifacts ?? [];
    return {
      frozen: !busy,
      deps: [
        t,
        !!runningTurn,
        v ? `${v.index} ${v.ids.join()}` : '',
        copied === t.id ? (copiedPlain ? 2 : 1) : copied === `you-${t.id}` ? 3 : 0,
        copyFailed === t.id,
        historyRuns[t.id],
        keptBefore[t.id],
        arts.map((a) => artifactLatest(a.id)).join(),
        arts.some((a) => a.id === artifactId) && artifactId,
        studyAnswers[t.id],
        dismissedDrift.has(t.id),
        retried.has(t.id),
        retrying === t.id,
        speech.available,
        speech.reading === t.id,
        rated[t.id],
        rateError === t.id,
        askingWhy === t.id,
        otherModels,
        tracingOn || watched.has(t.id),
        days.get(t.id),
        narrow,
        forking,
        state.incognito,
        state.id,
        styles,
      ],
    };
  };

  const body =
    isHome ? (
      <div className={styles.root} {...dropProps}>
        {(!onDesk || railCollapsed) && topBar}
        {notice}
        <ChatHome
          accountName={accountName}
          projectName={projectName}
          incognito={state.incognito}
          resumeTitle={resumeTitle}
          onResume={onResume}
          onPickSuggestion={insertLeadIn}
          onHint={setGhost}
          disabled={!state.id}
          composer={composer}
        />
      </div>
    ) : (
      <div className={styles.root} {...dropProps}>
        {topBar}
        {notice}
        {/* A chat still filling in is kept at its end: without this, a match found meanwhile was
            scrolled to and then scrolled away from (a search opened the chat and showed its last lines). */}
        <FindBar scroller={transcriptRef} onMove={() => { followEnd.current = false; setAwayFromEnd(true); }} />
        {/* Only where there is an empty margin beside the words for it. */}
        {frameWidth >= 860 && !artifactId && !dockedFile && !(contextOpen && !contextOverlay) && <ChatMap scroller={transcriptRef} items={mapItems} />}
        <AskedLine scroller={transcriptRef} asked={askedLines} />
        <SaveAsArtifactContext.Provider value={state.incognito ? null : saveAsArtifact}>
        <div className={mergeClasses('pnx-fade-edges', styles.transcript, narrow && styles.transcriptNarrow)} ref={transcriptRef} onScroll={onTranscriptScroll}>
          <MarginNotes scroller={transcriptRef} margin={margin} draft={noteDraft} onDraft={setNoteDraft} open={openNote} onOpen={setOpenNote} />
          {retryableFailed.length > 1 && (
            <MessageBar intent="warning" layout="multiline" className={styles.retryAll}>
              <MessageBarBody>
                <MessageBarTitle>{retryableFailed.length} replies failed</MessageBarTitle>
                {retryingAll ? `Retrying ${retryingAll.done} of ${retryingAll.total}…` : 'They can be retried together, one after another.'}
              </MessageBarBody>
              <MessageBarActions>
                <Button size="small" className={busyButtonClass('retry', !!retryingAll)} icon={<PnxRefresh />} disabled={!!retryingAll} onClick={retryAll}>
                  Retry all
                </Button>
              </MessageBarActions>
            </MessageBar>
          )}
          <FinishAnnouncer turns={state.turns} scope={state.id ?? ''} />
          <WebSourcesContext.Provider value={sourceMap}>
          {state.turns.map((t, i) => i < firstShown || otherVersions.has(t.id) ? null : (
            <SafetyNet key={t.id} of={t.status} instead={(retry) => <PlainTurn asked={t.userText} answered={t.assistantText} retry={retry} />}>
            <Frozen {...settled(t)} render={() => (<>
            {days.has(t.id) && <div className={styles.day} data-find-skip><Caption1>{days.get(t.id)}</Caption1></div>}
            <div data-turn={t.id} className={mergeClasses('pnx-turn', styles.turn)}>
              {editing?.id === t.id ? (
                <div className={styles.editBox}>
                  <Textarea
                    aria-label="Edit your message"
                    autoFocus
                    rows={3}
                    resize="vertical"
                    value={editing.text}
                    onChange={(_, d) => setEditing({ ...editing, text: d.value })}
                    onKeyDown={(e) => {
                      if (e.key === 'Escape') {
                        e.preventDefault();
                        e.stopPropagation();
                        setEditing(null);
                      } else if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                        e.preventDefault();
                        void saveEdit();
                      }
                    }}
                  />
                  <div className={styles.editActions}>
                    <Button size="small" appearance="subtle" onClick={() => setEditing(null)}>Cancel</Button>
                    <Button size="small" appearance="primary" disabled={!editing.text.trim() || !!runningTurn} onClick={() => void saveEdit()}>
                      {editing.older ? 'Send in a new chat' : 'Send'}
                    </Button>
                  </div>
                </div>
              ) : !t.userText.trim() && t.assets.some(wasSent) ? null /* only files: they are the message, below */ : (
              <div className={mergeClasses('pnx-user-row', styles.userRow)}>
                {t.userText.trim() && (
                  <Tooltip content={copied === `you-${t.id}` ? 'Copied' : 'Copy your message'} relationship="label">
                    <Button
                      className="pnx-edit-last"
                      size="small"
                      appearance="subtle"
                      icon={copied === `you-${t.id}` ? <PnxCheck className="pnx-pop" /> : <PnxCopy />}
                      onClick={() => void copyReply(`you-${t.id}`, byItself(t.userText).words)}
                    />
                  </Tooltip>
                )}
                {(() => {
                  const latest = i === state.turns.length - 1 || !!versions.get(t.id)?.ids.includes(state.turns[state.turns.length - 1].id);
                  if (runningTurn || !t.userText.trim() || (!latest && (!onBranch || state.incognito))) return null;
                  return (
                    <Tooltip content={latest ? 'Edit and ask again' : 'Edit in a new chat'} relationship="label">
                      <Button
                        className="pnx-edit-last"
                        size="small"
                        appearance="subtle"
                        icon={<PnxEdit />}
                        onClick={() => setEditing({ id: t.id, text: byItself(t.userText).words, older: !latest })}
                      />
                    </Tooltip>
                  );
                })()}
                {i === 0 && !state.incognito && t.userText.trim() && wordCount(t.userText) !== 'many' ? (
                  <Cover id={state.id ?? t.id} text={byItself(t.userText).words} hidden={t.hidden} />
                ) : (
                <div data-jump="prompt" data-words={wordCount(byItself(t.userText).words)} className={mergeClasses('pnx-you', styles.userBubble, isFresh(t.createdAt) && 'pnx-bubble-in')}>
                  <span className={styles.speaker}>You:</span>
                  {wordCount(byItself(t.userText).words) === 'many' ? (
                    <LongMessage text={byItself(t.userText).words} hidden={t.hidden} className={styles.userText} />
                  ) : (
                    <Body1 className={mergeClasses('pnx-you-words', styles.userText)} dir="auto">
                      {t.userText.trim() ? <HiddenWords text={byItself(t.userText).words} hidden={t.hidden} /> : 'A file that has since been deleted.'}
                    </Body1>
                  )}
                  {byItself(t.userText).when && <Caption1 className={styles.byItself}>Asked by your calendar, {byItself(t.userText).when}</Caption1>}
                </div>
                )}
              </div>
              )}

              {t.assets.some(wasSent) && (
                <SentFiles files={t.assets.filter(wasSent)} alone={!t.userText.trim()} onOpen={(id, name) => setPreview({ id, name })} />
              )}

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
                    <PermissionPrompt key={p.id} request={askInWords(p)} onResolve={api.resolvePermission} />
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
                  {/* Until the reply's first word they are behind the line that says what it is doing
                      (PendingStatus), then here: two rows, or one line that opens. */}
                  {(() => {
                    const steps = t.toolCalls.filter((c) => stepShown(c));
                    const live = !TERMINAL.includes(t.status);
                    if (!steps.length || (live && !t.error && !t.assistantText.trim())) return null;
                    // Back at work after some words: the same line, where the steps are.
                    if (live && steps.some((c) => c.status === 'running')) {
                      return <div data-jump="tool"><PendingStatus status={t.status} toolCalls={t.toolCalls} since={t.createdAt} /></div>;
                    }
                    const rows = (jump?: 'tool') => (
                      <div className="pnx-thread" data-jump={jump}>
                        {steps.map((c, i) => <ToolCallRow key={`${c.name}-${i}`} call={c} />)}
                      </div>
                    );
                    return steps.length < 3 ? rows('tool') : <div data-jump="tool"><StepsDone said={stepsSaid(steps)}>{rows()}</StepsDone></div>;
                  })()}
                  {t.executions.map((x) => (
                    <ExecutionRun
                      key={x.id}
                      execution={x}
                      onOpenArtifact={(id, name) => {
                        filesShown.current.add(id);
                        setArtifactId(null);
                        setDockedFile({ id, name });
                      }}
                    />
                  ))}
                  {pastRuns(historyRuns[t.id] ?? [], t.toolCalls.length > 0).map((run) => (
                    <Caption1 key={run.key} block title={run.detail || undefined} className={mergeClasses(styles.runRow, run.failed && styles.runFailed)}>
                      {run.text}
                    </Caption1>
                  ))}
                  {/* The files you sent sit with your message, above. */}
                  {(() => {
                    const made = madeFiles(t.assets.filter((a) => !wasSent(a)));
                    const open = (id: string, name: string) => {
                      filesShown.current.add(id);
                      setArtifactId(null);
                      setDockedFile({ id, name });
                    };
                    return (
                      <>
                        <MadePictures files={made.filter((a) => PICTURE.test(a.name))} onOpen={open} />
                        <AssetChips assets={made.filter((a) => !PICTURE.test(a.name))} onOpen={open} />
                      </>
                    );
                  })()}
                  {(t.artifacts ?? []).map((a) => (
                    <ArtifactCard
                      key={a.id}
                      id={a.id}
                      title={a.title}
                      kind={a.kind}
                      language={a.language}
                      version={a.version}
                      latest={artifactLatest(a.id)}
                      active={artifactId === a.id}
                      onOpen={openArtifact}
                    />
                  ))}
                  {t.workspaces.map((w) => (
                    <CanvasBlock
                      key={w.id}
                      id={w.id}
                      title={w.title}
                      version={w.version}
                      pinned
                      behind={w.kind === 'node' || w.kind === 'python' ? madeByScript(t) : undefined}
                      onOpen={onOpenDocument ? () => onOpenDocument(w.id) : undefined}
                    />
                  ))}

                  {/* Line breaks alone are no reply: measured 2026-12-20, a deck explanation stopped
                      after 11 minutes had kept 31 of them, shown as a blank reply "incomplete"
                      instead of "Stopped before replying" with Try again. */}
                  {t.assistantText.trim() ? (
                    <>
                      <SayContext.Provider value={sayFromCard}>
                        <MarkdownMessage text={t.assistantText} turnId={t.id} streaming={!TERMINAL.includes(t.status)} />
                      </SayContext.Provider>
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
                      <span className={styles.stoppedRow}>
                        <Caption1 className={styles.stopped}>Stopped before replying.</Caption1>
                        {!retried.has(t.id) && (
                          <Button
                            size="small"
                            appearance="subtle"
                            icon={<PnxRefresh />}
                            disabled={retrying === t.id}
                            onClick={() => void retry(t.id)}
                          >
                            Try again
                          </Button>
                        )}
                      </span>
                    ) : t.status === 'completed' ? (
                      /* Finished, but with nothing at all to show: no text,
                         no steps, no files. Under the question there was only
                         a timestamp, which read as the reply failing to load.
                         A turn that only used tools is not this. */
                      !t.toolCalls.length &&
                      !t.computer.length &&
                      !t.executions.length &&
                      t.assets.every(wasSent) &&
                      !t.workspaces.length &&
                      !(t.artifacts ?? []).length &&
                      !t.permissions.length &&
                      !t.questions.length && <Caption1 className={styles.stopped}>Finished without writing a reply.</Caption1>
                    ) : (
                      !TERMINAL.includes(t.status) && (
                        <PendingStatus
                          status={t.status}
                          toolCalls={t.toolCalls}
                          since={t.createdAt}
                          waitingAhead={t.waitingAhead}
                          checking={t.checking}
                          behindReply={waitsForReplyAbove(state.turns, i)}
                          onSendNow={
                            // Only the first one waiting: the ones behind it follow in order.
                            waitsForReplyAbove(state.turns, i) && !state.turns.slice(0, i).some((x) => x.status === 'queued')
                              ? () => {
                                  for (const ahead of state.turns.slice(0, i)) {
                                    if (!TERMINAL.includes(ahead.status)) onCancel(ahead.id).catch(() => undefined);
                                  }
                                }
                              : undefined
                          }
                          onEdit={() => {
                            // Back into the box, after anything already typed there.
                            setDraft((d) => [d.trim(), t.userText].filter(Boolean).join('\n\n'));
                            filesBackInBox([t]);
                            onCancel(t.id).catch(() => undefined);
                          }}
                          onRemove={() => { onCancel(t.id).catch(failed('Could not take that message out of the queue.')); }}
                        />
                      )
                    ))
                  )}

                  <Remembered before={keptBefore[t.id]} now={t.remembered} onOpenMemory={onOpenMemory} />
                  <Listed calls={t.toolCalls} onOpen={onOpenTodo} />

                  {/* A reply that is running but has shown nothing for two minutes. */}
                  <QuietNotice
                    live={!TERMINAL.includes(t.status) && t.status !== 'queued'}
                    signature={`${t.status}|${t.assistantText.length}|${t.toolCalls.length}|${t.thinking?.length ?? 0}`}
                  />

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
                        {/* Only on the newest reply: continuing an older one
                            would add the rest after a different question. */}
                        {(n.code === 'reply_cut_off' || n.code === 'step_limit') && !runningTurn && t.id === state.turns[state.turns.length - 1]?.id && (
                          <MessageBarActions>
                            <Button
                              size="small"
                              onClick={() =>
                                askFromArtifact(
                                  n.code === 'step_limit'
                                    ? 'Carry on with the task from where you stopped.'
                                    : 'Continue exactly from where you stopped.',
                                )
                              }
                            >
                              Continue
                            </Button>
                          </MessageBarActions>
                        )}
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
                            icon={<PnxRefresh />}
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
                          onClick={() => setDismissedDrift(rememberDismissed(t.id))}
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
                    <MessageBar intent="error" layout="multiline" data-jump="error">
                      <MessageBarBody>
                        <MessageBarTitle>That reply didn’t arrive.</MessageBarTitle>
                        {t.error.message ?? 'The reply stopped without a reason from the model. Try again, or check the model under Settings › Models.'}
                      </MessageBarBody>
                      {/* Retry makes a new turn that references this one
                          (§5.2.3); an error the runtime marked
                          non-retryable gets no button, since pressing it
                          would only fail the same way. */}
                      {t.error.retryable !== false && !retried.has(t.id) && (
                        <MessageBarActions>
                          <Button
                            size="small"
                            icon={<PnxRefresh />}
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
                    {(() => {
                      const v = versions.get(t.id);
                      if (!v) return null;
                      const go = (to: number) =>
                        setPickedVersion((p) => ({ ...p, [v.key]: { id: v.ids[to], of: v.ids.length } }));
                      return (
                        <span className={styles.versions}>
                          <Button size="small" appearance="subtle" icon={<PnxChevronLeft />} aria-label="Previous version"
                            disabled={v.index === 0} onClick={() => go(v.index - 1)} />
                          <Caption1 aria-label={`Version ${v.index + 1} of ${v.ids.length}`}>{v.index + 1} / {v.ids.length}</Caption1>
                          <Button size="small" appearance="subtle" icon={<PnxChevronRight />} aria-label="Next version"
                            disabled={v.index === v.ids.length - 1} onClick={() => go(v.index + 1)} />
                        </span>
                      );
                    })()}
                    {copyFailed === t.id && (
                      <Caption1 role="status">Couldn't copy — select the text and copy it instead.</Caption1>
                    )}
                    {t.assistantText && TERMINAL.includes(t.status) && (
                      <span className={styles.copyPair}>
                        <Tooltip
                          content={copied === t.id ? (copiedPlain ? 'Copied as plain text' : 'Copied') : 'Copy reply'}
                          relationship="label"
                        >
                          <Button
                            size="small"
                            appearance="subtle"
                            icon={copied === t.id ? <PnxCheck className="pnx-pop" /> : <PnxCopy />}
                            onClick={() => copyReply(t.id, t.assistantText)}
                          />
                        </Tooltip>
                        <Menu positioning="below-start">
                          <MenuTrigger disableButtonEnhancement>
                            <Tooltip content="Copy or save" relationship="label">
                              <Button size="small" appearance="subtle" className={styles.copyMore} icon={<PnxChevronDown />} />
                            </Tooltip>
                          </MenuTrigger>
                          <MenuPopover>
                            <MenuList>
                              <MenuItem icon={<PnxCopy />} onClick={() => copyReply(t.id, t.assistantText)}>
                                Copy as Markdown
                              </MenuItem>
                              <MenuItem icon={<PnxTextLines />} onClick={() => copyReply(t.id, t.assistantText, true)}>
                                Copy as plain text
                              </MenuItem>
                              {!state.incognito && t.status === 'completed' && (
                                <>
                                  <MenuDivider />
                                  <MenuItem
                                    icon={<PnxBookmark />}
                                    onClick={() =>
                                      saveAsArtifact(replyTitle(t.assistantText, t.userText), 'markdown', t.assistantText).catch((e) =>
                                        setComposerError(`That reply wasn’t saved. ${errorText(e, 'Try again.')}`),
                                      )
                                    }
                                  >
                                    Save to Library
                                  </MenuItem>
                                  {narrow && onFork && (
                                    <MenuItem icon={<PnxBranch />} disabled={forking} onClick={() => void fork(t.id)}>
                                      Continue in a new chat
                                    </MenuItem>
                                  )}
                                </>
                              )}
                            </MenuList>
                          </MenuPopover>
                        </Menu>
                      </span>
                    )}
                    {/* Read aloud (tracker 1.12): only with a voice on this
                        device, so the reply never goes to an online voice. */}
                    {speech.available && t.assistantText && TERMINAL.includes(t.status) && (
                      <Tooltip content={speech.reading === t.id ? 'Stop reading' : 'Read aloud'} relationship="label">
                        <Button
                          size="small"
                          appearance="subtle"
                          aria-pressed={speech.reading === t.id}
                          icon={
                            speech.reading === t.id ? (
                              <span className="pnx-speaking" aria-hidden="true">
                                <i />
                                <i />
                                <i />
                              </span>
                            ) : (
                              <PnxSpeaker />
                            )
                          }
                          onClick={() => speech.toggle(t.id, t.assistantText)}
                        />
                      </Tooltip>
                    )}
                    {t.status === 'completed' && t.assistantText && !state.incognito && (
                      <>
                        <Tooltip content={rated[t.id]?.rating === 1 ? 'You liked this · click to undo' : 'Good reply'} relationship="label">
                          <Button
                            size="small"
                            appearance="subtle"
                            aria-pressed={rated[t.id]?.rating === 1}
                            icon={rated[t.id]?.rating === 1 ? <PnxThumbUpFilled className="pnx-pop" /> : <PnxThumbUp />}
                            onClick={() => void rate(t.id, 1)}
                          />
                        </Tooltip>
                        <Tooltip content={rated[t.id]?.rating === -1 ? 'You disliked this · click to undo' : 'Bad reply'} relationship="label">
                          <Button
                            size="small"
                            appearance="subtle"
                            aria-pressed={rated[t.id]?.rating === -1}
                            icon={rated[t.id]?.rating === -1 ? <PnxThumbDownFilled className="pnx-pop" /> : <PnxThumbDown />}
                            onClick={() => void rate(t.id, -1)}
                          />
                        </Tooltip>
                      </>
                    )}
                    {rateError === t.id && <Caption1 role="status">Couldn't save that. Try again.</Caption1>}
                    {/* Ask the last question again. The reply above stays, so
                        the two can be compared; it's offered on the newest
                        finished reply only, and not while anything runs. */}
                    {t.status === 'completed' &&
                      (t.assistantText || !!t.artifacts?.length) &&
                      t.id === state.turns[state.turns.length - 1]?.id &&
                      !runningTurn &&
                      !retried.has(t.id) && (
                        <span className={styles.copyPair}>
                          <Tooltip content="Ask again for a new reply" relationship="label">
                            <Button
                              size="small"
                              appearance="subtle"
                              icon={<PnxRefresh />}
                              className={busyButtonClass('retry', retrying === t.id)}
                              disabled={retrying === t.id}
                              onClick={() => retry(t.id)}
                            />
                          </Tooltip>
                          {(
                            <Menu positioning="below-start">
                              <MenuTrigger disableButtonEnhancement>
                                <Tooltip content="Change this reply" relationship="label">
                                  <Button
                                    size="small"
                                    appearance="subtle"
                                    className={styles.copyMore}
                                    icon={<PnxChevronDown />}
                                    disabled={retrying === t.id}
                                  />
                                </Tooltip>
                              </MenuTrigger>
                              <MenuPopover>
                                <MenuList>
                                  {ADJUST.map(([how, label, icon]) => (
                                    <MenuItem key={how} icon={icon} onClick={() => retry(t.id, { adjust: how })}>
                                      {label}
                                    </MenuItem>
                                  ))}
                                  {otherModels.length > 0 && <MenuDivider />}
                                  {otherModels.length > 0 && (
                                    <MenuGroup>
                                      <MenuGroupHeader>Ask another model</MenuGroupHeader>
                                      {otherModels.map((m) => (
                                    <MenuItem key={m.name} onClick={() => retry(t.id, { profile: m.name })}>
                                      {m.model ? `${m.name} · ${m.model}` : m.name}
                                    </MenuItem>
                                  ))}
                                    </MenuGroup>
                                  )}
                                </MenuList>
                              </MenuPopover>
                            </Menu>
                          )}
                        </span>
                      )}
                    {/* A phone has no room for it here: it is in the Copy menu there. */}
                    {!narrow && onFork && t.status === 'completed' && !state.incognito && (t.assistantText || !!t.artifacts?.length) && (
                      <Tooltip content="Continue in a new chat from here" relationship="label">
                        <Button
                          size="small"
                          appearance="subtle"
                          icon={<PnxBranch />}
                          disabled={forking}
                          onClick={() => void fork(t.id)}
                        />
                      </Tooltip>
                    )}
                    {(tracingOn || watched.has(t.id)) && (
                      <Tooltip content="What happened in this turn, step by step" relationship="description">
                        <Button size="small" appearance="subtle" icon={<PnxDocumentSearch />} onClick={() => setTraceTurn(t.id)}>
                          Trace
                        </Button>
                      </Tooltip>
                    )}
                    {!IS_WEB && !tracingOn && !watched.has(t.id) && !TERMINAL.includes(t.status) && (
                      <Tooltip content="Record a trace of this turn while it runs" relationship="description">
                        <Button
                          size="small"
                          appearance="subtle"
                          icon={<PnxRecord />}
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
                    {t.id === state.turns[state.turns.length - 1]?.id && (t.contextUsed?.summarized || t.contextUsed?.dropped) ? (
                      <Caption1
                        className={styles.messageTime}
                        title="This chat is long, so the model reads a summary of its oldest messages to stay within its window. Nothing is deleted."
                      >
                        {t.contextUsed.summarized
                          ? 'Earlier messages read as a summary'
                          : `${t.contextUsed.dropped} earlier message${t.contextUsed.dropped === 1 ? '' : 's'} left out`}
                      </Caption1>
                    ) : null}
                    {/* Once there is a reply to date: under "Thinking…" it read as part of it. */}
                    {t.createdAt > 0 && TERMINAL.includes(t.status) && <Caption1 className={styles.messageTime}>{messageStamp(t.createdAt)}</Caption1>}
                  </div>
                  {askingWhy === t.id && (
                    <div className={mergeClasses('pnx-pop', styles.whyRow)} role="group" aria-label="What was wrong with this reply?">
                      <Caption1>What was wrong?</Caption1>
                      {WHY.map(([id, label]) => (
                        <Button key={id} size="small" shape="circular" onClick={() => void rate(t.id, -1, id)}>
                          {label}
                        </Button>
                      ))}
                      {t.id === state.turns[state.turns.length - 1]?.id && !runningTurn && !retried.has(t.id) && (
                        <Button
                          size="small"
                          appearance="primary"
                          shape="circular"
                          icon={<PnxRefresh />}
                          onClick={() => {
                            setAskingWhy(null);
                            void retry(t.id);
                          }}
                        >
                          Try again
                        </Button>
                      )}
                      <Button size="small" appearance="subtle" onClick={() => setAskingWhy(null)}>
                        Not now
                      </Button>
                    </div>
                  )}
                </div>
              </div>
            </div>
            </>)} />
            </SafetyNet>
          ))}
          </WebSourcesContext.Provider>
          {/* Not a div: the newest reply's buttons are kept in view by being in the last of those (reset.css). */}
          <section className={mergeClasses(styles.turn, styles.dropRow)}><ChatDrop turn={state.turns[state.turns.length - 1]} /></section>
        </div>
        </SaveAsArtifactContext.Provider>
        <div className={styles.jumpDock}>
          {jumped && (
            <Caption1 key={jumped.n} role="status" className={mergeClasses('pnx-pop', styles.jumpNote)}>
              {jumped.text}
            </Caption1>
          )}
          {awayFromEnd && (
            <Tooltip content="Jump to the latest" relationship="label">
              <Button
                shape="circular"
                icon={<PnxArrowDown />}
                className={mergeClasses('pnx-jump', styles.jump)}
                onClick={jumpToEnd}
              />
            </Tooltip>
          )}
        </div>
        {composer}
      </div>
    );

  return (
    <div className={styles.frame} ref={frameRef}>
      {body}
      {dropping && (
        <div className="pnx-dropzone" aria-hidden="true">
          <span className="pnx-dropzone-drop" />
          <Body1>{attachBlocked ? `${attachBlocked}.` : 'Drop to attach'}</Body1>
        </div>
      )}
      {artifactId && contextOverlay && (
        <div className={styles.panelScrim} style={{ zIndex: 21 }} onClick={() => setArtifactId(null)} aria-hidden="true" />
      )}
      {artifactId && (
        <div
          data-no-swipe className={contextOverlay ? styles.panelOverlay : undefined}
          style={contextOverlay ? { zIndex: 22, width: overlayWidth } : { display: 'contents' }}
        >
          <ArtifactPanel
            id={artifactId}
            liveVersion={artifactLatest(artifactId)}
            onClose={closeArtifact}
            focusToken={artifactFocus}
            siblings={chatArtifacts}
            onSwitch={setArtifactId}
            onNamed={nameAfter}
            onAsk={state.connected ? askFromArtifact : undefined}
            working={!!runningTurn}
            resizable={!contextOverlay}
            autoFix={!draft.trim() && state.connected && fixesPages() && worthFixing(state.turns[state.turns.length - 1], artifactId, artifactLatest(artifactId) ?? 0) && sawRunning.current.has(state.turns[state.turns.length - 1]?.id ?? '')}
          />
        </div>
      )}
      {dockedFile && !artifactId && !isHome && contextOverlay && (
        <div className={styles.panelScrim} style={{ zIndex: 21 }} onClick={() => setDockedFile(null)} aria-hidden="true" />
      )}
      {dockedFile && !artifactId && !isHome && (
        <div
          data-no-swipe className={contextOverlay ? styles.panelOverlay : undefined}
          style={contextOverlay ? { zIndex: 22, width: overlayWidth } : { display: 'contents' }}
        >
          <FilePreviewDialog
            target={dockedFile}
            docked
            resizable={!contextOverlay}
            onClose={() => setDockedFile(null)}
            siblings={conversationFiles.map((f) => ({ id: f.id, name: f.name }))}
            onNavigate={setDockedFile}
          />
        </div>
      )}
      {contextOpen && !isHome && contextOverlay && (
        <div className={styles.panelScrim} onClick={onToggleContext} aria-hidden="true" />
      )}
      {contextOpen && !isHome && (
        <div data-no-swipe className={contextOverlay ? styles.panelOverlay : undefined} style={contextOverlay ? undefined : { display: 'contents' }}>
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
            resizable={!contextOverlay}
          />
        </div>
      )}
      {quoteAt && !isHome && (
        <div
          className={mergeClasses('pnx-quote', styles.quoteFloat)}
          style={{ left: quoteAt.x, top: quoteAt.y, transform: `translate(-50%, ${quoteAt.below ? '0' : '-100%'})` }}
        >
          <Button
            size="small"
            shape="circular"
            icon={<PnxQuote />}
            // Keep the selection while the press lands.
            onMouseDown={(e) => e.preventDefault()}
            onClick={askAboutSelection}
          >
            Ask about this
          </Button>
          {quoteAt.turn && quoteAt.place && (
            <Button size="small" shape="circular" icon={<PnxPaintbrush />} onMouseDown={(e) => e.preventDefault()} onClick={markSelection}>
              {quoteAt.marked ? 'Remove mark' : 'Mark'}
            </Button>
          )}
          {quoteAt.turn && quoteAt.place && (
            <Button
              size="small"
              shape="circular"
              icon={<PnxEdit />}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => {
                const { turn, place, note } = quoteAt;
                setQuoteAt(null);
                window.getSelection()?.removeAllRanges();
                if (note) setOpenNote(note);
                else setNoteDraft({ turn: turn!, place: place! });
              }}
            >
              {quoteAt.note ? 'Your note' : 'Note'}
            </Button>
          )}
        </div>
      )}
      <FilePreviewDialog
        target={preview}
        onClose={() => setPreview(null)}
        siblings={state.turns.flatMap((t) => t.assets.map((a) => ({ id: a.id, name: a.name })))}
        onNavigate={setPreview}
      />
      <CommandDialog
        open={!!makingCommand}
        startText={makingCommand?.text}
        list={mine.list}
        save={mine.save}
        onClose={() => {
          setMakingCommand(null);
          focusComposer();
        }}
      />
      <TraceDialog turnId={traceTurn} onClose={() => setTraceTurn(null)} />
    </div>
  );
}
