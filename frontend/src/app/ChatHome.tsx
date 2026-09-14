import { Body1, Caption1, Subtitle1, Title1, makeStyles, tokens } from '@fluentui/react-components';
import {
  ArrowRightRegular,
  BookOpenRegular,
  CodeRegular,
  DocumentTextRegular,
  LightbulbRegular,
  SparkleFilled,
} from '@fluentui/react-icons';

interface Suggestion {
  id: string;
  label: string;
  hint: string;
  icon: React.ReactElement;
  prompt: string;
}

const SUGGESTIONS: Suggestion[] = [
  {
    id: 'explain',
    label: 'Explain a concept',
    hint: "Like I'm five",
    icon: <DocumentTextRegular fontSize={20} />,
    prompt: 'Explain this concept simply: ',
  },
  {
    id: 'code',
    label: 'Write code',
    hint: 'Build, debug, optimize',
    icon: <CodeRegular fontSize={20} />,
    prompt: 'Write code that ',
  },
  {
    id: 'summarize',
    label: 'Summarize a file',
    hint: 'Get key insights',
    icon: <BookOpenRegular fontSize={20} />,
    prompt: 'Summarize this file: ',
  },
  {
    id: 'brainstorm',
    label: 'Brainstorm ideas',
    hint: 'Turn thoughts into plans',
    icon: <LightbulbRegular fontSize={20} />,
    prompt: 'Help me brainstorm ideas for ',
  },
];

function greeting(now = new Date()): string {
  const h = now.getHours();
  if (h < 12) return 'Good morning';
  if (h < 17) return 'Good afternoon';
  return 'Good evening';
}

/** First name only — "Good evening, Aniketh Pani." reads like a form letter. */
function firstName(full?: string): string | null {
  const name = full?.trim().split(/\s+/)[0];
  return name || null;
}

const useStyles = makeStyles({
  root: {
    flex: 1,
    minHeight: 0,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingVerticalXXL,
    padding: tokens.spacingHorizontalXXXL,
    overflowY: 'auto',
  },
  hero: { textAlign: 'center', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  // The name is the one brand-coloured element on an otherwise neutral screen,
  // so it reads as "this is yours" rather than as decoration.
  name: { color: tokens.colorBrandForeground1 },
  tagline: { color: tokens.colorNeutralForeground3 },
  suggestions: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
    gap: tokens.spacingHorizontalM,
    width: '100%',
    maxWidth: '960px',
  },
  card: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
    textAlign: 'left',
    ':hover': {
      backgroundColor: tokens.colorNeutralBackground2Hover,
      border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    },
  },
  cardIcon: { color: tokens.colorBrandForeground1, display: 'flex' },
  cardText: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  cardHint: { color: tokens.colorNeutralForeground3 },
  cardArrow: { color: tokens.colorNeutralForeground3, display: 'flex' },
  resume: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
    textAlign: 'left',
    maxWidth: '460px',
    width: '100%',
    ':hover': { backgroundColor: tokens.colorNeutralBackground2Hover },
  },
  resumeIcon: {
    display: 'flex',
    padding: tokens.spacingHorizontalS,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorBrandBackground2,
    color: tokens.colorBrandForeground1,
  },
});

/* The landing surface for a chat with nothing in it yet. Everything here is
 * real: the greeting comes from the clock, the name from the signed-in
 * account, and "Pick up where you left off" from the most recent conversation
 * the backend actually returned — it is hidden entirely when there isn't one,
 * rather than showing a plausible-looking placeholder.
 */
export function ChatHome({
  accountName,
  resumeTitle,
  onResume,
  onPickSuggestion,
  disabled,
}: {
  accountName?: string;
  resumeTitle?: string;
  onResume: () => void;
  onPickSuggestion: (prompt: string) => void;
  disabled?: boolean;
}) {
  const styles = useStyles();
  const name = firstName(accountName);

  return (
    <div className={styles.root}>
      <div className={styles.hero}>
        <Title1>
          {greeting()}
          {name ? (
            <>
              , <span className={styles.name}>{name}.</span>
            </>
          ) : (
            '.'
          )}
        </Title1>
        <Subtitle1 className={styles.tagline}>Think deeper. Do more.</Subtitle1>
      </div>

      <div className={styles.suggestions}>
        {SUGGESTIONS.map((s) => (
          <button
            key={s.id}
            type="button"
            className={styles.card}
            disabled={disabled}
            onClick={() => onPickSuggestion(s.prompt)}
          >
            <span className={styles.cardIcon}>{s.icon}</span>
            <span className={styles.cardText}>
              <Body1>{s.label}</Body1>
              <Caption1 className={styles.cardHint}>{s.hint}</Caption1>
            </span>
            <span className={styles.cardArrow}>
              <ArrowRightRegular fontSize={16} />
            </span>
          </button>
        ))}
      </div>

      {resumeTitle && (
        <button type="button" className={styles.resume} onClick={onResume}>
          <span className={styles.resumeIcon}>
            <SparkleFilled fontSize={18} />
          </span>
          <span className={styles.cardText}>
            <Body1>Pick up where you left off</Body1>
            <Caption1 className={styles.cardHint}>{resumeTitle}</Caption1>
          </span>
          <span className={styles.cardArrow}>
            <ArrowRightRegular fontSize={16} />
          </span>
        </button>
      )}
    </div>
  );
}
