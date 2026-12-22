/* Primnox's Fluent v9 theme.
 *
 * Fluent components, Primnox's palette. Those are not in tension: theming via
 * createDarkTheme plus a small set of token overrides is Fluent's supported
 * customisation path, and it is how a Fluent app looks like its own product
 * rather than like Office.
 *
 * An earlier revision of this file went the other way and stripped every
 * override to "get real Fluent". That was an over-correction — the app did not
 * look like Fluent at the time for two unrelated reasons (@fluentui was not
 * installed in the main checkout at all, and the shell was hand-rolled divs
 * rather than NavDrawer/DataGrid/List). Both are fixed; repainting the
 * surfaces was never what was wrong, so the palette comes back.
 *
 * BRAND RAMP — one per palette, in lib/palettes.ts. Lavender's is the ramp
 * Microsoft's real Fluent Theme Designer made from #8B93E0, the periwinkle in
 * the Primnox mark; the other four keep the Designer's curve and land on their
 * own three colours (see that file). Pick a palette with usePalette(); every
 * theme below is built from whichever ramp is chosen.
 */
import { createDarkTheme, createLightTheme, type BrandVariants, type Theme } from '@fluentui/react-components';
import { DEFAULT_PALETTE, getPalette, isPaletteName, type PaletteName } from './palettes';
import { DEFAULT_BACKDROP, type Backdrop } from './backdrop';
import { daylight, daylightStep } from './daylight';

/* Lavender's ramp, kept under its old name for the prototype gallery. */
export const primnoxBrandRamp: BrandVariants = getPalette(DEFAULT_PALETTE).ramp;

/* Fluent's stock dark neutrals are a mid grey (#292929 canvas) and they make
 * the content area LIGHTER than the rail — the product board is the opposite:
 * near-black throughout, with surfaces lifting slightly as they come forward.
 * These re-establish that ordering: canvas < rail < card < raised.
 *
 * Approximate, and knowingly so: read from the board's screenshots rather than
 * sampled from a design-token source. The ordering is the load-bearing part;
 * swap in exact values if they ever land.
 *
 * Pitch black. The canvas is #000000 and every plane above it is a pure
 * neutral grey with no blue in it: an earlier set (#0B0B0D, #17171C...) carried
 * a few points more blue than red and green, and next to the Lavender accent
 * the whole app read as navy rather than black. The steps are still spaced so
 * the planes read as layers on black, not as one flat sheet.
 */
type Neutrals = Record<
  | 'colorNeutralBackground1' | 'colorNeutralBackground2' | 'colorNeutralBackground3' | 'colorNeutralBackground4'
  | 'colorNeutralForeground1' | 'colorNeutralForeground2' | 'colorNeutralForeground3'
  | 'colorNeutralStroke1' | 'colorNeutralStroke2',
  string
>;

const TEXT = {
  colorNeutralForeground1: '#F5F5F5', // primary text
  colorNeutralForeground2: '#C8C8C8', // secondary text
  colorNeutralForeground3: '#8C8C8C', // tertiary: captions, hints
} as const;

const darkNeutrals: Neutrals = {
  colorNeutralBackground3: '#000000', // app canvas: pitch black
  colorNeutralBackground2: '#111111', // side panels
  colorNeutralBackground1: '#181818', // cards, composer: the desk's dark tile
  colorNeutralBackground4: '#232323', // raised / hovered surface
  ...TEXT,
  /* Deliberately low contrast. Separation should come from the surface steps
     above, not from drawing lines between them. */
  colorNeutralStroke1: '#262626',
  colorNeutralStroke2: '#1C1C1C',
};

/* Charcoal: the same neutral ladder lifted a few steps off black. */
const charcoalNeutrals: Neutrals = {
  colorNeutralBackground3: '#141414',
  colorNeutralBackground2: '#1A1A1A',
  colorNeutralBackground1: '#202020',
  colorNeutralBackground4: '#282828',
  ...TEXT,
  colorNeutralStroke1: '#333333',
  colorNeutralStroke2: '#2A2A2A',
};

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const hex = (c: number[]) => `#${c.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('')}`.toUpperCase();
const mix = (a: string, b: string, t: number) => {
  const [x, y] = [rgb(a), rgb(b)];
  return hex(x.map((v, i) => v + (y[i] - v) * t));
};

