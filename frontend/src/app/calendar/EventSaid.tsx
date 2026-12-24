/* A new event in one line: what is typed, and under it the event as it was understood (said.ts), so a wrong guess is seen
 * before it is kept. All the boxes there used to be are behind Change the details, filled in from the line; one that is
 * changed by hand is left as it is by what is typed after. */
import { useState } from 'react';
import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxLocation16 } from '@primnox/ui';
import { COLOURS, INK } from '../desk/colours';
import { TileSkin } from '../liquid/Skin';

const EXAMPLES = ['Dinner with Meera Friday 8pm', 'Dentist tomorrow at 4 for 30 minutes', 'Yoga every Tuesday 7am', 'Goa trip 3 to 6 January', 'Tell me the news every morning at 8'];

const useStyles = makeStyles({
  box: {
    boxSizing: 'border-box', width: '100%', margin: 0, padding: '6px 2px 10px', border: 0, borderRadius: 0, outline: 'none', background: 'none', color: tokens.colorNeutralForeground1,
    fontFamily: 'inherit', fontSize: 'clamp(22px, 5vw, 30px)', lineHeight: 1.2, fontWeight: 700, letterSpacing: '-0.035em',
    borderBottom: `2px solid ${tokens.colorNeutralStroke1}`,
    ':focus': { borderBottomColor: 'var(--pnx-main, #8e95e1)' },
    '::placeholder': { color: tokens.colorNeutralForeground4, opacity: 1 },
  },
  seen: { position: 'relative', isolation: 'isolate', boxSizing: 'border-box', minHeight: '132px', padding: '20px 24px', borderRadius: '24px', display: 'flex', flexDirection: 'column', gap: '4px', color: INK, transitionProperty: 'background-color', transitionDuration: '220ms' },
  title: { fontSize: '26px', lineHeight: 1.15, fontWeight: 700, letterSpacing: '-0.035em', overflowWrap: 'anywhere' },
  waiting: { opacity: 0.55 },
  /* With the boxes under it, which say the rest: on a phone it left them one line of the screen. */
  small: { minHeight: 0, padding: '14px 18px', borderRadius: '16px' },
  smallTitle: { fontSize: '19px' },
  when: { fontSize: '17px', lineHeight: 1.35, fontWeight: 600 },
  more: { display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: 'auto', paddingTop: '10px' },
  chip: { display: 'inline-flex', alignItems: 'center', gap: '5px', minHeight: '28px', boxSizing: 'border-box', padding: '4px 12px', borderRadius: '99px', backgroundColor: 'rgb(12 12 20 / 0.13)', fontSize: '14px', lineHeight: 1.3, fontWeight: 600, overflowWrap: 'anywhere' },
});

export function EventSaid({ text, onText, title, when, chips, location, ask, small }: {
  text: string; onText: (text: string) => void;
  title: string; /** In words: "Friday, December 25, 8:00 – 9:00 PM". */ when: string;
  chips: string[]; location: string; /** Primnox does something then. */ ask: boolean; small: boolean;
}) {
  const s = useStyles();
  const [example] = useState(() => EXAMPLES[Math.floor(Math.random() * EXAMPLES.length)]);
  const empty = !text.trim() && !title.trim();
  const colour = COLOURS[ask ? 0 : 3];
  return (
    <>
      <input className={s.box} value={text} onChange={(e) => onText(e.target.value)} placeholder={example} aria-label="What and when" autoFocus autoComplete="off" spellCheck={false} dir="auto" />
      <div className={mergeClasses('pnx-event-seen', s.seen, small && s.small)} style={{ backgroundColor: colour }} role="status">
        <TileSkin colour={colour} seed={4} />
        {empty ? (
          <>
            <span className={s.title}>Say what it is, and when</span>
            <span className={s.when}>As you would to a person. The day, the time and how often are worked out from it.</span>
          </>
        ) : (
          <>
            <span className={mergeClasses(s.title, small && s.smallTitle, !title.trim() && s.waiting)} dir="auto">{title.trim() || 'What is it?'}</span>
            <span className={s.when}>{when}</span>
            {!small && (chips.length > 0 || location) && (
              <span className={s.more}>
                {location && <span className={s.chip}><PnxLocation16 aria-hidden="true" />{location}</span>}
                {chips.map((c) => <span key={c} className={s.chip}>{c}</span>)}
              </span>
            )}
          </>
        )}
      </div>
    </>
  );
}
