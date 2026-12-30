import { useContext, useEffect, useRef, useState } from 'react';
import { Body1, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxEyeOff24 } from '@primnox/ui';
import { IS_WEB } from '../lib/platform';
import { Desk, DeskContext } from './desk/Desk';
import { HomeDrop } from './HomeDrop';
import { useElementWidth } from './useWidth';


/** By the clock and the calendar, which are facts; never by a guess at how you are. After midnight it is still the
 *  evening: "Still up" was a remark about the person, and went on 2026-12-30. */
export function greeting(now = new Date()): string {
  const h = now.getHours();
  if (now.getMonth() === 0 && now.getDate() === 1) return 'Happy New Year';
  if (h >= 5 && h < 12) return 'Good morning';
  if (h >= 12 && h < 17) return 'Good afternoon';
  return 'Good evening';
}

/* Its words rise in one after another as the app opens; after that they are simply there. */
let greeted = false;

/** First name only — "Good evening, Ada Lovelace." reads like a form letter.
 *  An account with no name gives its email's first part ("ada.l92"), which is an
 *  address, not a name: the word it opens with, capitalised, or nothing at all. */
export function firstName(full?: string): string | null {
  const name = full?.trim().split(/\s+/)[0];
  if (!name) return null;
  if (!/^[a-z0-9._+-]+$/.test(name)) return name;
  const word = /^[a-z]+/.exec(name)?.[0] ?? '';
  return word.length < 3 ? null : word[0].toUpperCase() + word.slice(1);
}

/* Below this the page is a phone-width column: the greeting wrapped to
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
  /* A phone: the box sits at the bottom under the thumb, exactly where it stays
     once the chat starts, and the greeting has the room above it. Both used to
     hang from the top with two thirds of the screen empty below. */
  columnNarrow: { gap: 0, padding: `0 ${tokens.spacingHorizontalM} ${tokens.spacingVerticalM}` },
  hero: { textAlign: 'center', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, marginBottom: tokens.spacingVerticalL },
  heroNarrow: { flex: 1, justifyContent: 'center', marginBottom: 0, padding: `${tokens.spacingVerticalL} 0` },
  // With the keyboard up there is only room for the words.
  dropNarrow: { '@media (max-height: 560px)': { display: 'none' } },
  title: {
    margin: 0,
    fontSize: '32px',
    lineHeight: '40px',
    // The face of every other heading (desk.css .pnx-desk-head). It was Georgia, from before Home had a desk,
    // and Times wherever Georgia isn't installed.
    fontWeight: tokens.fontWeightBold,
    letterSpacing: '-0.04em',
    color: tokens.colorNeutralForeground1,
  },
  // The name is the one brand-coloured element on an otherwise neutral screen,
  // so it reads as "this is yours" rather than as decoration.
  name: { color: tokens.colorBrandForeground1 },
  titleNarrow: { fontSize: tokens.fontSizeHero800, lineHeight: tokens.lineHeightHero800 },
  composerSlot: { width: '100%' },
  incogMark: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    alignSelf: 'center',
    width: '56px',
    height: '56px',
    borderRadius: tokens.borderRadiusCircular,
    // Background3 is the canvas itself, so the mark sits on the raised plane
    // with a hairline, like the composer below it.
    backgroundColor: tokens.colorNeutralBackground1,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    color: tokens.colorNeutralForeground2,
  },
  incogNote: { color: tokens.colorNeutralForeground3, textAlign: 'center', textWrap: 'balance' } as Record<string, string>,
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
  projectName,
  composer,
  incognito = false,
  onPickSuggestion,
  onHint,
}: {
  accountName?: string;
  /** The project this new chat belongs to. */
  projectName?: string;
  /** An incognito chat says so where the greeting would be: otherwise its
   *  home is indistinguishable from a saved chat's. */
  incognito?: boolean;
  resumeTitle?: string;
  onResume: () => void;
  onPickSuggestion: (prompt: string) => void;
  /** What the starter being pointed at would write in the box. */
  onHint?: (text: string | null) => void;
  disabled?: boolean;
  composer: React.ReactNode;
}) {
  const styles = useStyles();
  const name = firstName(accountName);
  const rootRef = useRef<HTMLDivElement>(null);
  const narrow = useElementWidth(rootRef) < NARROW_MAX;

  const [first] = useState(() => !greeted);
  useEffect(() => {
    greeted = true;
  }, []);
  const words = `${greeting()}${name ? ',' : '.'}`.split(' ');
  const hello = (
    <>
      {[...words, ...(name ? [`${name}.`] : [])].map((w, i) => (
        <span key={`${i}${w}`}>
          {i > 0 && ' '}
          <span className={mergeClasses(first && 'pnx-hello', i === words.length && styles.name)} style={first ? { animationDelay: `${120 + i * 90}ms` } : undefined}>{w}</span>
        </span>
      ))}
    </>
  );
  const desk = useContext(DeskContext);

  if (desk && !incognito) {
    const today = new Date();
    return (
      <div className="pnx-desk" ref={rootRef}>
        <header className="pnx-desk-head">
          <h1>{hello}</h1>
          <time dateTime={today.toLocaleDateString('en-CA')}>
            {projectName ? `New chat in ${projectName}` : today.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })}
          </time>
        </header>
        <Desk onStart={onPickSuggestion} onHint={onHint} />
        <div className="pnx-ask-tile">
          <HomeDrop root={rootRef} />
          {composer}
        </div>
      </div>
    );
  }

  return (
    <div className={styles.root} ref={rootRef}>
      <div className={mergeClasses(styles.column, narrow && styles.columnNarrow)}>
        <div className={mergeClasses(styles.hero, narrow && styles.heroNarrow)}>
          {incognito ? (
            <>
              <div className={mergeClasses('pnx-pop', styles.incogMark)} aria-hidden="true">
                <PnxEyeOff24 />
              </div>
              <h1 className={mergeClasses(styles.title, narrow && styles.titleNarrow)}>Incognito chat</h1>
              {/* What the backend guarantees (chat/ephemeral.py, CRS §11.2):
                  held in memory only, never written to disk, and memory is
                  read but never written. */}
              <div className="pnx-flow">
                <Body1 className={styles.incogNote}>
                  Nothing here is saved or remembered. The chat ends when you leave it or {IS_WEB ? 'close this tab' : 'Primnox restarts'}.
                </Body1>
              </div>
            </>
          ) : (
            <>
            <HomeDrop root={rootRef} className={narrow ? styles.dropNarrow : undefined} />
            <h1 className={mergeClasses(styles.title, narrow && styles.titleNarrow)}>
              {hello}
            </h1>
            {projectName && <Body1 className={styles.incogNote}>New chat in {projectName}</Body1>}
            </>
          )}
        </div>

        <div className={styles.composerSlot}>{composer}</div>

        {/* No suggestion cards and no resume card: Home is the drop, the
            greeting and the composer (the user's cut, 2026-11-25). The chat
            list in the sidebar already holds the chat to pick up. */}
      </div>
    </div>
  );
}
