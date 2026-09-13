import { useState } from 'react';
import { Button, Text, Textarea, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { AttachRegular, CodeRegular, DataBarVerticalRegular, DocumentRegular, ImageRegular, SendRegular } from '@fluentui/react-icons';
import type { ConversationState } from '../../lib/crs';
import { ModelPicker } from '../ModelPicker';

const SUGGESTIONS = [
  { icon: <DocumentRegular />, label: 'Create a study plan' },
  { icon: <CodeRegular />, label: 'Analyze this file' },
  { icon: <DataBarVerticalRegular />, label: 'Explain a concept' },
  { icon: <ImageRegular />, label: 'Write something' },
];

const useStyles = makeStyles({
  root: { flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0 },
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

export function ChatView({ state, onSend }: { state: ConversationState; onSend: (text: string) => void }) {
  const styles = useStyles();
  const [draft, setDraft] = useState('');

  const submit = () => {
    if (!draft.trim()) return;
    onSend(draft);
    setDraft('');
  };

  const composer = (
    <div className={styles.composerWrap}>
      <div className={styles.composer}>
        <Textarea
          value={draft}
          onChange={(_, data) => setDraft(data.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder={state.id ? 'Ask anything…' : 'Start a new chat to begin…'}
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

  if (!state.id || state.turns.length === 0) {
    return (
      <div className={styles.root}>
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
    );
  }

  return (
    <div className={styles.root}>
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
}
