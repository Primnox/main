/* Single import site for Fluent v9 theming: nothing outside this file needs
 * to know about createDarkTheme/createLightTheme or the brand ramps directly.
 *
 * Two pieces of user-facing state meet here, both persisted to localStorage
 * and settable from anywhere in the tree (Settings > Appearance uses both):
 * the mode (system/light/dark, lib/theme-mode.tsx, useThemeMode()) and the
 * palette (one of five colour sets, lib/palette.tsx, usePalette()).
 * `mode` only seeds the very first render before localStorage/system
 * preference is read.
 */
import { useLayoutEffect } from 'react';
import { AriaLiveAnnouncer, FluentProvider } from '@fluentui/react-components';
import { ThemeModeContext, useThemeModeState, type ThemeMode } from '../lib/theme-mode';
import { PaletteContext, usePaletteState } from '../lib/palette';
import { BackdropContext, useBackdropState } from '../lib/backdrop';
import { useDaylightStep } from '../lib/daylight';
import { getPalette, type PaletteName } from '../lib/palettes';
import { primnoxTheme } from '../lib/fluent-theme';

/* The three palette colours as plain CSS variables, for the stylesheets that
 * are not Fluent components: the fluid loaders, the fluid surfaces (aurora,
 * drop, glass) and anything drawn on a canvas. Put on <html> rather than on
 * FluentProvider's element so portals and the busy edge see them too.
 *
 * Dark mode uses the palette as it is: deep 90, main 120, light 150. On a
 * light ground the light colour would vanish, so the roles shift down the
 * ramp: deep 60, main 80 (Fluent's own brand text step there), light 100. */
function publishPaletteVars(name: PaletteName, mode: 'light' | 'dark') {
  if (typeof document === 'undefined') return;
  const { ramp, main: markColour, drop } = getPalette(name);
  const [deep, main, light] = mode === 'dark' ? [ramp[90], ramp[120], ramp[150]] : [ramp[60], ramp[80], ramp[100]];
  const root = document.documentElement;
  root.style.setProperty('--pnx-deep', deep);
  root.style.setProperty('--pnx-main', main);
  root.style.setProperty('--pnx-light', light);
  // The mark keeps the palette's own main colour in both modes, as on the
  // end card; the drop button's two stops are chosen for its white label.
  root.style.setProperty('--pnx-mark', markColour);
  root.style.setProperty('--pnx-drop-from', drop[0]);
  root.style.setProperty('--pnx-drop-to', drop[1]);
  root.dataset.pnxPalette = name;
}

/* Which buttons are the one you came for, said on the button itself. Fluent only says it in the names it makes up
 * for its styles, and in Poured and Liquid that button is a drop (frontend/src/styles/style-chrome.css). */
const sayMain = (state: unknown) => {
  const { appearance, root } = state as { appearance?: string; root: { className?: string } };
  if (appearance === 'primary') root.className = `${root.className ?? ''} pnx-primary`;
};
const HOOKS = { useButtonStyles_unstable: sayMain, useMenuButtonStyles_unstable: sayMain, useToggleButtonStyles_unstable: sayMain, useCompoundButtonStyles_unstable: sayMain };

export function PrimnoxFluentProvider({
  mode: defaultMode = 'dark',
  children,
}: {
  mode?: ThemeMode;
  children: React.ReactNode;
}) {
  const themeModeState = useThemeModeState(defaultMode);
  const paletteState = usePaletteState();
  const backdropState = useBackdropState();
  const { backdrop } = backdropState;
  const step = useDaylightStep(backdrop === 'day');
  const { effectiveMode } = themeModeState;
  const { palette, own } = paletteState;

  // Layout effect: set before paint, so a palette change and a cross-fade
  // snapshot never catch the loaders a frame behind the Fluent surfaces.
  useLayoutEffect(() => publishPaletteVars(palette, effectiveMode), [palette, effectiveMode, own]);
  useLayoutEffect(() => {
    if (typeof document !== 'undefined') document.documentElement.dataset.pnxBackdrop = backdrop;
  }, [backdrop]);

  return (
    <ThemeModeContext.Provider value={themeModeState}>
      <PaletteContext.Provider value={paletteState}>
        <BackdropContext.Provider value={backdropState}>
          {/* Fluent's MessageBar announces through useAnnounce(), which does
              nothing unless this provider is mounted — without it every error and
              warning in the app is silent to a screen reader. */}
          <AriaLiveAnnouncer>
            <FluentProvider theme={primnoxTheme(palette, effectiveMode, backdrop, step)} customStyleHooks_unstable={HOOKS}>{children}</FluentProvider>
          </AriaLiveAnnouncer>
        </BackdropContext.Provider>
      </PaletteContext.Provider>
    </ThemeModeContext.Provider>
  );
}