/* Tinted: each black plane takes some of the palette's dark steps, so the
 * ground carries the palette's hue (Lavender: midnight blue; Dusk: plum).
 * Text stays neutral, so it reads the same on every palette. */
const tintedNeutrals = (r: BrandVariants): Neutrals => ({
  colorNeutralBackground3: mix(darkNeutrals.colorNeutralBackground3, r[40], 0.3),
  colorNeutralBackground2: mix(darkNeutrals.colorNeutralBackground2, r[40], 0.38),
  colorNeutralBackground1: mix(darkNeutrals.colorNeutralBackground1, r[40], 0.42),
  colorNeutralBackground4: mix(darkNeutrals.colorNeutralBackground4, r[50], 0.42),
  ...TEXT,
  colorNeutralStroke1: mix(darkNeutrals.colorNeutralStroke1, r[60], 0.35),
  colorNeutralStroke2: mix(darkNeutrals.colorNeutralStroke2, r[50], 0.35),
});

/* Follows the day: between black and charcoal by how light it is, with a little of the light's
 * colour in each plane. At night it is the black one exactly. */
const dayNeutrals = (step: number): Neutrals => {
  const { lift, tint, amount } = daylight(step);
  const out = { ...TEXT } as Neutrals;
  for (const k of Object.keys(darkNeutrals) as (keyof Neutrals)[]) {
    if (!(k in TEXT)) out[k] = mix(mix(darkNeutrals[k], charcoalNeutrals[k], lift), hex([...tint]), amount);
  }
  return out;
};

const neutralsFor = (backdrop: Backdrop, r: BrandVariants, step: number): Neutrals =>
  backdrop === 'day' ? dayNeutrals(step) : backdrop === 'charcoal' ? charcoalNeutrals : backdrop === 'tinted' ? tintedNeutrals(r) : darkNeutrals;

/* Only the neutral steps are read from this: they do not depend on the ramp. */
const stockDark = createDarkTheme(primnoxBrandRamp);

/* The step stock Fluent takes from `base` to `state`, taken from our surface instead. */
const sameStep = (ours: string, base: string, state: string) => {
  const [o, b, s] = [rgb(ours), rgb(base), rgb(state)];
  return hex(o.map((v, i) => v + s[i] - b[i]));
};

/* Hover, pressed and selected for the surfaces above, and the disabled fill.
 *
 * Overriding the surfaces alone left these at Fluent's stock values, which are
 * tuned for its #292929 canvas: a card hovered from #17171C straight to
 * #3D3D3D, a jump nearly twice Fluent's own, and every hover in the app
 * flashed grey. Each is now Fluent's own step (hover +20, pressed -10,
 * selected +15 and so on, read from createDarkTheme) applied to our plane, so
 * the states keep Fluent's proportions and our tint. Subtle states are
 * stock's steps from the card surface, as in stock.
 *
 * The disabled fill is the one deviation. Stock puts it 21 below the card,
 * a recessed plate on mid grey; on these near-black planes that is a hole, and
 * the disabled Sign in button read as a missing control. It is the raised
 * plate instead, with stock's disabled text and stroke on it. */
const PLANES = ['colorNeutralBackground1', 'colorNeutralBackground2', 'colorNeutralBackground3', 'colorNeutralBackground4'] as const;
const STATES = ['Hover', 'Pressed', 'Selected'] as const;
const darkInteraction = (n: Neutrals): Partial<Theme> => ({
  ...Object.fromEntries(
    PLANES.flatMap((plane) =>
      STATES.map((st) => [`${plane}${st}`, sameStep(n[plane], stockDark[plane], stockDark[`${plane}${st}`])]),
    ),
  ),
  ...Object.fromEntries(
    STATES.map((st) => [
      `colorSubtleBackground${st}`,
      sameStep(n.colorNeutralBackground1, stockDark.colorNeutralBackground1, stockDark[`colorSubtleBackground${st}`]),
    ]),
  ),
  colorNeutralBackgroundDisabled: n.colorNeutralBackground4,
});

