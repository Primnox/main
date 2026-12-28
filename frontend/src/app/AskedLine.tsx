/* What you asked, on one line at the top, while its answer is all that is on the screen. A request in Code is pushed off by
 * its own steps within seconds, and in a long reply it is pages up: you could not see what you had sent. Clicking it goes
 * back there. */
import { useEffect, useState, type RefObject } from 'react';
import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxArrowUp16 } from '@primnox/ui';
import { landOn } from '../lib/landOn';

export type Asked = { id: string; text: string; files?: number };

const useStyles = makeStyles({
  dock: { position: 'relative', height: 0, zIndex: 1 },
  line: {
    position: 'absolute',
    top: '6px',
    left: 0,
    right: 0,
    margin: '0 auto',
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    width: 'calc(100% - 32px)',
    maxWidth: '760px',
    height: '36px',
    padding: `0 ${tokens.spacingHorizontalM}`,
    boxSizing: 'border-box',
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    borderRadius: tokens.borderRadiusXLarge,
    backgroundColor: `var(--pnx-desk, ${tokens.colorNeutralBackground3})`,
    color: tokens.colorNeutralForeground1,
    boxShadow: tokens.shadow8,
    fontFamily: 'inherit',
    fontSize: tokens.fontSizeBase300,
    textAlign: 'start',
    cursor: 'pointer',
    ':hover': { backgroundColor: `var(--pnx-desk-up, ${tokens.colorNeutralBackground3Hover})` },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}` },
  },
  words: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  quiet: { flex: 'none', color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200 },
});

/** The turn being read whose own request has gone off the top; null while that can be seen, or between two. */
export function askedAbove(turns: { id: string; top: number; bottom: number; askedBottom: number }[], top: number): string | null {
  for (let i = turns.length - 1; i >= 0; i--) {
    const t = turns[i];
    if (t.top > top) continue;
    // The last few lines of an answer are followed by the next request: the line would lie over it.
    return t.askedBottom < top + 12 && t.bottom > top + 72 ? t.id : null;
  }
  return null;
}

export function AskedLine({ scroller, asked }: { scroller: RefObject<HTMLElement | null>; asked: Asked[] }) {
  const s = useStyles();
  const [at, setAt] = useState<string | null>(null);
  const ids = asked.map((a) => a.id).join(' ');
  useEffect(() => {
    const box = scroller.current;
    if (!box) return undefined;
    let frame = 0;
    const read = () => {
      frame = 0;
      const seen: Parameters<typeof askedAbove>[0] = [];
      const top = box.getBoundingClientRect().top;
      const all = box.querySelectorAll<HTMLElement>('[data-turn]');
      // From the end, and no further than the one at the top: a long session has hundreds.
      for (let i = all.length - 1; i >= 0; i--) {
        const r = all[i].getBoundingClientRect();
        if (r.top > top) continue;
        const words = all[i].querySelector('[data-jump="prompt"]');
        if (words) seen.push({ id: all[i].dataset.turn!, top: r.top, bottom: r.bottom, askedBottom: words.getBoundingClientRect().bottom });
        break;
      }
      setAt(askedAbove(seen, top));
    };
    const soon = () => { frame ||= requestAnimationFrame(read); };
    soon();
    box.addEventListener('scroll', soon, { passive: true });
    window.addEventListener('resize', soon);
    return () => {
      cancelAnimationFrame(frame);
      box.removeEventListener('scroll', soon);
      window.removeEventListener('resize', soon);
    };
  }, [scroller, ids]);

  const it = at ? asked.find((a) => a.id === at) : undefined;
  if (!it) return null;
  const go = () => {
    const box = scroller.current;
    const el = [...(box?.querySelectorAll<HTMLElement>('[data-turn]') ?? [])].find((e) => e.dataset.turn === it.id);
    if (box && el) landOn(box, el, 12);
  };
  const text = it.text.replace(/\s+/g, ' ').trim();
  return (
    <div className={s.dock} data-find-skip>
      <button type="button" className={mergeClasses('pnx-asked', s.line)} title="Go back to your message" aria-label={`Go back to your message: ${text.slice(0, 200)}`} onClick={go}>
        <span className={s.words} dir="auto">{text.slice(0, 300)}</span>
        {!!it.files && <span className={s.quiet}>{it.files === 1 ? '1 file' : `${it.files} files`}</span>}
        <PnxArrowUp16 />
      </button>
    </div>
  );
}
