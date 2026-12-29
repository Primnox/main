/* The first thing anybody sees: what Primnox is for, said the way you would say it. One big tile in the desk's own
 * colours and ink (desk/colours.ts, desk/Motif.tsx) holds a request; the next one's colour pours over it from the foot,
 * where the drop would land. Until 2026-12-28 a ball and "Who are you?" stood here, and told nobody what they were
 * signing in to.
 *
 * It turns by itself for one round, holds still while somebody types, and stops for good when they pick one. With less
 * motion asked for it doesn't turn at all. Shared with Primnox Web's sign-in (web/WebSignIn.tsx). */
import { useEffect, useState } from 'react';
import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { COLOURS, INK } from '../desk/colours';
import { Motif, type MotifName } from '../desk/Motif';

const [TEAL, LAVENDER, , AMBER, CLAY] = COLOURS;
type Ask = { said: string; made: string; picture: MotifName; colour: string };
/** Things the app does on every PC and on the web, each ending in something you keep. */
export const ASKS: readonly Ask[] = [
  { said: 'Make slides from my notes', made: 'A PowerPoint you can open and change', picture: 'slides', colour: AMBER },
  { said: 'Plan four days in Hampi', made: 'Days, places and costs, on one page', picture: 'travel', colour: TEAL },
  { said: 'Teach me how the moon moves the sea', made: 'A lesson that draws as it explains', picture: 'study', colour: LAVENDER },
  { said: 'Build a game about catching mangoes', made: 'One you can play a minute later', picture: 'games', colour: CLAY },
];
const EACH_MS = 5200;
const POUR_MS = 1100;

const pour = {
  from: { clipPath: 'ellipse(0% 0% at 22% 108%)' },
  '55%': { clipPath: 'ellipse(92% 58% at 34% 104%)' },
  to: { clipPath: 'ellipse(190% 210% at 40% 104%)' },
};
const rise = { from: { opacity: 0, transform: 'translateY(18px)' }, to: { opacity: 1, transform: 'none' } };

const useStyles = makeStyles({
  stage: {
    position: 'relative',
    minWidth: 0,
    height: 'min(620px, calc(100dvh - 128px))',
    minHeight: '420px',
    borderRadius: '24px',
    overflow: 'hidden',
    color: INK,
    '@media (max-width: 900px)': { height: '188px', minHeight: 0 },
    // A phone on its side, or with its keyboard up: the form is what they came for.
    '@media (max-width: 900px) and (max-height: 620px)': { display: 'none' },
  },
  // A stack of its own: the words of the tile underneath showed through the one poured over it.
  tile: { position: 'absolute', inset: 0, isolation: 'isolate' },
  poured: {
    animationName: pour,
    animationDuration: `${POUR_MS}ms`,
    animationTimingFunction: 'cubic-bezier(.45,.05,.2,1)',
    animationFillMode: 'both',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  words: {
    position: 'absolute',
    top: 'clamp(20px, 3vw, 40px)',
    left: 'clamp(20px, 3vw, 40px)',
    right: 'clamp(20px, 3vw, 40px)',
    zIndex: 1,
  },
  arrive: {
    animationName: rise,
    animationDuration: '620ms',
    animationDelay: '320ms',
    animationTimingFunction: 'cubic-bezier(.2,.8,.2,1)',
    animationFillMode: 'both',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  said: {
    margin: 0,
    maxWidth: '11ch',
    fontWeight: 600,
    fontSize: 'clamp(40px, 5.2vw, 76px)',
    lineHeight: 0.96,
    letterSpacing: '-0.055em',
    textWrap: 'balance',
    '@media (max-width: 900px)': { fontSize: '30px', maxWidth: '12ch', letterSpacing: '-0.045em' },
  },
  made: {
    margin: `${tokens.spacingVerticalL} 0 0`,
    maxWidth: '24ch',
    fontSize: tokens.fontSizeBase500,
    lineHeight: tokens.lineHeightBase500,
    '@media (max-width: 900px)': { marginTop: tokens.spacingVerticalS, fontSize: tokens.fontSizeBase300, lineHeight: tokens.lineHeightBase300 },
  },
  picture: {
    position: 'absolute',
    right: '-4%',
    bottom: '-3%',
    width: 'min(78%, 520px)',
    height: 'auto',
    '@media (max-width: 900px)': { width: '56%', right: '-6%', bottom: '-12%' },
  },
  picks: {
    position: 'absolute',
    zIndex: 2,
    left: 'clamp(12px, 2.4vw, 32px)',
    bottom: 'clamp(8px, 2vw, 24px)',
    display: 'flex',
  },
  // 32 px to press, 10 px to see.
  pick: {
    display: 'grid',
    placeItems: 'center',
    height: '32px',
    minWidth: '26px',
    padding: 0,
    border: 0,
    background: 'none',
    color: 'inherit',
    cursor: 'pointer',
    borderRadius: tokens.borderRadiusCircular,
    '& i': {
      display: 'block',
      width: '10px',
      height: '10px',
      borderRadius: tokens.borderRadiusCircular,
      border: '2px solid currentColor',
      boxSizing: 'border-box',
      transitionProperty: 'width, background-color',
      transitionDuration: tokens.durationSlow,
    },
    '&[aria-pressed="true"] i': { width: '30px', backgroundColor: 'currentColor' },
    '&:focus-visible': { outline: `2px solid ${INK}`, outlineOffset: '-2px' },
  },
});

/** The tile's place beside a form, for another that stands there (AccountGate.tsx, BackupOffer). */
export const useWelcomeStage = () => useStyles().stage;

const still = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

export function Tile({ ask, over }: { ask: Ask; over?: boolean }) {
  const s = useStyles();
  return (
    <div className={mergeClasses(s.tile, over && s.poured)} style={{ backgroundColor: ask.colour }}>
      <div className={mergeClasses(s.words, over && s.arrive)}>
        <p className={s.said}>{ask.said}</p>
        <p className={s.made}>{ask.made}</p>
      </div>
      <Motif name={ask.picture} className={s.picture} />
    </div>
  );
}

export function Welcome({ hold }: { /** Somebody is busy with the form: nothing moves beside it. */ hold?: boolean }) {
  const s = useStyles();
  const [{ at, was }, setAt] = useState<{ at: number; was: number | null }>({ at: 0, was: null });
  const [turned, setTurned] = useState(0);
  const go = (to: number) => setAt((now) => (now.at === to ? now : { at: to, was: now.at }));

  useEffect(() => {
    if (hold || turned >= ASKS.length || still()) return;
    const t = setTimeout(() => {
      setTurned((n) => n + 1);
      setAt((now) => ({ at: (now.at + 1) % ASKS.length, was: now.at }));
    }, EACH_MS);
    return () => clearTimeout(t);
  }, [at, hold, turned]);

  return (
    <section className={s.stage} aria-label="Things you can ask Primnox for">
      {was !== null && (
        <div aria-hidden="true">
          <Tile ask={ASKS[was]} />
        </div>
      )}
      <Tile key={at} ask={ASKS[at]} over={was !== null} />
      <div className={s.picks} role="group" aria-label="Show another">
        {ASKS.map((ask, i) => (
          <button
            key={ask.said}
            type="button"
            className={s.pick}
            aria-pressed={i === at}
            aria-label={ask.said}
            onClick={() => {
              setTurned(ASKS.length);
              go(i);
            }}
          >
            <i />
          </button>
        ))}
      </div>
    </section>
  );
}
