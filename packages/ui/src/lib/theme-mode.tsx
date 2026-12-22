import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { pour, type At } from './pour';

export type ThemeMode = 'system' | 'light' | 'dark';

const STORAGE_KEY = 'primnox.theme-mode';

interface ThemeModeContextValue {
  mode: ThemeMode;
  effectiveMode: 'light' | 'dark';
  /** `at`: where it was asked for, which the new light spreads from (lib/pour.ts). */
  setMode: (mode: ThemeMode, at?: At) => void;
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

  const setMode = (next: ThemeMode, at?: At) => {
    const looks = next === 'system' ? (systemDark ? 'dark' : 'light') : next;
    // System to Dark on a dark system changes nothing to look at.
    if (looks === effectiveMode) setModeState(next);
    else pour(() => setModeState(next), at);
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
    if (typeof document !== 'undefined') {
      document.documentElement.style.colorScheme = effectiveMode;
      // For plain stylesheets that need the mode (fluid-surfaces.css's glass).
      document.documentElement.dataset.pnxMode = effectiveMode;
      document.querySelector('meta[name="theme-color"]')?.setAttribute('content', effectiveMode === 'dark' ? '#000000' : '#f5f5f5');
    }
  }, [effectiveMode]);

  return useMemo(() => ({ mode, effectiveMode, setMode }), [mode, effectiveMode, systemDark]);
}
