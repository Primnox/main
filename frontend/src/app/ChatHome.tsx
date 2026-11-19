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

/* Decoration is suppressed below this width of the HOME SCREEN — not of the
   window. Keyed to the window, it stayed on at 1190px with the rail open,
   which left the home screen 894px, and the edge caption ran into the
   greeting. Narrower than this, the edge text collides with the composer and
   the artwork sits under the cards. */
const DECORATED_MIN = 1100;

/* Below this width of the home screen the cards go to one column and the
   greeting steps down a size. At a 390px window two columns left each card's
   title ~50px, so "Explain" ran under its own arrow and every hint broke one
   word per line; the 50px greeting took three lines. */
const COMPACT_MAX = 560;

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
  /* The artwork is painted first and everything else sits above it. */
  art: {
    position: 'absolute',
    right: 0,
    bottom: 0,
    width: '46%',
    maxWidth: '640px',
    height: 'auto',
    pointerEvents: 'none',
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
  hero: { textAlign: 'center', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, marginBottom: tokens.spacingVerticalL },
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
  tagline: { margin: 0, fontSize: '26px', lineHeight: '34px', fontWeight: tokens.fontWeightRegular, color: tokens.colorNeutralForeground3 },
  columnCompact: { padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalL}`, gap: tokens.spacingVerticalXL },
  titleCompact: { fontSize: '34px', lineHeight: '42px' },
  taglineCompact: { fontSize: '20px', lineHeight: '28px' },
  composerSlot: { width: '100%' },
  suggestions: {
    display: 'grid',
    gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
    gap: tokens.spacingHorizontalL,
    width: '100%',
    '@media (min-width: 1100px)': { gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' },
  },
  // Repeats the media key so it overrides the four-column rule as well — a
  // wide window can still leave home narrow beside the rail and context panel.
  suggestionsCompact: {
    gridTemplateColumns: 'minmax(0, 1fr)',
    gap: tokens.spacingVerticalS,
    '@media (min-width: 1100px)': { gridTemplateColumns: 'minmax(0, 1fr)' },
  },
  cardCompact: { minHeight: '64px', alignItems: 'center' },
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
  footer: {
    position: 'relative',
    zIndex: 1,
    display: 'flex',
    alignItems: 'flex-end',
    justifyContent: 'space-between',
    gap: tokens.spacingHorizontalL,
    padding: `0 ${tokens.spacingHorizontalXXXL} ${tokens.spacingVerticalXXXL}`,
  },
  resume: {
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
  /* Letter-spaced edge captions, set like a print layout's margin notes. */
  edge: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase200,
    letterSpacing: '0.34em',
    textTransform: 'uppercase',
    color: tokens.colorNeutralForeground3,
    userSelect: 'none',
    '::after': {
      content: '""',
      display: 'block',
      width: '28px',
      height: '1px',
      marginTop: tokens.spacingVerticalXL,
      backgroundColor: tokens.colorNeutralStroke1,
    },
  },
  edgeTop: { position: 'absolute', top: '84px', right: '140px', zIndex: 1 },
  spacer: { flex: 1 },
});

/* The ridgeline in the bottom-right corner. Drawn rather than shipped as an
   image: it is three filled paths, it takes the theme's neutral ramp so it
   stays a faint silhouette in both themes, and it costs nothing to load. */
function Ridgeline({ className }: { className: string }) {
  return (
    <svg className={className} viewBox="0 0 640 300" preserveAspectRatio="xMaxYMax meet" aria-hidden="true">
      <defs>
        <linearGradient id="primnox-ridge-far" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" style={{ stopColor: tokens.colorNeutralForeground3, stopOpacity: 0.10 }} />
          <stop offset="1" style={{ stopColor: tokens.colorNeutralForeground3, stopOpacity: 0.02 }} />
        </linearGradient>
        <linearGradient id="primnox-ridge-near" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" style={{ stopColor: tokens.colorNeutralForeground3, stopOpacity: 0.16 }} />
          <stop offset="1" style={{ stopColor: tokens.colorNeutralForeground3, stopOpacity: 0.03 }} />
        </linearGradient>
        <linearGradient id="primnox-ridge-snow" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" style={{ stopColor: tokens.colorNeutralForeground1, stopOpacity: 0.22 }} />
          <stop offset="1" style={{ stopColor: tokens.colorNeutralForeground1, stopOpacity: 0 }} />
        </linearGradient>
      </defs>
      <path d="M0 300 L120 214 L178 236 L262 170 L330 196 L420 118 L472 150 L540 70 L596 112 L640 84 L640 300 Z" fill="url(#primnox-ridge-far)" />
      <path d="M540 70 L556 96 L548 128 L566 110 L578 104 L596 112 L572 92 Z" fill="url(#primnox-ridge-snow)" />
      <path d="M80 300 L210 248 L288 262 L380 206 L452 230 L520 176 L588 212 L640 190 L640 300 Z" fill="url(#primnox-ridge-near)" />
    </svg>
  );
}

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
  const width = useElementWidth(rootRef);
  const decorated = width >= DECORATED_MIN;
  const compact = width < COMPACT_MAX;

  return (
    <div className={styles.root} ref={rootRef}>
      {decorated && <Ridgeline className={styles.art} />}

      {decorated && (
        <div className={mergeClasses(styles.edge, styles.edgeTop)} aria-hidden="true">
          <span>Ideas</span>
          <span>Tools</span>
          <span>Memory</span>
          <span>In action</span>
        </div>
      )}

      <div className={mergeClasses(styles.column, compact && styles.columnCompact)}>
        <div className={styles.hero}>
          <h1 className={mergeClasses(styles.title, compact && styles.titleCompact)}>
            {greeting()}
            {name ? (
              <>
                , <span className={styles.name}>{name}.</span>
              </>
            ) : (
              '.'
            )}
          </h1>
          <p className={mergeClasses(styles.tagline, compact && styles.taglineCompact)}>Think deeper. Do more.</p>
        </div>

        <div className={styles.composerSlot}>{composer}</div>

        <div className={mergeClasses(styles.suggestions, compact && styles.suggestionsCompact)}>
          {SUGGESTIONS.map((s) => (
            <button key={s.id} type="button" className={mergeClasses(styles.card, compact && styles.cardCompact)} disabled={disabled} onClick={() => onPickSuggestion(s.prompt)}>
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
      </div>

      <div className={styles.footer}>
        {resumeTitle ? (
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
        ) : (
          <span className={styles.spacer} />
        )}
        {decorated && (
          <div className={styles.edge} aria-hidden="true">
            <span>A smarter you</span>
            <span>every day</span>
          </div>
        )}
      </div>
    </div>
  );
}
