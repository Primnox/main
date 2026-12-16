import { useLayoutEffect, useRef, useSyncExternalStore, type CSSProperties, type ReactNode } from 'react';
import { faceState, onFace, showFace } from './engine';
import { useFace } from './facePref';
import type { Mood } from './faceMood';

/** Whether Primnox wears the strip here: it was picked, and this device can draw it. */
export function useStrip(): boolean {
  const kind = useFace();
  const state = useSyncExternalStore(onFace, faceState);
  return kind === 'strip' && state !== 'failed';
}

/** A place the strip can be. `fallback` is what stands here when it can't be drawn, or the
 *  person picked the drop. Decorative: the words beside it say what is happening. */
export function Face({
  mood,
  width,
  height,
  zoom = 1,
  rank = 0,
  dark = false,
  fallback = null,
  className,
  style,
}: {
  mood: Mood;
  width: number | string;
  height: number | string;
  zoom?: number;
  /** The highest-ranked place on screen has it. */
  rank?: number;
  /** This place is dark whatever the theme is. */
  dark?: boolean;
  fallback?: ReactNode;
  className?: string;
  style?: CSSProperties;
}) {
  const on = useStrip();
  const ref = useRef<HTMLSpanElement>(null);
  const place = useRef<ReturnType<typeof showFace> | null>(null);
  const wanted = useRef(mood);
  wanted.current = mood;
  useLayoutEffect(() => {
    if (!on || !ref.current) return undefined;
    const p = showFace({ el: ref.current, mood: wanted.current, zoom, rank, dark });
    place.current = p;
    return () => {
      place.current = null;
      p.leave();
    };
  }, [on, zoom, rank, dark]);
  useLayoutEffect(() => place.current?.mood(mood), [mood]);
  if (!on) return <>{fallback}</>;
  return <span ref={ref} className={`pnx-strip${className ? ` ${className}` : ''}`} data-mood={mood} aria-hidden="true" style={{ width, height, ...style }} />;
}
