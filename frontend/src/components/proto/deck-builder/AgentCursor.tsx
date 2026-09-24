import { forwardRef } from 'react';
import { makeStyles, tokens } from '@fluentui/react-components';
import { primnoxBrandRamp } from '@primnox/ui';

/* The same pointer Computer Use paints over the desktop (computer/pointer.py,
 * `_render`): a plain arrow with a name chip, the Teams / Google Docs shape
 * everyone already reads as "someone else's cursor". Same polygon, same chip
 * geometry, so the two read as one agent.
 *
 * One deliberate difference: the colour. pointer.py hard-codes indigo
 * (99, 102, 241); here it is the brand ramp's step 120, the periwinkle in the
 * Primnox mark, because the app has since moved to that palette. The chip's
 * text is near-black rather than white: white on this periwinkle is 2.79:1,
 * near-black is 7.06:1.
 */
const FILL = primnoxBrandRamp[120];
const ARROW = '6,4 6,26 12,20 16,29 20,27 16,18 24,18';

const useStyles = makeStyles({
  root: {
    position: 'absolute',
    left: 0,
    top: 0,
    pointerEvents: 'none',
    zIndex: 3,
    // Hot spot of the arrow is its tip at (6, 4).
    marginLeft: '-6px',
    marginTop: '-4px',
    willChange: 'transform',
  },
  chip: {
    position: 'absolute',
    left: '18px',
    top: '14px',
    height: '20px',
    paddingLeft: '7px',
    paddingRight: '7px',
    borderRadius: '9px',
    backgroundColor: FILL,
    color: tokens.colorNeutralBackground3,
    fontFamily: tokens.fontFamilyBase,
    fontSize: tokens.fontSizeBase100,
    fontWeight: tokens.fontWeightSemibold,
    lineHeight: '20px',
    whiteSpace: 'nowrap',
    boxShadow: tokens.shadow4,
  },
});

/* Positioned by the player writing `transform` straight onto this element,
   not through props: a cursor moving at display rate through React state
   re-rendered the whole transcript every frame, and measured, the build
   fell seconds behind the model because of it. */
export const AgentCursor = forwardRef<HTMLDivElement, { label?: string }>(function AgentCursor(
  { label = 'Primnox' }, ref,
) {
  const s = useStyles();
  return (
    <div ref={ref} className={s.root} aria-hidden="true">
      <span className={s.chip}>{label}</span>
      <svg width="32" height="34" viewBox="0 0 32 34" style={{ position: 'relative' }}>
        <polygon points={ARROW} fill={FILL} stroke="#FFFFFF" strokeOpacity={0.9} strokeWidth={1}
                 strokeLinejoin="round" />
      </svg>
    </div>
  );
});
