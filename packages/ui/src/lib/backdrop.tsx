import { createContext, useContext, useMemo, useState } from 'react';
import { pour, type At } from './pour';

/* The user's background: what the dark theme's surfaces are made of.
 *
 * The palette (lib/palette.tsx) only colours what signals: the accent, the
 * loaders, the selection. The background is the ground everything sits on,
 * and it is a separate choice so any palette can go on any of them:
 *
 *  - black:    pitch black, neutral greys above it. The default.
 *  - charcoal: the same neutral greys, lifted a few steps: softer on the eyes
 *              in a bright room, and planes separate more clearly.
 *  - tinted:   near-black with the palette's own hue in every plane, so
 *              Lavender reads as midnight blue, Dusk as plum, and so on.
 *  - day:      the light in the room, by the clock (lib/daylight.ts): black at
 *              night, rose at dawn, cool in the morning, amber by evening.
 *
 * Dark mode only: light mode keeps Fluent's own neutrals. Saved in the
 * browser and read before the first render, like the palette and the mode. */

export type Backdrop = 'black' | 'charcoal' | 'tinted' | 'day';

export const BACKDROPS: readonly { name: Backdrop; label: string }[] = [
  { name: 'black', label: 'Pitch black' },
  { name: 'charcoal', label: 'Charcoal' },
  { name: 'tinted', label: 'Tinted' },
  { name: 'day', label: 'Follows the day' },
];

export const DEFAULT_BACKDROP: Backdrop = 'black';

const STORAGE_KEY = 'primnox.background';

export function isBackdrop(value: unknown): value is Backdrop {
  return BACKDROPS.some((b) => b.name === value);
}

interface BackdropContextValue {
  backdrop: Backdrop;
  setBackdrop: (name: Backdrop, at?: At) => void;
}

export const BackdropContext = createContext<BackdropContextValue | null>(null);

export function useBackdrop() {
  const ctx = useContext(BackdropContext);
  if (!ctx) throw new Error('useBackdrop must be used inside a PrimnoxFluentProvider');
  return ctx;
}

export function useBackdropState(initial: Backdrop = DEFAULT_BACKDROP): BackdropContextValue {
  const [backdrop, setState] = useState<Backdrop>(() => {
    if (typeof window === 'undefined') return initial;
    try {
      const stored = window.localStorage?.getItem(STORAGE_KEY);
      return isBackdrop(stored) ? stored : initial;
    } catch {
      return initial;
    }
  });

  const setBackdrop = (next: Backdrop, at?: At) => {
    if (!isBackdrop(next)) return;
    if (next !== backdrop) pour(() => setState(next), at);
    try {
      window.localStorage?.setItem(STORAGE_KEY, next);
    } catch {
      // Storage blocked: the choice lasts until the app is closed.
    }
  };

  return useMemo(() => ({ backdrop, setBackdrop }), [backdrop]);
}
