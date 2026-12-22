import { createContext, useContext, useMemo, useState } from 'react';
import { pour, type At } from './pour';
import { DEFAULT_PALETTE, isPaletteName, ownPalette, setOwnColour, type PaletteName } from './palettes';

/* The user's palette: which of the five colour sets the whole app is drawn in.
 * Lives beside the light/dark mode (lib/theme-mode.tsx) and works the same
 * way: saved in the browser, read before the first render, changeable from
 * Settings › Appearance through usePalette(). */

const STORAGE_KEY = 'primnox.palette';

interface PaletteContextValue {
  palette: PaletteName;
  /** `at`: where it was asked for, which the colour spreads from (lib/pour.ts). */
  setPalette: (name: PaletteName, at?: At) => void;
  /** Your own colour, as chosen; and choosing it, which also turns to it. */
  own: string;
  setOwn: (hex: string) => void;
}

export const PaletteContext = createContext<PaletteContextValue | null>(null);

export function usePalette() {
  const ctx = useContext(PaletteContext);
  if (!ctx) throw new Error('usePalette must be used inside a PrimnoxFluentProvider');
  return ctx;
}

export function usePaletteState(initial: PaletteName = DEFAULT_PALETTE): PaletteContextValue {
  const [palette, setState] = useState<PaletteName>(() => {
    if (typeof window === 'undefined') return initial;
    try {
      const stored = window.localStorage?.getItem(STORAGE_KEY);
      return isPaletteName(stored) ? stored : initial;
    } catch {
      return initial;
    }
  });

  const setPalette = (next: PaletteName, at?: At) => {
    if (!isPaletteName(next)) return;
    if (next !== palette) pour(() => setState(next), at);
    try {
      window.localStorage?.setItem(STORAGE_KEY, next);
    } catch {
      // Storage blocked: the choice lasts until the app is closed.
    }
  };

  const [own, setOwnState] = useState(() => ownPalette().picked!);
  /* No pouring here: it is dragged through, and each colour is on at once. */
  const setOwn = (hex: string) => {
    setOwnColour(hex);
    setOwnState(ownPalette().picked!);
    setState('own');
    try {
      window.localStorage?.setItem(STORAGE_KEY, 'own');
    } catch {
      // As above.
    }
  };

  return useMemo(() => ({ palette, setPalette, own, setOwn }), [palette, own]);
}
