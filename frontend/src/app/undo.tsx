import { useEffect, useRef, useState } from 'react';
import { Button, Text, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { errorText } from '../lib/crs';

/* "Chat archived. Undo": one quiet bar at the foot of the window, for things that
 * can be taken back. Not for what can't: a delete that is final asks first instead.
 *
 * offerUndo() is called from anywhere; UndoBar, mounted once in App, shows it. */
type Offer = { text: string; undo: () => unknown; n: number };
const EVENT = 'primnox:undo';
export const UNDO_MS = 7000;
let count = 0;

export function offerUndo(text: string, undo: () => unknown) {
  window.dispatchEvent(new CustomEvent<Offer>(EVENT, { detail: { text, undo, n: ++count } }));
}

const useStyles = makeStyles({
  dock: { position: 'fixed', left: 0, right: 0, bottom: '24px', zIndex: 60, display: 'flex', justifyContent: 'center', pointerEvents: 'none',
    // A phone's message box is at the foot of the screen: this stays off it.
    '@media (max-width: 640px)': { bottom: 'auto', top: '64px' } },
  bar: {
    pointerEvents: 'auto',
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    maxWidth: 'calc(100vw - 32px)',
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalXS} ${tokens.spacingVerticalXS} ${tokens.spacingHorizontalL}`,
    borderRadius: tokens.borderRadiusCircular,
    backgroundColor: tokens.colorNeutralBackground1,
    border: `1px solid ${tokens.colorNeutralStroke1}`,
    boxShadow: tokens.shadow28,
  },
  text: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
});

export function UndoBar() {
  const s = useStyles();
  const [offer, setOffer] = useState<Offer | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const held = useRef(false);
  useEffect(() => {
    const on = (e: Event) => {
      setFailed(null);
      held.current = false;
      setOffer((e as CustomEvent<Offer>).detail);
    };
    window.addEventListener(EVENT, on);
    return () => window.removeEventListener(EVENT, on);
  }, []);
  useEffect(() => {
    if (!offer) return undefined;
    // Not while it is pointed at or focused: it would leave as it is being pressed.
    const t = window.setInterval(() => {
      if (!held.current) setOffer(null);
    }, UNDO_MS);
    return () => window.clearInterval(t);
  }, [offer, failed]);
  const hold = (on: boolean) => () => { held.current = on; };
  return (
    <div className={s.dock} role="status">
      {offer && (
        <div key={offer.n} className={mergeClasses('pnx-undo', s.bar)} onPointerEnter={hold(true)} onPointerLeave={hold(false)} onFocus={hold(true)} onBlur={hold(false)}>
          <Text className={s.text}>{failed ?? offer.text}</Text>
          <Button
            appearance="transparent"
            shape="circular"
            onClick={async () => {
              try {
                await offer.undo();
                setOffer(null);
              } catch (e) {
                setFailed(errorText(e, 'That couldn’t be undone. Try again.'));
              }
            }}
          >
            Undo
          </Button>
        </div>
      )}
    </div>
  );
}
