import { useState } from 'react';
import { Button, Text, Textarea, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { AttachRegular, CodeRegular, DataBarVerticalRegular, DocumentRegular, ImageRegular, PanelRightExpandRegular, SendRegular } from '@fluentui/react-icons';
import type { ConversationState } from '../../lib/crs';
import { CommandPalette, SLASH_COMMANDS, type SlashCommand } from '../CommandPalette';
import { ContextPanel } from '../ContextPanel';
import { ModelPicker } from '../ModelPicker';

const SUGGESTIONS = [
  { icon: <DocumentRegular />, label: 'Create a study plan' },
  { icon: <CodeRegular />, label: 'Analyze this file' },
  { icon: <DataBarVerticalRegular />, label: 'Explain a concept' },
  { icon: <ImageRegular />, label: 'Write something' },
];

const useStyles = makeStyles({
  frame: { flex: 1, display: 'flex', minHeight: 0, minWidth: 0 },
  topBar: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'flex-end',
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalL}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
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
  turn: { maxWidth: '680px', width: '100%', marginLeft: 'auto', marginRight: 'auto' },
  userBubble: {
    alignSelf: 'flex-end',
    marginLeft: 'auto',
    maxWidth: '80%',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderRadius: tokens.borderRadiusXLarge,
    backgroundColor: tokens.colorBrandBackground2,
    color: tokens.colorNeutralForeground1,
  },
  assistantText: { marginTop: tokens.spacingVerticalS, whiteSpace: 'pre-wrap', lineHeight: tokens.lineHeightBase300 },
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
});

export function ChatView({
  state,
  onSend,
  onOpenSearch,
  contextOpen,
  onToggleContext,
}: {
  state: ConversationState;
  onSend: (text: string) => void;
  onOpenSearch: () => void;
  contextOpen: boolean;
  onToggleContext: () => void;
}) {
  const styles = useStyles();
  const [draft, setDraft] = useState('');
  const [paletteActiveIndex, setPaletteActiveIndex] = useState(0);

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
        <div className={styles.composerActions}>
          <Button appearance="subtle" icon={<AttachRegular />} disabled={!state.id} aria-label="Attach file" />
          <Button
            appearance="primary"
            icon={<SendRegular />}
            disabled={!state.id || !draft.trim()}
            onClick={submit}
            aria-label="Send message"
          />
        </div>
      </div>
      <div className={styles.composerHint}>
        <Text size={100}>Enter to send · Shift+Enter for new line</Text>
        <div className={styles.composerHintSpacer} />
        <ModelPicker />
      </div>
    </div>
  );

  const topBar = (
    <div className={styles.topBar}>
      <Button
        appearance="subtle"
        size="small"
        icon={<PanelRightExpandRegular />}
        onClick={onToggleContext}
        aria-label={contextOpen ? 'Hide context panel' : 'Show context panel'}
        aria-pressed={contextOpen}
      />
    </div>
  );

  const body =
    !state.id || state.turns.length === 0 ? (
      <div className={styles.root}>
        {topBar}
        <div className={styles.empty}>
          <div className={styles.hero}>
            <Title2>How can I help you today?</Title2>
          </div>
          <div className={styles.suggestions}>
            {SUGGESTIONS.map((s) => (
              <Button key={s.label} appearance="outline" icon={s.icon} disabled={!state.id}>
                {s.label}
              </Button>
            ))}
          </div>
        </div>
        {composer}
      </div>
    ) : (
      <div className={styles.root}>
        {topBar}
        <div className={styles.transcript}>
          {state.turns.map((t) => (
            <div key={t.id} className={styles.turn}>
              <div className={styles.userBubble}>
                <Text>{t.userText}</Text>
              </div>
              {(t.assistantText || t.status !== 'queued') && (
                <div className={styles.assistantText}>
                  <Text>{t.assistantText || '…'}</Text>
                  {t.error && (
                    <Text style={{ color: tokens.colorPaletteRedForeground1, display: 'block', marginTop: tokens.spacingVerticalXS }}>
                      {t.error.message ?? 'Something went wrong.'}
                    </Text>
                  )}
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
          onClose={onToggleContext}
        />
      )}
    </div>
  );
}
