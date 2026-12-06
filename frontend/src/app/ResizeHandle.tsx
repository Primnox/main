import { useCallback, useRef, useState } from 'react';
import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';

/* A side pane's width, dragged by its inner edge and kept between runs.
   Double-click (or Home) puts it back; arrow keys move it for anyone not
   using a pointer. The width is clamped on read, so a width saved on a big
   screen never opens wider than `max` on a small one. */

const STORE = 'primnox.paneWidth.';

function readWidth(key: string, fallback: number, min: number, max: number): number {
  try {
    const n = Number(localStorage.getItem(STORE + key));
    if (Number.isFinite(n) && n > 0) return Math.min(max, Math.max(min, n));
  } catch {
    /* storage refused: use the default */
  }
  return fallback;
}

export function usePaneWidth(key: string, fallback: number, min: number, max: number) {
  const [width, setWidthState] = useState(() => readWidth(key, fallback, min, max));
  const setWidth = useCallback(
    (n: number) => {
      const w = Math.round(Math.min(max, Math.max(min, n)));
      setWidthState(w);
      try {
        if (w === fallback) localStorage.removeItem(STORE + key);
        else localStorage.setItem(STORE + key, String(w));
      } catch {
        /* kept for this run only */
      }
    },
    [key, fallback, min, max],
  );
  return { width, setWidth, reset: () => setWidth(fallback), min, max };
}

const useStyles = makeStyles({
  handle: {
    position: 'absolute',
    top: 0,
    bottom: 0,
    width: '8px',
    zIndex: 2,
    cursor: 'col-resize',
    touchAction: 'none',
    outline: 'none',
    '::after': {
      content: '""',
      position: 'absolute',
      top: 0,
      bottom: 0,
      left: '3px',
      width: '2px',
      borderRadius: '1px',
      backgroundColor: tokens.colorBrandStroke1,
      opacity: 0,
      transform: 'scaleY(0.6)',
      transition: 'opacity 0.18s ease, transform 0.32s cubic-bezier(0.22, 1, 0.36, 1)',
    },
    ':hover::after': { opacity: 0.7, transform: 'scaleY(1)' },
    ':focus-visible::after': { opacity: 1, transform: 'scaleY(1)' },
    '@media (prefers-reduced-motion: reduce)': { '::after': { transition: 'none', transform: 'none' } },
  },
  dragging: { '::after': { opacity: 1, transform: 'scaleY(1)' } },
  /* Which edge of the pane it sits on: the edge facing the main area. */
  atRight: { right: '-4px' },
  atLeft: { left: '-4px' },
});

export function ResizeHandle({
  pane,
  edge,
  label,
}: {
  pane: ReturnType<typeof usePaneWidth>;
  /** The pane's edge the handle is on. A pane on the left is resized from its right edge. */
  edge: 'left' | 'right';
  label: string;
}) {
  const styles = useStyles();
  const [dragging, setDragging] = useState(false);
  const start = useRef<{ x: number; w: number } | null>(null);
  const dir = edge === 'right' ? 1 : -1;

  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      aria-valuenow={pane.width}
      aria-valuemin={pane.min}
      aria-valuemax={pane.max}
      tabIndex={0}
      title="Drag to resize · double-click to reset"
      className={mergeClasses(styles.handle, edge === 'right' ? styles.atRight : styles.atLeft, dragging && styles.dragging)}
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId);
        start.current = { x: e.clientX, w: pane.width };
        setDragging(true);
      }}
      onPointerMove={(e) => {
        if (!start.current) return;
        pane.setWidth(start.current.w + dir * (e.clientX - start.current.x));
      }}
      onPointerUp={(e) => {
        (e.currentTarget as HTMLElement).releasePointerCapture?.(e.pointerId);
        start.current = null;
        setDragging(false);
      }}
      onPointerCancel={() => {
        start.current = null;
        setDragging(false);
      }}
      onDoubleClick={pane.reset}
      onKeyDown={(e) => {
        const step = e.shiftKey ? 64 : 16;
        if (e.key === 'ArrowLeft') pane.setWidth(pane.width - dir * step);
        else if (e.key === 'ArrowRight') pane.setWidth(pane.width + dir * step);
        else if (e.key === 'Home') pane.reset();
        else return;
        e.preventDefault();
      }}
    />
  );
}
