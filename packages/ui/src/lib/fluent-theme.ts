/* Primnox's Fluent v9 theme.
 *
 * Re-seeded from the "complete product experience" board (2026-09-12) — a
 * 30-screen navy/blue design that replaced the earlier purple "Adaptive UI"
 * reference this file was originally built against. The ramp below still
 * comes from Microsoft's real Fluent Theme Designer, not hand-approximation,
 * but the SEED itself is a best-effort visual read of a pasted screenshot
 * (#3868e0), not a value pixel-sampled from a CSS/design-token source the way
 * #6b78d8 was. If an exact hex or Figma source shows up, re-run this and
 * replace the ramp — until then, treat the color as approximate, the
 * generation *process* as exact.
 *
 * createDarkTheme/createLightTheme derive every colorBrand and colorCompoundBrand
 * token from this ramp automatically — only the neutral background/foreground/
 * stroke tokens and the font family are overridden by hand below, to match the
 * board's near-black navy palette instead of Fluent's stock near-black neutrals.
 */
import { createDarkTheme, createLightTheme, type BrandVariants, type Theme } from '@fluentui/react-components';

export const primnoxBrandRamp: BrandVariants = {
  10: '#020205',
  20: '#141625',
  30: '#1C2342',
  40: '#232E5B',
  50: '#283975',
  60: '#2D4590',
  70: '#3151AC',
  80: '#355EC9',
  90: '#3F6BE1',
  100: '#5C79E5',
  110: '#7387E8',
  120: '#8896EC',
  130: '#9BA5EF',
  140: '#AEB4F2',
  150: '#C0C4F5',
  160: '#D2D4F8',
};

// Neutral tiers are a visual read of the board's flatter panels (settings,
// chat, sidebar screens) — approximate for the same reason the ramp seed is.
// Same darkest-to-lightest ordering as before: bg < rail < surface < surface-2.
const neutralOverrides = {
  colorNeutralBackground1: '#111627', // default component/card surface → surface
  colorNeutralBackground2: '#0d1119', // → rail
  colorNeutralBackground3: '#0a0d16', // page canvas → bg
  colorNeutralBackground4: '#161c30', // further-elevated surface → surface-2
  colorNeutralForeground1: '#eef0f5', // primary text
  colorNeutralForeground2: '#9aa1b5', // secondary text
  // Same ~3:1 caution as before (see git history) — estimated, not measured
  // against this exact value yet; re-check contrast once the real hex lands.
  colorNeutralForeground3: '#5f6579',
  colorNeutralStroke1: '#232a42',
  colorNeutralStroke2: '#232a42',
  fontFamilyBase: "'Inter', system-ui, -apple-system, Roboto, sans-serif",
} as const satisfies Partial<Theme>;

export const primnoxDarkTheme: Theme = {
  ...createDarkTheme(primnoxBrandRamp),
  ...neutralOverrides,
};

// Light counterpart exists for completeness (Requirements: must-have) — not
// the default, not wired to any toggle yet. Only the brand ramp and font are
// shared with dark; neutrals are left at Fluent's own light-theme defaults
// since the board has no light-mode palette to derive from.
export const primnoxLightTheme: Theme = {
  ...createLightTheme(primnoxBrandRamp),
  fontFamilyBase: neutralOverrides.fontFamilyBase,
};
