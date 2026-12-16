import { useEffect, useState } from 'react';

/* How big the words of a chat are: yours, the replies and the message box. The controls
 * around them keep their size (Density has its own say over those), so a larger text
 * gives more words room instead of pushing buttons off the screen.
 * Applied as --pnx-text on <html>, a multiplier the chat's own sizes are worked out from. */
export type TextSize = 'small' | 'standard' | 'large' | 'larger';
export const TEXT_SIZES: TextSize[] = ['small', 'standard', 'large', 'larger'];
export const TEXT_SCALE: Record<TextSize, number> = { small: 0.9, standard: 1, large: 1.15, larger: 1.3 };
const KEY = 'primnox.textSize';
const EVENT = 'pnx-text-size';

export function readTextSize(): TextSize {
  try {
    const v = window.localStorage.getItem(KEY) as TextSize | null;
    return v && TEXT_SIZES.includes(v) ? v : 'standard';
  } catch {
    return 'standard';
  }
}

export function applyTextSize(size: TextSize) {
  if (typeof document === 'undefined') return;
  const root = document.documentElement.style;
  if (size === 'standard') root.removeProperty('--pnx-text');
  else root.setProperty('--pnx-text', String(TEXT_SCALE[size]));
}

export function setTextSize(size: TextSize) {
  applyTextSize(size);
  try {
    if (size === 'standard') window.localStorage.removeItem(KEY);
    else window.localStorage.setItem(KEY, size);
  } catch {
    /* storage blocked: it holds until a reload */
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: size }));
}

export function useTextSize(): [TextSize, (size: TextSize) => void] {
  const [size, setSize] = useState<TextSize>(readTextSize);
  useEffect(() => {
    const on = (e: Event) => setSize((e as CustomEvent<TextSize>).detail);
    // Another window of the app changed it.
    const onStorage = (e: StorageEvent) => {
      if (e.key === KEY || e.key === null) {
        const next = readTextSize();
        applyTextSize(next);
        setSize(next);
      }
    };
    window.addEventListener(EVENT, on);
    window.addEventListener('storage', onStorage);
    return () => {
      window.removeEventListener(EVENT, on);
      window.removeEventListener('storage', onStorage);
    };
  }, []);
  return [size, setTextSize];
}