/* Brand text in dark mode sits on step 120, the palette's main colour.
 *
 * Stock Fluent puts colorBrandForeground1 and links on step 100. With the
 * Designer's Lavender that was 4.43:1 on a card, just under AA's 4.5, and on
 * the generated palettes step 100 falls to about 3.2:1 on a raised surface.
 * Step 120 is at least 5.88:1 on every surface in every palette. Each
 * state keeps stock's distance between steps: hover is one lighter (130),
 * pressed one darker (110). Strokes and fills stay on stock's steps: they are
 * graphics, held to 3:1, and step 100 clears that everywhere. */
const darkBrandText = (r: BrandVariants): Partial<Theme> => ({
  colorBrandForeground1: r[120],
  colorBrandForeground2: r[130],
  colorBrandForegroundLink: r[120],
  colorBrandForegroundLinkHover: r[130],
  colorBrandForegroundLinkPressed: r[110],
  colorBrandForegroundLinkSelected: r[120],
  colorCompoundBrandForeground1: r[120],
  colorCompoundBrandForeground1Hover: r[130],
  colorCompoundBrandForeground1Pressed: r[110],
  colorNeutralForeground2BrandHover: r[120],
  colorNeutralForeground2BrandPressed: r[110],
  colorNeutralForeground2BrandSelected: r[120],
  colorNeutralForeground3BrandHover: r[120],
  colorNeutralForeground3BrandPressed: r[110],
  colorNeutralForeground3BrandSelected: r[120],
});

/* The keyboard focus ring follows the palette like everything else that
 * signals state. Stock Fluent drew it white in dark mode and black in light:
 * correct, but the one outline in the app that ignored the brand. Dark uses
 * the light tone (150), light uses the brand-text step (80); both clear 3:1 on
 * every surface (tests/palettes.test.tsx). */
const focusRing = (r: BrandVariants, mode: 'light' | 'dark'): Partial<Theme> => ({
  colorStrokeFocus2: mode === 'dark' ? r[150] : r[80],
});

/* Status messages (warning, error, success) on the dark planes. Fluent pairs a
 * dark fill with a fully saturated border, which on a black canvas reads as a
 * shout: a bright orange frame round one line of text. Here the fill is a low
 * tint and the border a mid tone of the same hue; the icon and the text keep
 * Fluent's colours, so what kind of message it is still reads at a glance.
 * Contrast of the text on each fill stays above 4.5:1. */
const darkStatus: Partial<Theme> = {
  colorStatusWarningBackground1: '#24160A',
  colorStatusWarningBorder1: '#6B4220',
  colorStatusDangerBackground1: '#240C0E',
  colorStatusDangerBorder1: '#6E2329',
  colorStatusSuccessBackground1: '#0B1F10',
  colorStatusSuccessBorder1: '#2A5A34',
};

/* No text under 11px. Fluent's smallest step is 10px, which on a 1x screen
   blurs into a smudge (calendar chips, file paths, counts, group labels all
   used it). Raised one pixel, it stays the smallest size and stays sharp. */
const READABLE: Partial<Theme> = { fontSizeBase100: '11px', lineHeightBase100: '16px' };

/* One family of corners: 8 for controls, 12 for cards, 16 for large surfaces.
   Stock Fluent's 4 and 6 sat beside our own 10, 14, 16 and 18. */
const SHAPE: Partial<Theme> = {
  borderRadiusSmall: '4px',
  borderRadiusMedium: '8px',
  borderRadiusLarge: '12px',
  borderRadiusXLarge: '16px',
};

