import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Button, Caption1, Tooltip, makeStyles, tokens, useFluent } from '@fluentui/react-components';
import { PnxChevronLeft, PnxChevronRight, PnxDismiss } from '@primnox/ui';
import { slidesOf } from '../../lib/docSlides';
import { MarkdownMessage } from '../MarkdownMessage';

const useStyles = makeStyles({
  root: {
    position: 'fixed', top: 0, right: 0, bottom: 0, left: 0, zIndex: 1000, display: 'flex', flexDirection: 'column',
    backgroundColor: tokens.colorNeutralBackground3, color: tokens.colorNeutralForeground1, outlineStyle: 'none',
  },
  stage: { flex: 1, minHeight: 0, display: 'grid', placeItems: 'center', overflow: 'auto', padding: 'clamp(16px, 5vh, 64px) clamp(16px, 7vw, 120px)' },
  slide: {
    width: '100%', maxWidth: '1100px',
    '& h1': { fontSize: '44px', lineHeight: 1.15, letterSpacing: '-.02em', margin: '0 0 20px' },
    '& h2': { fontSize: '36px', lineHeight: 1.2, letterSpacing: '-.015em', margin: '0 0 18px' },
    '& h3': { fontSize: '26px', margin: '20px 0 10px' },
    '& p, & li': { fontSize: '23px', lineHeight: 1.5 },
    '& td, & th': { fontSize: '19px' },
    '& .pnx-table-tools': { display: 'none' },
  },
  bar: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalL}` },
  count: { color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums', minWidth: '56px', textAlign: 'center' },
  grow: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: tokens.colorNeutralForeground3 },
  line: { height: '3px', backgroundColor: 'color-mix(in srgb, currentColor 10%, transparent)' },
  done: { height: '100%', backgroundColor: 'var(--pnx-main, #8e95e1)', transition: 'width 260ms cubic-bezier(0.23, 1, 0.32, 1)' },
});

/** A document shown as slides, over everything. Arrows, space, a click or a swipe turn them. */
export function Present({ title, markdown, onClose }: { title: string; markdown: string; onClose: () => void }) {
  const s = useStyles();
  const slides = useMemo(() => slidesOf(markdown), [markdown]);
  const [at, setAt] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const slide = useRef<HTMLDivElement>(null);
  const { targetDocument } = useFluent();
  const last = slides.length - 1;
  const go = (n: number) => setAt(Math.max(0, Math.min(last, n)));

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    root.current?.focus();
    return () => before?.focus?.();
  }, []);

  /* A full slide is made smaller until it fits, down to a size still read from a chair. */
  useLayoutEffect(() => {
    const el = slide.current;
    const room = el?.parentElement;
    if (!el || !room) return undefined;
    const fit = () => {
      for (let z = 1.15; z >= 0.6; z -= 0.05) {
        el.style.setProperty('zoom', z.toFixed(2));
        if (room.scrollHeight <= room.clientHeight + 1) break;
      }
      room.scrollTop = 0;
    };
    fit();
    window.addEventListener('resize', fit);
    return () => window.removeEventListener('resize', fit);
  }, [at, slides]);

  const down = useRef<{ x: number; y: number } | null>(null);
  return createPortal(
    <div
      ref={root}
      className={s.root}
      role="dialog"
      aria-modal="true"
      aria-label={`Presenting ${title}`}
      tabIndex={-1}
      onKeyDown={(e) => {
        const button = (e.target as HTMLElement).closest('button');
        if (e.key === 'Escape') onClose();
        else if (['ArrowRight', 'ArrowDown', 'PageDown'].includes(e.key) || (e.key === ' ' && !button)) go(at + 1);
        else if (['ArrowLeft', 'ArrowUp', 'PageUp'].includes(e.key)) go(at - 1);
        else if (e.key === 'Home') go(0);
        else if (e.key === 'End') go(last);
        else return;
        e.preventDefault();
        e.stopPropagation();
      }}
    >
      <div className={s.line} aria-hidden="true">
        <div className={s.done} style={{ width: `${((at + 1) / slides.length) * 100}%` }} />
      </div>
      <div
        className={s.stage}
        onPointerDown={(e) => { down.current = { x: e.clientX, y: e.clientY }; }}
        onPointerUp={(e) => {
          const from = down.current;
          down.current = null;
          if (!from || (e.target as HTMLElement).closest('a, button, input')) return;
          const dx = e.clientX - from.x;
          if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(e.clientY - from.y)) go(at + (dx < 0 ? 1 : -1));
          // A press, not words being selected.
          else if (Math.abs(dx) < 5 && !window.getSelection()?.toString()) go(at + (e.clientX < window.innerWidth / 3 ? -1 : 1));
        }}
      >
        <div ref={slide} key={at} className={`pnx-reply-in ${s.slide}`} aria-live="polite">
          <MarkdownMessage text={slides[at] ?? ''} />
        </div>
      </div>
      <div className={s.bar}>
        <Caption1 className={s.grow}>{title}</Caption1>
        <Tooltip content="Back" relationship="label">
          <Button appearance="subtle" icon={<PnxChevronLeft />} disabled={at === 0} onClick={() => go(at - 1)} />
        </Tooltip>
        <Caption1 className={s.count}>{at + 1} of {slides.length}</Caption1>
        <Tooltip content="Next" relationship="label">
          <Button appearance="subtle" icon={<PnxChevronRight />} disabled={at === last} onClick={() => go(at + 1)} />
        </Tooltip>
        <Tooltip content="Stop presenting (Esc)" relationship="label">
          <Button appearance="subtle" icon={<PnxDismiss />} onClick={onClose} />
        </Tooltip>
      </div>
    </div>,
    // Inside the theme's own element, or none of its colours reach here.
    (targetDocument ?? document).querySelector('.fui-FluentProvider') ?? document.body,
  );
}
