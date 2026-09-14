import { useMemo, useState } from 'react';
import {
  Avatar,
  Body1,
  Body1Strong,
  Caption1,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  Spinner,
  Text,
  Textarea,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { PrimnoxMark } from '@primnox/ui';

import { api, type ConversationState } from '../../lib/crs';
import { CanvasBlock } from '../CanvasBlock';
import { ChatHome } from '../ChatHome';
import { ComposerActions } from '../ComposerActions';
import { MarkdownMessage } from '../MarkdownMessage';
import { extractOutline, hasStructure } from '@primnox/ui';
import { CommandPalette, SLASH_COMMANDS, type SlashCommand } from '../CommandPalette';
import { ContextPanel } from '../ContextPanel';
import { ModelPicker } from '../ModelPicker';
import { PrivacyBadge } from '../PrivacyBadge';
import { TopBar } from '../TopBar';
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
  userBubble: {
    alignSelf: 'flex-end',
    maxWidth: '80%',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderRadius: tokens.borderRadiusXLarge,
    borderBottomRightRadius: tokens.borderRadiusSmall,
    backgroundColor: tokens.colorBrandBackground2,
    color: tokens.colorNeutralForeground1,
  },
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
});

export function ChatView({
  state,
  onSend,
  onOpenSearch,
  contextOpen,
  onToggleContext,
  accountName,
  resumeTitle,
  onResume,
}: {
  state: ConversationState;
  onSend: (text: string) => void;
  onOpenSearch: () => void;
  contextOpen: boolean;
  onToggleContext: () => void;
  accountName?: string;
  resumeTitle?: string;
  onResume: () => void;
}) {
  const styles = useStyles();
  const [draft, setDraft] = useState('');
  const [paletteActiveIndex, setPaletteActiveIndex] = useState(0);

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

  const submit = () => {
    if (!draft.trim()) return;
    onSend(draft);
    setDraft('');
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

  const composer = (
    <div className={styles.composerWrap}>
      <div className={styles.composer}>
        {paletteOpen && (
          <CommandPalette
            filter={paletteFilter}
            activeIndex={paletteActiveIndex}
            onActiveIndexChange={setPaletteActiveIndex}
            onSelect={runCommand}
          />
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
          placeholder={state.id ? 'Ask anything… (try / for commands)' : 'Start a new chat to begin…'}
          resize="none"
          appearance="filled-lighter"
          disabled={!state.id}
        />
        <ComposerActions canSend={!!state.id && !!draft.trim()} onSend={submit} />
      </div>
      <div className={styles.composerHint}>
        <Text size={100}>Enter to send · Shift+Enter for new line</Text>
        <div className={styles.composerHintSpacer} />
        <PrivacyBadge />
        <ModelPicker />
      </div>
    </div>
  );

  const topBar = <TopBar onOpenSearch={onOpenSearch} contextOpen={contextOpen} onToggleContext={onToggleContext} />;

  const body =
    !state.id || state.turns.length === 0 ? (
      <div className={styles.root}>
        {topBar}
        <ChatHome
          accountName={accountName}
          resumeTitle={resumeTitle}
          onResume={onResume}
          onPickSuggestion={setDraft}
          disabled={!state.id}
        />
        {composer}
      </div>
    ) : (
      <div className={styles.root}>
        {topBar}
        <div className={styles.transcript}>
          {state.turns.map((t) => (
            <div key={t.id} className={styles.turn}>
              <div className={styles.userBubble}>
                <Body1>{t.userText}</Body1>
              </div>

              {(t.assistantText || t.status !== 'queued') && (
                <div className={styles.assistantRow}>
                  <Avatar size={28} name="Primnox" icon={<PrimnoxMark size={16} />} color="brand" aria-label="Primnox" />
                  <div className={styles.assistantBody}>
                    <Body1Strong>Primnox</Body1Strong>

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
                      <ExecutionRun key={x.id} execution={x} />
                    ))}
                    <AssetChips assets={t.assets} />
                    {t.workspaces.map((w) => (
                      <CanvasBlock key={w.id} id={w.id} title={w.title} version={w.version} />
                    ))}

                    {t.assistantText ? (
                      <MarkdownMessage text={t.assistantText} turnId={t.id} />
                    ) : (
                      /* A failed turn has no text and never will — showing the
                         spinner next to its own error message left it
                         "Thinking…" forever. */
                      !t.error && (
                        <div className={styles.pending}>
                          <Spinner size="tiny" />
                          <Caption1>Thinking…</Caption1>
                        </div>
                      )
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
                      </MessageBar>
                    )}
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
      {contextOpen && (
        <ContextPanel
          conversationTitle={state.turns[0]?.userText ?? ''}
          turnCount={state.turns.length}
          outline={outline}
          onJump={jumpToSection}
          onClose={onToggleContext}
        />
      )}
    </div>
  );
}
