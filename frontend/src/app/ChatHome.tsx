import { Body1, Caption1, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import {
  ArrowRight20Regular,
  BookOpen20Regular,
  Code20Regular,
  DocumentText20Regular,
  History20Regular,
  Lightbulb20Regular,
} from '@fluentui/react-icons';
import { TodayPanel } from './TodayPanel';

interface Suggestion {
  id: string;
  label: string;
  hint: string;
  icon: React.ReactElement;
  tone: 'lavender' | 'green' | 'pink' | 'gold';
  prompt: string;
}

const SUGGESTIONS: Suggestion[] = [
  { id: 'explain', label: 'Explain a concept', hint: "Like I'm five", icon: <DocumentText20Regular />, tone: 'lavender', prompt: 'Explain this concept simply: ' },
  { id: 'code', label: 'Write code', hint: 'Build, debug, optimize', icon: <Code20Regular />, tone: 'green', prompt: 'Write code that ' },
  { id: 'summarize', label: 'Summarize a file', hint: 'Get key insights', icon: <BookOpen20Regular />, tone: 'pink', prompt: 'Summarize this file: ' },
  { id: 'brainstorm', label: 'Brainstorm ideas', hint: 'Turn thoughts into plans', icon: <Lightbulb20Regular />, tone: 'gold', prompt: 'Help me brainstorm ideas for ' },
];

function greeting(now = new Date()): string {
  const h = now.getHours();
  if (h < 12) return 'Good morning';
  if (h < 17) return 'Good afternoon';
  return 'Good evening';
}

/** First name only — "Good evening, Ada Lovelace." reads like a form letter. */
function firstName(full?: string): string | null {
  const name = full?.trim().split(/\s+/)[0];
  return name || null;
}

/* One column, one width, top to bottom: greeting, composer, starters, then
   what to come back to (the last chat, today's list). The page used to carry
   letter-spaced margin captions and a ridgeline drawing as well; at most
   window sizes they ran into the Today card, and the resume card sat in a
   footer of its own, out of line with everything above it. */
const useStyles = makeStyles({
  root: {
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
    overflowX: 'hidden',
    display: 'flex',
    flexDirection: 'column',
  },
  column: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    justifyContent: 'center',
    gap: tokens.spacingVerticalL,
    width: '100%',
    maxWidth: '800px',
    margin: '0 auto',
    padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalXXL}`,
    boxSizing: 'border-box',
  },
  title: {
    margin: `0 0 ${tokens.spacingVerticalS}`,
    textAlign: 'center',
    fontSize: '32px',
    lineHeight: '40px',
    fontWeight: tokens.fontWeightSemibold,
    letterSpacing: '-0.3px',
    color: tokens.colorNeutralForeground1,
  },
  // The name is the one brand-coloured element on an otherwise neutral screen,
  // so it reads as "this is yours" rather than as decoration.
  name: { color: tokens.colorBrandForeground1 },
  composerSlot: { width: '100%' },
  suggestions: {
    display: 'grid',
    gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
    gap: tokens.spacingHorizontalS,
    width: '100%',
    '@media (min-width: 1000px)': { gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' },
  },
  card: {
    display: 'flex',
    alignItems: 'flex-start',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalM}`,
    boxSizing: 'border-box',
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground1,
    textAlign: 'left',
    cursor: 'pointer',
    color: tokens.colorNeutralForeground1,
    // The lift itself is motion.css's .pmx-lift; listed here too, since
    // this list replaces its own.
    transitionProperty: 'background-color, border-color, box-shadow, transform',
    transitionDuration: tokens.durationNormal,
    transitionTimingFunction: tokens.curveDecelerateMid,
    ':hover': {
      backgroundColor: tokens.colorNeutralBackground1Hover,
      border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    },
    ':disabled': { cursor: 'default', opacity: 0.6 },
  },
  cardIcon: { display: 'flex', flex: 'none', fontSize: '20px', marginTop: '1px' },
  lavender: { color: tokens.colorPaletteLavenderForeground2 },
  green: { color: tokens.colorPaletteLightGreenForeground2 },
  pink: { color: tokens.colorPalettePinkForeground2 },
  gold: { color: tokens.colorPaletteMarigoldForeground2 },
  cardText: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: '2px' },
  cardLabel: { fontSize: tokens.fontSizeBase300, lineHeight: tokens.lineHeightBase300, fontWeight: tokens.fontWeightMedium },
  cardHint: { color: tokens.colorNeutralForeground3 },
  cardArrow: { display: 'flex', flex: 'none', color: tokens.colorNeutralForeground3 },
  /* What to come back to: the last chat and today's list, under the
     starters with a little more air, as the page's second half. */
  later: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, marginTop: tokens.spacingVerticalM },
  resume: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    width: '100%',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM} ${tokens.spacingVerticalS} ${tokens.spacingHorizontalS}`,
    boxSizing: 'border-box',
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground1,
    textAlign: 'left',
    cursor: 'pointer',
    color: tokens.colorNeutralForeground1,
    transitionProperty: 'background-color, border-color, box-shadow, transform',
    transitionDuration: tokens.durationNormal,
    transitionTimingFunction: tokens.curveDecelerateMid,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover, border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}` },
  },
  resumeIcon: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    width: '36px',
    height: '36px',
    flex: 'none',
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorBrandBackground2,
    color: tokens.colorBrandForeground2,
  },
  resumeTitle: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
});

