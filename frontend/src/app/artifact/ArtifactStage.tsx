import { useCallback, useEffect, useImperativeHandle, useRef, useState, forwardRef, type ReactNode } from 'react';
import { makeStyles, mergeClasses } from '@fluentui/react-components';

const useStyles = makeStyles({
  root: { flex: 1, minHeight: '240px', position: 'relative', overflow: 'hidden', cursor: 'grab', touchAction: 'none', userSelect: 'none', ':active': { cursor: 'grabbing' } },
  page: { backgroundColor: '#fff' },
  inner: { position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', transformOrigin: '0 0', padding: '16px', boxSizing: 'border-box', '@media (prefers-reduced-motion: no-preference)': { transition: 'transform 180ms cubic-bezier(0.23, 1, 0.32, 1)' } },
  moving: { transition: 'none !important' },
});

export const MIN_ZOOM = 0.25;
export const MAX_ZOOM = 8;
const clamp = (z: number) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, z));
type At = { z: number; x: number; y: number };
const FIT: At = { z: 1, x: 0, y: 0 };

export type StageHandle = { zoomBy: (factor: number) => void; fit: () => void };

/** A picture that can be zoomed (wheel, pinch, + and −) and dragged about. */
export const ArtifactStage = forwardRef<StageHandle, { label: string; white?: boolean; onZoom?: (zoom: number) => void; children: ReactNode }>(function ArtifactStage({ label, white, onZoom, children }, handle) {
  const s = useStyles();
  const root = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<At>(FIT);
  const [moving, setMoving] = useState(false);
  const fingers = useRef(new Map<number, { x: number; y: number }>());
  useEffect(() => onZoom?.(at.z), [at.z, onZoom]);

  /* Towards a point: what is under it stays under it. */
  const zoomAt = useCallback((factor: number, px: number, py: number) => {
    setAt((a) => {
      const z = clamp(a.z * factor);
      const k = z / a.z;
      return z === 1 && factor < 1 && Math.abs(a.x) + Math.abs(a.y) < 40 ? FIT : { z, x: px - (px - a.x) * k, y: py - (py - a.y) * k };
    });
  }, []);
  const middle = () => ({ x: (root.current?.clientWidth ?? 0) / 2, y: (root.current?.clientHeight ?? 0) / 2 });
  useImperativeHandle(handle, () => ({
    zoomBy: (f) => zoomAt(f, middle().x, middle().y),
    fit: () => setAt(FIT),
  }), [zoomAt]);

  // Not React's onWheel: that one is passive, and the panel would scroll as well.
  useEffect(() => {
    const el = root.current;
    if (!el) return undefined;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = el.getBoundingClientRect();
      zoomAt(Math.exp(-Math.max(-60, Math.min(60, e.deltaY)) * 0.006), e.clientX - r.left, e.clientY - r.top);
    };
    el.addEventListener('wheel', wheel, { passive: false });
    return () => el.removeEventListener('wheel', wheel);
  }, [zoomAt]);

  const local = (e: React.PointerEvent) => {
    const r = root.current!.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  };
  const lift = (e: React.PointerEvent) => {
    fingers.current.delete(e.pointerId);
    if (!fingers.current.size) setMoving(false);
  };
  return (
    <div
      ref={root}
      className={mergeClasses(s.root, white && s.page)}
      role="group"
      tabIndex={0}
      aria-label={`${label}. Drag to move, + and − to zoom, 0 to fit`}
      onPointerDown={(e) => {
        if (e.button !== 0 || (e.target as HTMLElement).closest('button, a, [role="menu"]')) return;
        fingers.current.set(e.pointerId, local(e));
        e.currentTarget.setPointerCapture?.(e.pointerId);
        setMoving(true);
      }}
      onPointerMove={(e) => {
        const was = fingers.current.get(e.pointerId);
        if (!was) return;
        const now = local(e);
        const other = [...fingers.current.entries()].find(([id]) => id !== e.pointerId)?.[1];
        fingers.current.set(e.pointerId, now);
        if (other) {
          const before = Math.hypot(was.x - other.x, was.y - other.y) || 1;
          zoomAt(Math.hypot(now.x - other.x, now.y - other.y) / before, (now.x + other.x) / 2, (now.y + other.y) / 2);
        } else {
          setAt((a) => ({ ...a, x: a.x + now.x - was.x, y: a.y + now.y - was.y }));
        }
      }}
      onPointerUp={lift}
      onPointerCancel={lift}
      onDoubleClick={(e) => {
        if ((e.target as HTMLElement).closest('button')) return;
        const p = local(e as unknown as React.PointerEvent);
        if (at.z > 1.01) setAt(FIT);
        else zoomAt(2, p.x, p.y);
      }}
      onKeyDown={(e) => {
        const m = middle();
        const step = 48;
        if (e.key === '+' || e.key === '=') zoomAt(1.25, m.x, m.y);
        else if (e.key === '-') zoomAt(0.8, m.x, m.y);
        else if (e.key === '0') setAt(FIT);
        else if (e.key === 'ArrowLeft') setAt((a) => ({ ...a, x: a.x + step }));
        else if (e.key === 'ArrowRight') setAt((a) => ({ ...a, x: a.x - step }));
        else if (e.key === 'ArrowUp') setAt((a) => ({ ...a, y: a.y + step }));
        else if (e.key === 'ArrowDown') setAt((a) => ({ ...a, y: a.y - step }));
        else return;
        e.preventDefault();
      }}
    >
      <div className={mergeClasses(s.inner, moving && s.moving)} style={{ transform: `translate(${at.x}px, ${at.y}px) scale(${at.z})` }}>
        {children}
      </div>
    </div>
  );
});
