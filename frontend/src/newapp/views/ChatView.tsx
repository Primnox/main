import { useState } from 'react';
import { Button, Textarea, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { AttachRegular, CodeRegular, DataBarVerticalRegular, DocumentRegular, ImageRegular, SendRegular } from '@fluentui/react-icons';

const SUGGESTIONS = [
  { icon: <DocumentRegular />, label: 'Create a study plan' },
  { icon: <CodeRegular />, label: 'Analyze this file' },
  { icon: <DataBarVerticalRegular />, label: 'Explain a concept' },
  { icon: <ImageRegular />, label: 'Write something' },
];

const useStyles = makeStyles({
  root: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingVerticalXL,
    padding: tokens.spacingHorizontalXXXL,
  },
  hero: {
    textAlign: 'center',
  },
  suggestions: {
    display: 'flex',
    gap: tokens.spacingHorizontalS,
    flexWrap: 'wrap',
    justifyContent: 'center',
  },
  composer: {
    width: '100%',
    maxWidth: '680px',
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXS,
    border: `1px solid ${tokens.colorNeutralStroke1}`,
    borderRadius: tokens.borderRadiusXLarge,
    backgroundColor: tokens.colorNeutralBackground1,
    padding: tokens.spacingHorizontalM,
  },
  composerActions: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
});

export function ChatView({ conversationId }: { conversationId: string }) {
  const styles = useStyles();
  const [draft, setDraft] = useState('');

  return (
    <div className={styles.root}>
      {!conversationId && (
        <div className={styles.hero}>
          <Title2>How can I help you today?</Title2>
        </div>
      )}

      {!conversationId && (
        <div className={styles.suggestions}>
          {SUGGESTIONS.map((s) => (
            <Button key={s.label} appearance="outline" icon={s.icon}>
              {s.label}
            </Button>
          ))}
        </div>
      )}

      {conversationId && (
        <div className={styles.hero}>
          <Title2>Conversation {conversationId}</Title2>
        </div>
      )}

      <div className={styles.composer}>
        <Textarea
          value={draft}
          onChange={(_, data) => setDraft(data.value)}
          placeholder="Ask anything…"
          resize="none"
          appearance="filled-lighter"
        />
        <div className={styles.composerActions}>
          <Button appearance="subtle" icon={<AttachRegular />} />
          <Button appearance="primary" icon={<SendRegular />} disabled={!draft.trim()} />
        </div>
      </div>
    </div>
  );
}
