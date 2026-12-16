import { createContext, useContext, useMemo, useState } from 'react';
import { flushSync } from 'react-dom';
import { DEFAULT_PALETTE, isPaletteName, type PaletteName } from './palettes';

/* The user's palette: which of the five colour sets the whole app is drawn in.
 * Lives beside the light/dark mode (lib/theme-mode.tsx) and works the same
 * way: saved in the browser, read before the first render, changeable from
 * Settings › Appearance through usePalette(). */

const STORAGE_KEY = 'primnox.palette';

interface PaletteContextValue {
  palette: PaletteName;
  setPalette: (name: PaletteName) => void;
}

export const PaletteContext = createContext<PaletteContextValue | null>(null);

export function usePalette() {
  const ctx = useContext(PaletteContext);
  if (!ctx) throw new Error('usePalette must be used inside a PrimnoxFluentProvider');
  return ctx;
}

type ViewTransitionDocument = Document & { startViewTransition?: (update: () => void) => { ready: Promise<void>; finished: Promise<void> } };

/* A palette change cross-fades where the webview can (WebView2 can), so the
 * loaders, the aurora and every brand surface change colour together instead
 * of snapping. Skipped when the user asks for less motion. */
function withCrossFade(update: () => void) {
  const doc = typeof document === 'undefined' ? null : (document as ViewTransitionDocument);
  const reduce = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  if (doc?.startViewTransition && !reduce) {
    // Called off by a resize, the change is still made: nothing to report.
    const t = doc.startViewTransition(update);
    t?.ready?.catch(() => undefined);
    t?.finished?.catch(() => undefined);
  } else {
    update();
  }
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

  const setPalette = (next: PaletteName) => {
    if (!isPaletteName(next)) return;
    // flushSync: the transition snapshots the page when the callback returns,
    // so React has to have painted the new palette by then.
    withCrossFade(() => flushSync(() => setState(next)));
    try {
      window.localStorage?.setItem(STORAGE_KEY, next);
    } catch {
      // Storage blocked: the choice lasts until the app is closed.
    }
  };

  return useMemo(() => ({ palette, setPalette }), [palette]);
}
