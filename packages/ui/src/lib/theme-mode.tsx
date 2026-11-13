import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { flushSync } from 'react-dom';

export type ThemeMode = 'system' | 'light' | 'dark';

const STORAGE_KEY = 'primnox.theme-mode';

interface ThemeModeContextValue {
  mode: ThemeMode;
  effectiveMode: 'light' | 'dark';
  setMode: (mode: ThemeMode) => void;
}

export const ThemeModeContext = createContext<ThemeModeContextValue | null>(null);

/* Read/write the user's theme choice. Used by both PrimnoxFluentProvider
 * (to pick which theme object to render) and any settings UI that lets the
 * user change it — Context rather than prop drilling since the provider
 * sits above the whole app and the setting can be changed from deep inside
 * it (Settings > Appearance).
 */
export function useThemeMode() {
  const ctx = useContext(ThemeModeContext);
  if (!ctx) throw new Error('useThemeMode must be used inside a PrimnoxFluentProvider');
  return ctx;
}

function systemPrefersDark() {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches;
}

export function useThemeModeState(initial: ThemeMode): ThemeModeContextValue {
  const [mode, setModeState] = useState<ThemeMode>(() => {
    if (typeof window === 'undefined') return initial;
    const stored = window.localStorage?.getItem(STORAGE_KEY);
    return stored === 'system' || stored === 'light' || stored === 'dark' ? stored : initial;
  });
  const [systemDark, setSystemDark] = useState(systemPrefersDark);

  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onChange = () => setSystemDark(mq.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  const setMode = (next: ThemeMode) => {
    // One cross-fade of the whole window, where the webview can (View
    // Transitions; motion.css sets its timing), instead of every surface
    // snapping to its new colour at once. Not when less motion is asked for.
    const doc = typeof document === 'undefined'
      ? null
      : (document as Document & { startViewTransition?: (update: () => void) => unknown });
    const still = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (doc?.startViewTransition && !still) doc.startViewTransition(() => flushSync(() => setModeState(next)));
    else setModeState(next);
    try {
      window.localStorage?.setItem(STORAGE_KEY, next);
    } catch {
      // Private-browsing / storage-blocked contexts: the choice just won't
      // survive a reload, which is a reasonable degradation.
    }
  };

  const effectiveMode = mode === 'system' ? (systemDark ? 'dark' : 'light') : mode;

  // Native chrome — scrollbars, form controls — follows color-scheme, not the
  // Fluent theme. Without this the dark app drew bright white scrollbars.
  useEffect(() => {
    if (typeof document !== 'undefined') document.documentElement.style.colorScheme = effectiveMode;
  }, [effectiveMode]);

  return useMemo(() => ({ mode, effectiveMode, setMode }), [mode, effectiveMode]);
}
