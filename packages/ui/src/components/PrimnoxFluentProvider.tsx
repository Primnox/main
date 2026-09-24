/* Single import site for Fluent v9 theming: nothing outside this file needs
 * to know about createDarkTheme/createLightTheme or the brand ramp directly.
 *
 * The theme mode (system/light/dark) is real, user-facing state — see
 * lib/theme-mode.tsx — persisted to localStorage and readable/settable from
 * anywhere in the tree via useThemeMode() (Settings > Appearance uses it).
 * `defaultMode` only seeds the very first render before localStorage/system
 * preference is read.
 */
import { AriaLiveAnnouncer, FluentProvider } from '@fluentui/react-components';
import { ThemeModeContext, useThemeModeState, type ThemeMode } from '../lib/theme-mode';
import { primnoxDarkTheme, primnoxLightTheme } from '../lib/fluent-theme';

export function PrimnoxFluentProvider({
  mode: defaultMode = 'dark',
  children,
}: {
  mode?: ThemeMode;
  children: React.ReactNode;
}) {
  const themeModeState = useThemeModeState(defaultMode);
  const { effectiveMode } = themeModeState;

  return (
    <ThemeModeContext.Provider value={themeModeState}>
      {/* Fluent's MessageBar announces through useAnnounce(), which does
          nothing unless this provider is mounted — without it every error and
          warning in the app is silent to a screen reader. */}
      <AriaLiveAnnouncer>
        <FluentProvider theme={effectiveMode === 'dark' ? primnoxDarkTheme : primnoxLightTheme}>{children}</FluentProvider>
      </AriaLiveAnnouncer>
    </ThemeModeContext.Provider>
  );
}