/* The button you came for is the lightest thing on a dark page, with ink on it: beside tiles of solid
 * colour a brand-coloured button was one more tile. What is switched on is the palette's main colour. */
const darkPrimary = (r: BrandVariants): Partial<Theme> => ({
  colorBrandBackground: '#F4F4F7',
  colorBrandBackgroundHover: '#FFFFFF',
  colorBrandBackgroundPressed: '#D6D6DE',
  colorBrandBackgroundSelected: '#FFFFFF',
  colorNeutralForegroundOnBrand: '#0C0C14',
  colorCompoundBrandBackground: r[120],
  colorCompoundBrandBackgroundHover: r[130],
  colorCompoundBrandBackgroundPressed: r[110],
});

/* And the darkest thing on a light one. Switches keep the palette's colour, which Fluent sets apart. */
const LIGHT_PRIMARY: Partial<Theme> = {
  colorBrandBackground: '#0C0C14',
  colorBrandBackgroundHover: '#2A2A38',
  colorBrandBackgroundPressed: '#000000',
  colorBrandBackgroundSelected: '#2A2A38',
};

/* DM Sans (frontend/src/styles/type.css): bold and close-set at large sizes, plain at small
   ones. It has no Indian letters, so Windows' Nirmala UI takes those before the generic font. */
const TYPE: Partial<Theme> = {
  fontFamilyBase: "'DM Sans', 'Segoe UI Variable Text', 'Segoe UI', 'Nirmala UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif",
};

export function createPrimnoxDarkTheme(name: PaletteName = DEFAULT_PALETTE, backdrop: Backdrop = DEFAULT_BACKDROP, step = daylightStep()): Theme {
  const { ramp } = getPalette(name);
  const n = neutralsFor(backdrop, ramp, step);
  return { ...createDarkTheme(ramp), ...n, ...darkInteraction(n), ...darkStatus, ...darkBrandText(ramp), ...darkPrimary(ramp), ...focusRing(ramp, 'dark'), ...READABLE, ...SHAPE, ...TYPE };
}

// Light stays on Fluent's own neutrals: the board has no light-mode palette to
// derive from, and inventing one would be guessing rather than matching. Brand
// text there is on step 80, at least 8.7:1 on white in every palette.
export function createPrimnoxLightTheme(name: PaletteName = DEFAULT_PALETTE): Theme {
  const { ramp } = getPalette(name);
  return { ...createLightTheme(ramp), ...LIGHT_PRIMARY, ...focusRing(ramp, 'light'), ...READABLE, ...SHAPE, ...TYPE };
}

/* Built once each, on first use: switching palette or background swaps
   between these, it does not rebuild. The background only changes dark. */
const built = new Map<string, Theme>();
let ownBuilt = '';

/** `step`: the time of day (lib/daylight.ts), for the background that follows it. */
export function primnoxTheme(name: PaletteName, mode: 'light' | 'dark', backdrop: Backdrop = DEFAULT_BACKDROP, step = daylightStep()): Theme {
  const palette = isPaletteName(name) ? name : DEFAULT_PALETTE;
  // Your own colour can be any of millions, and is dragged through many while it is chosen.
  if (palette === 'own') {
    const { main } = getPalette('own');
    if (main !== ownBuilt) for (const k of [...built.keys()]) if (k.startsWith('own/')) built.delete(k);
    ownBuilt = main;
  }
  const key = mode === 'dark' ? `${palette}/dark/${backdrop}${backdrop === 'day' ? `/${step}` : ''}` : `${palette}/light`;
  let theme = built.get(key);
  if (!theme) {
    theme = mode === 'dark' ? createPrimnoxDarkTheme(palette, backdrop, step) : createPrimnoxLightTheme(palette);
    built.set(key, theme);
  }
  return theme;
}

export const primnoxDarkTheme: Theme = primnoxTheme(DEFAULT_PALETTE, 'dark');
export const primnoxLightTheme: Theme = primnoxTheme(DEFAULT_PALETTE, 'light');
