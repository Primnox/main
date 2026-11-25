import { useRef } from 'react';
import { Body1, Caption1, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import {
  ArrowRight20Regular,
  BookOpen24Regular,
  Code24Regular,
  DocumentText24Regular,
  Lightbulb24Regular,
  Sparkle24Filled,
} from '@fluentui/react-icons';
import { useElementWidth } from './useWidth';

interface Suggestion {
  id: string;
  label: string;
  hint: string;
  icon: React.ReactElement;
  tone: 'lavender' | 'green' | 'pink' | 'gold';
  prompt: string;
}

const SUGGESTIONS: Suggestion[] = [
  { id: 'explain', label: 'Explain a concept', hint: "Like I'm five", icon: <DocumentText24Regular />, tone: 'lavender', prompt: 'Explain this concept simply: ' },
  { id: 'code', label: 'Write code', hint: 'Build, debug, optimize', icon: <Code24Regular />, tone: 'green', prompt: 'Write code that ' },
  { id: 'summarize', label: 'Summarize a file', hint: 'Get key insights', icon: <BookOpen24Regular />, tone: 'pink', prompt: 'Summarize this file: ' },
  { id: 'brainstorm', label: 'Brainstorm ideas', hint: 'Turn thoughts into plans', icon: <Lightbulb24Regular />, tone: 'gold', prompt: 'Help me brainstorm ideas for ' },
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

/* Below this the page is a phone-width column: the 50px greeting wrapped to
   three lines, and the two-up cards left each title a word per line with the
   arrow on top of it. */
const NARROW_MAX = 600;

const useStyles = makeStyles({
  root: {
    position: 'relative',
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
    overflowX: 'hidden',
    display: 'flex',
    flexDirection: 'column',
  },
  column: {
    position: 'relative',
    zIndex: 1,
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingVerticalXXL,
    width: '100%',
    maxWidth: '1030px',
    margin: '0 auto',
    padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalXXL}`,
    boxSizing: 'border-box',
  },
  columnNarrow: { justifyContent: 'flex-start', gap: tokens.spacingVerticalXL, padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalM}` },
  hero: { textAlign: 'center', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, marginBottom: tokens.spacingVerticalL },
  heroNarrow: { gap: tokens.spacingVerticalXS, marginBottom: 0 },
  title: {
    margin: 0,
    fontSize: '50px',
    lineHeight: '60px',
    fontWeight: tokens.fontWeightSemibold,
    letterSpacing: '-0.5px',
    color: tokens.colorNeutralForeground1,
  },
  // The name is the one brand-coloured element on an otherwise neutral screen,
  // so it reads as "this is yours" rather than as decoration.
  name: { color: tokens.colorBrandForeground1 },
  titleNarrow: { fontSize: tokens.fontSizeHero800, lineHeight: tokens.lineHeightHero800, letterSpacing: '-0.3px' },
  composerSlot: { width: '100%' },
  suggestions: {
    display: 'grid',
    gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
    gap: tokens.spacingHorizontalL,
    width: '100%',
    '@media (min-width: 1100px)': { gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' },
  },
  suggestionsNarrow: {
    gridTemplateColumns: 'minmax(0, 1fr)',
    gap: tokens.spacingVerticalS,
    '@media (min-width: 1100px)': { gridTemplateColumns: 'minmax(0, 1fr)' },
  },
  cardNarrow: { minHeight: 0, alignItems: 'center', padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalL}` },
  card: {
    display: 'flex',
    alignItems: 'flex-start',
    gap: tokens.spacingHorizontalM,
    minHeight: '86px',
    padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalL}`,
    boxSizing: 'border-box',
    borderRadius: tokens.borderRadiusXLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground1,
    textAlign: 'left',
    cursor: 'pointer',
    color: tokens.colorNeutralForeground1,
    transitionProperty: 'background-color, border-color',
    transitionDuration: tokens.durationFaster,
    ':hover': {
      backgroundColor: tokens.colorNeutralBackground1Hover,
      border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    },
    ':disabled': { cursor: 'default', opacity: 0.6 },
  },
  cardIcon: { display: 'flex', flex: 'none', fontSize: '24px' },
  lavender: { color: tokens.colorPaletteLavenderForeground2 },
  green: { color: tokens.colorPaletteLightGreenForeground2 },
  pink: { color: tokens.colorPalettePinkForeground2 },
  gold: { color: tokens.colorPaletteMarigoldForeground2 },
  cardText: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  cardLabel: { fontSize: tokens.fontSizeBase400, lineHeight: tokens.lineHeightBase400, fontWeight: tokens.fontWeightMedium, overflowWrap: 'anywhere' },
  cardHint: { color: tokens.colorNeutralForeground3 },
  cardArrow: { display: 'flex', flex: 'none', color: tokens.colorNeutralForeground2, marginTop: '2px' },
  /* Under the cards, on the composer's left edge. It used to sit alone in the
     bottom-left corner, 50px off the column, as part of the reference's
     corner composition (edge captions, ridgeline) which is gone. */
  resume: {
    alignSelf: 'flex-start',
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    width: '430px',
    maxWidth: '100%',
    padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalL}`,
    boxSizing: 'border-box',
    borderRadius: tokens.borderRadiusXLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground1,
    textAlign: 'left',
    cursor: 'pointer',
    color: tokens.colorNeutralForeground1,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  resumeIcon: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    width: '44px',
    height: '44px',
    flex: 'none',
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorBrandForeground1,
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
  const rootRef = useRef<HTMLDivElement>(null);
  const narrow = useElementWidth(rootRef) < NARROW_MAX;

  return (
    <div className={styles.root} ref={rootRef}>
      <div className={mergeClasses(styles.column, narrow && styles.columnNarrow)}>
        <div className={mergeClasses(styles.hero, narrow && styles.heroNarrow)}>
          {/* The Primnox drop: the app's presence, resting and breathing. The
              same drop gathers and ripples in the loaders. Decorative. */}
          {!narrow && (
            <div className="pnx-pdrop-wrap" aria-hidden="true">
              <span className="pnx-pdrop-glow" />
              <div className="pnx-pdrop" style={{ filter: 'url(#pnx-pdrop-goo)' }}>
                <i className="sat a" />
                <i className="core" />
                <i className="sat b" />
              </div>
              <svg width="0" height="0" style={{ position: 'absolute' }} focusable="false">
                <defs>
                  <filter id="pnx-pdrop-goo" x="-50%" y="-50%" width="200%" height="200%">
                    <feGaussianBlur in="SourceGraphic" stdDeviation="7" result="b" />
                    <feColorMatrix in="b" mode="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 22 -9" result="m" />
                    <feComposite in="SourceGraphic" in2="m" operator="atop" />
                  </filter>
                </defs>
              </svg>
            </div>
          )}
          <h1 className={mergeClasses(styles.title, narrow && styles.titleNarrow)}>
            {greeting()}
            {name ? (
              <>
                , <span className={styles.name}>{name}.</span>
              </>
            ) : (
              '.'
            )}
          </h1>
        </div>

        <div className={styles.composerSlot}>{composer}</div>

        <div className={mergeClasses(styles.suggestions, narrow && styles.suggestionsNarrow)}>
          {SUGGESTIONS.map((s) => (
            <button key={s.id} type="button" className={mergeClasses('pnx-glass', 'pnx-sheen', styles.card, narrow && styles.cardNarrow)} disabled={disabled} onClick={() => onPickSuggestion(s.prompt)}>
              <span className={mergeClasses(styles.cardIcon, styles[s.tone])}>{s.icon}</span>
              <span className={styles.cardText}>
                <span className={styles.cardLabel}>{s.label}</span>
                <Caption1 className={styles.cardHint}>{s.hint}</Caption1>
              </span>
              <span className={styles.cardArrow}>
                <ArrowRight20Regular />
              </span>
            </button>
          ))}
        </div>

        {resumeTitle && (
          <button type="button" className={styles.resume} onClick={onResume}>
            <span className={styles.resumeIcon}>
              <Sparkle24Filled />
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
      </div>
    </div>
  );
}
