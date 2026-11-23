/* The world, and its one variant.
 *
 * Aurora replaced Tactical Telemetry (deactivated-CRT: flat black, hazard
 * red, zero radius, mono-by-default), the same way Tactical Telemetry once
 * replaced ten palettes ported from primnox.github.io. The lesson from that
 * first cut carries forward: a product that ships more than one visual
 * language at once has every component deciding twice and committing to
 * neither.
 *
 * What's here is Aurora and a substrate variant. #0a0b0e and #111318 are
 * both named in the archetype; the difference between them is the room you
 * are sitting in, not a change of identity. Every other decision — the
 * lavender accent, real radius and elevation, Segoe UI — is identical across
 * both, which is what makes this a variant rather than a second theme.
 */
export type ThemeName = 'aurora' | 'aurora-dim';

export type Theme = {
  name: ThemeName;
  label: string;
  /** Whether the ground is light. Drives contrast checks, not styling. */
  light: boolean;
  swatch: { bg: string; primary: string; accent: string };
};

export const THEMES: Theme[] = [
  { name: 'aurora', label: 'Aurora', light: false,
    swatch: { bg: '#0a0b0e', primary: '#6b78d8', accent: '#838fe6' } },
  { name: 'aurora-dim', label: 'Aurora Dim', light: false,
    swatch: { bg: '#111318', primary: '#6b78d8', accent: '#838fe6' } },
];

export const DEFAULT_THEME: ThemeName = 'aurora';

const KEY = 'primnox2.theme';

const NAMES = new Set(THEMES.map(t => t.name));

function isTheme(value: unknown): value is ThemeName {
  return typeof value === 'string' && NAMES.has(value as ThemeName);
}

/** What is stored, or the default. Never throws — private mode denies access
 *  to localStorage entirely, and a theme lookup must not take the app down.
 *  An old `'tactical'`/`'tactical-dim'` value from before this rename fails
 *  the check above and falls through to the new default — no migration
 *  needed. */
export function storedTheme(): ThemeName {
  try {
    const raw = localStorage.getItem(KEY);
    if (isTheme(raw)) return raw;
  } catch { /* private mode */ }
  return DEFAULT_THEME;
}

/** Apply and remember. `aurora` is :root's own palette, so it clears the
 *  attribute rather than setting `data-theme="aurora"` — same result, and it
 *  keeps the DOM honest about which theme is the default. */
export function applyTheme(name: ThemeName): void {
  const root = document.documentElement;
  if (name === DEFAULT_THEME) delete root.dataset.theme;
  else root.dataset.theme = name;
  try { localStorage.setItem(KEY, name); } catch { /* private mode */ }
}

/** Called from main.tsx before React mounts.
 *
 * Before first paint, not in an effect: an effect runs after the first render,
 * so the app would paint `aurora` and then repaint the real theme — a visible
 * flash of the wrong palette on every launch. */
export function initTheme(): ThemeName {
  const name = storedTheme();
  applyTheme(name);
  return name;
}