/* The landing surface for a chat with nothing in it yet. Everything here is
 * real: the greeting comes from the clock, the name from the signed-in
 * account, and "Pick up where you left off" from the most recent conversation
 * the backend actually returned — hidden entirely when there isn't one rather
 * than showing a plausible-looking placeholder.
 *
 * The composer is passed in rather than owned here: it is the same composer
 * the conversation uses, with the same attachments, commands and send path —
 * home only decides where it sits.
 */
export function ChatHome({
  accountName,
  resumeTitle,
  onResume,
  onPickSuggestion,
  disabled,
  composer,
}: {
  accountName?: string;
  resumeTitle?: string;
  onResume: () => void;
  onPickSuggestion: (prompt: string) => void;
  disabled?: boolean;
  composer: React.ReactNode;
}) {
  const styles = useStyles();
  const name = firstName(accountName);

  return (
    <div className={styles.root}>
      <div className={styles.column}>
        <h1 className={styles.title}>
          {greeting()}
          {name ? (
            <>
              , <span className={styles.name}>{name}</span>
            </>
          ) : null}
        </h1>

        <div className={styles.composerSlot}>{composer}</div>

        <div className={mergeClasses(styles.suggestions, 'pmx-stagger')}>
          {SUGGESTIONS.map((s) => (
            <button key={s.id} type="button" className={mergeClasses(styles.card, 'pmx-lift')} disabled={disabled} onClick={() => onPickSuggestion(s.prompt)}>
              <span className={mergeClasses(styles.cardIcon, styles[s.tone])}>{s.icon}</span>
              <span className={styles.cardText}>
                <span className={styles.cardLabel}>{s.label}</span>
                <Caption1 className={styles.cardHint}>{s.hint}</Caption1>
              </span>
            </button>
          ))}
        </div>

        <div className={styles.later}>
          {resumeTitle && (
            <button type="button" className={mergeClasses(styles.resume, 'pmx-lift')} onClick={onResume}>
              <span className={styles.resumeIcon}>
                <History20Regular />
              </span>
              <span className={styles.cardText}>
                <Body1>Pick up where you left off</Body1>
                <Caption1 className={mergeClasses(styles.cardHint, styles.resumeTitle)}>{resumeTitle}</Caption1>
              </span>
              <span className={styles.cardArrow}>
                <ArrowRight20Regular />
              </span>
            </button>
          )}
          <TodayPanel />
        </div>
      </div>
    </div>
  );
}
