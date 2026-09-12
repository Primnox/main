/* Single import site for Fluent v9 theming: nothing outside this file needs
 * to know about createDarkTheme/createLightTheme or the brand ramp directly.
 *
 * `mode` defaults to dark and isn't wired to any user-facing toggle — the CRT
 * app has no light mode today, and this feature only proves the theme works,
 * it doesn't ship a switcher. The prop exists so a dev-only view can flip
 * between primnoxDarkTheme/primnoxLightTheme without a rebuild.
 */
import { FluentProvider } from '@fluentui/react-components';
import { primnoxDarkTheme, primnoxLightTheme } from '../lib/fluent-theme';

export function PrimnoxFluentProvider({
  mode = 'dark',
  children,
}: {
  mode?: 'dark' | 'light';
  children: React.ReactNode;
}) {
  return <FluentProvider theme={mode === 'dark' ? primnoxDarkTheme : primnoxLightTheme}>{children}</FluentProvider>;
}
