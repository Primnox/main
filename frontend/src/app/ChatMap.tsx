import { useEffect, useRef, useState, type RefObject } from 'react';
import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { landOn } from '../lib/landOn';
import { scrollBehavior } from '../lib/motionPrefs';

/* A long chat's questions, as a column of marks beside it. The one you are reading
 * is lit; point at the column and the words come out; click one to go there.
 * The same journey as Alt+↑ / Alt+↓ (transcriptJump.ts), for people with a mouse. */

export const MAP_FROM = 4;
const ROW = 22;

const useStyles = makeStyles({
  dock: { position: 'relative', height: 0, zIndex: 2 },
  map: {
    position: 'absolute',
    top: '88px',
    right: tokens.spacingHorizontalM,
    maxHeight: 'min(52vh, 460px)',
    width: '34px',
    overflowX: 'hidden',
    overflowY: 'auto',
    scrollbarWidth: 'none',
    '::-webkit-scrollbar': { display: 'none' },
    borderRadius: tokens.borderRadiusXLarge,
    border: '1px solid transparent',
    padding: '6px 0',
    boxSizing: 'border-box',
    transitionProperty: 'width, background-color, border-color, box-shadow',
    transitionDuration: '260ms',
    transitionTimingFunction: 'var(--pnx-ease-out)',
    ':hover, :focus-within': {
      width: '264px',
      backgroundColor: tokens.colorNeutralBackground1,
      border: `1px solid ${tokens.colorNeutralStroke2}`,
      boxShadow: tokens.shadow16,
    },
    ':hover .pnx-map-words, :focus-within .pnx-map-words': { opacity: 1 },
  },
  row: {
    position: 'relative',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'flex-end',
    gap: tokens.spacingHorizontalS,
    width: '262px',
    marginLeft: 'auto',
    height: `${ROW}px`,
    padding: '0 10px 0 12px',
    boxSizing: 'border-box',
    cursor: 'pointer',
    textAlign: 'right',
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
    ':hover': { color: tokens.colorNeutralForeground1 },
    ':hover .pnx-map-mark': { width: '14px', backgroundColor: tokens.colorNeutralForeground2 },
  },
  inner: { position: 'relative', display: 'flex', flexDirection: 'column', width: '262px', float: 'right' },
  words: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', opacity: 0, transition: 'opacity 180ms' },
  mark: {
    flex: 'none',
    width: '9px',
    height: '2px',
    borderRadius: '2px',
    backgroundColor: tokens.colorNeutralForeground4,
    transition: 'width 200ms var(--pnx-ease-out), background-color 200ms',
  },
  /* In the chat's own colour, as the marks in it are. */
  marked: { height: '5px', backgroundColor: 'var(--pnx-marker, var(--pnx-main))' },
  said: { position: 'absolute', width: '1px', height: '1px', overflow: 'hidden', clip: 'rect(0 0 0 0)' },
  here: { color: tokens.colorNeutralForeground1 },
  /* One drop that slides from mark to mark. */
  drop: {
    position: 'absolute',
    right: '10px',
    top: `${ROW / 2 - 2}px`,
    width: '18px',
    height: '4px',
    borderRadius: '4px',
    backgroundColor: tokens.colorBrandForeground1,
    pointerEvents: 'none',
    transition: 'translate 320ms var(--pnx-ease-out)',
  },
});

/** Which question is being read: the last one at or above the middle of the view. */
export function readingIndex(tops: number[], viewHeight: number): number {
  let at = 0;
  for (let i = 0; i < tops.length; i++) if (tops[i] <= viewHeight * 0.45) at = i;
  return at;
}

export function ChatMap({ scroller, items }: { scroller: RefObject<HTMLElement>; items: { id: string; text: string; /** Something in its reply is marked (lib/marks.ts). */ marked?: boolean }[] }) {
  const s = useStyles();
  const [here, setHere] = useState(0);
  const list = useRef<HTMLElement>(null);
  const find = (id: string) => scroller.current?.querySelector<HTMLElement>(`[data-turn="${CSS.escape(id)}"]`) ?? null;
  const ids = items.map((i) => i.id).join(' ');

  useEffect(() => {
    const box = scroller.current;
    if (!box) return undefined;
    let frame = 0;
    const read = () => {
      frame = 0;
      const top = box.getBoundingClientRect().top;
      const tops = ids.split(' ').map((id) => {
        const el = find(id);
        return el ? el.getBoundingClientRect().top - top : Infinity;
      });
      // At the very end the last question counts, however short its reply is.
      const end = box.scrollHeight - box.scrollTop - box.clientHeight < 4;
      setHere(end ? tops.length - 1 : readingIndex(tops, box.clientHeight));
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(read);
    };
    read();
    box.addEventListener('scroll', onScroll, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      box.removeEventListener('scroll', onScroll);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ids, scroller]);

  // A map longer than its own window keeps the lit mark in view.
  useEffect(() => {
    const el = list.current;
    if (!el || el.matches(':hover')) return;
    el.scrollTo?.({ top: here * ROW - el.clientHeight / 2, behavior: scrollBehavior() });
  }, [here]);

  const go = (id: string) => {
    const box = scroller.current;
    const el = find(id);
    if (!box || !el) return;
    landOn(box, el, 12);
    const bubble = el.querySelector<HTMLElement>('[data-jump="prompt"]');
    bubble?.classList.remove('pnx-landed');
    void bubble?.offsetWidth; // restart the ring on a second landing
    bubble?.classList.add('pnx-landed');
    window.setTimeout(() => bubble?.classList.remove('pnx-landed'), 1300);
  };

  if (items.length < MAP_FROM) return null;
  return (
    <div className={s.dock} data-find-skip>
      <nav ref={list} className={mergeClasses('pnx-map', s.map)} aria-label="Your messages in this chat">
        <div className={s.inner}>
          {items.map((item, i) => (
            <button
              key={item.id}
              type="button"
              className={mergeClasses(s.row, i === here && s.here)}
              aria-current={i === here ? 'true' : undefined}
              onClick={() => go(item.id)}
            >
              <span className={mergeClasses('pnx-map-words', s.words)} dir="auto">{item.text.replace(/\s+/g, ' ').slice(0, 90)}</span>
              {item.marked && <span className={s.said}>Marked</span>}
              <span className={mergeClasses('pnx-map-mark', s.mark, item.marked && s.marked)} aria-hidden="true" />
            </button>
          ))}
          <span className={s.drop} style={{ translate: `0 ${here * ROW}px` }} aria-hidden="true" />
        </div>
      </nav>
    </div>
  );
}
