import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Avatar,
  Body1,
  Body1Strong,
  Button,
  Caption1,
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
import { ArrowClockwiseRegular, CheckmarkRegular, CopyRegular, DocumentSearchRegular, RecordRegular, WarningRegular } from '@fluentui/react-icons';
import { PrimnoxMark } from '@primnox/ui';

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
  TERMINAL,
  ToolCallRow,
} from '@primnox/ui';

const useStyles = makeStyles({
  frame: { flex: 1, display: 'flex', minHeight: 0, minWidth: 0 },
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
}: {
  state: ConversationState;
  conversationTitle: string;
  onSend: (text: string, assetIds?: string[]) => Promise<void>;
  onCancel: (turnId: string) => Promise<unknown>;
  onRetry: (turnId: string) => Promise<unknown>;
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
}) {
  const styles = useStyles();
  const [draft, setDraft] = useState('');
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
    setComposerError(null);
    for (const file of files) {
      const localId = `${Date.now()}-${Math.random().toString(36).slice(2)}`;
      setAttachments((list) => [...list, { localId, id: null, name: file.name, status: 'uploading' }]);
      try {
        const asset = await api.upload(file, state.id);
        setAttachments((list) =>
          list.map((a) =>
            a.localId === localId ? { ...a, id: asset.id, name: asset.original_name ?? file.name, status: 'ready' } : a,
          ),
        );
      } catch (e) {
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
  const runningTurn = [...state.turns].reverse().find((t) => !TERMINAL.includes(t.status));

  /* Every file the conversation has touched, for the Context panel — the
     turn's own list is filled from asset.ready events and from history. */
  const conversationFiles = useMemo(() => {
    const seen = new Map<string, { id: string; name: string; kind: string }>();
    for (const t of state.turns) for (const a of t.assets) if (!seen.has(a.id)) seen.set(a.id, a);
    for (const a of sentFiles) if (!seen.has(a.id)) seen.set(a.id, a);
    return [...seen.values()];
  }, [state.turns, sentFiles]);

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
  useEffect(() => {
    setHistoryRuns({});
  }, [state.id]);
  useEffect(() => {
    const candidates = state.turns
      .slice(-HISTORY_RUN_TURNS)
      .filter((t) => TERMINAL.includes(t.status) && t.executions.length === 0 && !(t.id in historyRuns));
    if (candidates.length === 0) return;
    let live = true;
    Promise.all(
      candidates.map((t) =>
        api
          .executions(t.id)
          .then((d: { executions?: HistoryRun[] }) => [t.id, d.executions ?? []] as const)
          .catch(() => [t.id, [] as HistoryRun[]] as const),
      ),
    ).then((pairs) => {
      if (live) setHistoryRuns((prev) => ({ ...prev, ...Object.fromEntries(pairs) }));
    });
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.turns]);

  /* One at a time on purpose: the backend already serialises model work per
     conversation, so firing every retry at once only queues behind itself, and
     sequential gives the counter something honest to report. */
  const retryableFailed = state.turns.filter((t) => t.status === 'failed' && t.error?.retryable !== false);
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

  const copyReply = async (turnId: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopied(turnId);
    window.setTimeout(() => setCopied((c) => (c === turnId ? null : c)), 1600);
  };

  const retry = async (turnId: string) => {
    setRetrying(turnId);
    try {
      await onRetry(turnId);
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
    sendingRef.current = true;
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
  };

  const isHome = !state.id || state.turns.length === 0;

  /* A lead-in from the Tools menu replaces an empty draft and is prepended to
     one that has text, so choosing a tool never throws away what was typed. */
  const insertLeadIn = (text: string) => setDraft((d) => (d.trim() ? `${text}${d}` : text));

  const composer = (
    <div className={mergeClasses(styles.composerWrap, isHome && styles.composerWrapHome)}>
      <div className={mergeClasses(styles.composer, isHome && styles.composerHome)}>
        {paletteOpen && (
          <CommandPalette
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
          value={draft}
          onChange={(_, data) => setDraft(data.value)}
          onKeyDown={(e) => {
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
          canSend={!!state.id && !!draft.trim() && !uploading}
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
          onStop={() => runningTurn && onCancel(runningTurn.id).catch(() => undefined)}
          onInsert={insertLeadIn}
          onOpenToolSettings={onOpenToolSettings}
          size={isHome ? 'large' : 'medium'}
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
          onPickSuggestion={setDraft}
          disabled={!state.id}
          composer={composer}
        />
      </div>
    ) : (
      <div className={styles.root}>
        {topBar}
        <div className={styles.transcript}>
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
            <div key={t.id} className={styles.turn}>
              <div className={styles.assistantRow}>
                <Avatar size={28} name={accountName ?? 'You'} color="colorful" aria-hidden="true" />
                <div className={styles.assistantBody}>
                  <div className={styles.messageHead}>
                    <Body1Strong>You</Body1Strong>
                    {t.createdAt > 0 && <Caption1 className={styles.messageTime}>{timeFormat.format(new Date(t.createdAt))}</Caption1>}
                  </div>
                  <Body1 className={styles.userText}>{t.userText}</Body1>
                </div>
              </div>

              {(t.assistantText || t.status !== 'queued') && (
                <div className={styles.assistantRow}>
                  <Avatar size={28} name="Primnox" icon={<PrimnoxMark size={16} />} color="brand" aria-label="Primnox" />
                  <div className={styles.assistantBody}>
                    <div className={styles.messageHead}>
                      <Body1Strong>Primnox</Body1Strong>
                      {t.createdAt > 0 && <Caption1 className={styles.messageTime}>{timeFormat.format(new Date(t.createdAt))}</Caption1>}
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
                      <QuestionPrompt key={q.id} question={q} onAnswer={onSend} />
                    ))}
                    {/* Desktop tools are left out of the generic rows because
                        each already appears in its window's timeline — as an
                        action against the thing it touched, which a bare
                        `type_into` row cannot say. */}
                    {t.computer.map((s) => (
                      <ComputerTimeline key={s.id} session={s} />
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
                      <CanvasBlock key={w.id} id={w.id} title={w.title} version={w.version} />
                    ))}

                    {t.assistantText ? (
                      <MarkdownMessage text={t.assistantText} turnId={t.id} streaming={!TERMINAL.includes(t.status)} />
                    ) : (
                      /* A failed turn has no text and never will — showing the
                         spinner next to its own error message left it
                         "Thinking…" forever. */
                      !t.error &&
                      (t.status === 'cancelled' ? (
                        <Caption1>Stopped before replying.</Caption1>
                      ) : (
                        !TERMINAL.includes(t.status) && (
                          <div className={styles.pending}>
                            <Spinner size="tiny" />
                            <Caption1>Thinking…</Caption1>
                          </div>
                        )
                      ))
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
                        {t.error.retryable !== false && (
                          <MessageBarActions>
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
              )}
            </div>
          ))}
        </div>
        {composer}
      </div>
    );

  return (
    <div className={styles.frame}>
      {body}
      {contextOpen && !isHome && (
        <ContextPanel
          conversationId={state.id}
          conversationTitle={conversationTitle}
          turnCount={state.turns.length}
          incognito={state.incognito}
          files={conversationFiles}
          links={conversationLinks}
          onOpenFile={(id, name) => setPreview({ id, name })}
          onOpenMemory={onOpenMemory}
          outline={outline}
          onJump={jumpToSection}
          onClose={onToggleContext}
        />
      )}
      <FilePreviewDialog target={preview} onClose={() => setPreview(null)} />
      <TraceDialog turnId={traceTurn} onClose={() => setTraceTurn(null)} />
    </div>
  );
}
