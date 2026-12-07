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
import { DEFAULT_PALETTE, PALETTES, getPalette, type PaletteName } from './palettes';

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
const darkNeutrals = {
  colorNeutralBackground3: '#000000', // app canvas: pitch black
  colorNeutralBackground2: '#0B0B0B', // rail, side panels (pressed lands on #000)
  colorNeutralBackground1: '#121212', // cards, composer, default surface
  colorNeutralBackground4: '#1A1A1A', // raised / hovered surface
  colorNeutralForeground1: '#F5F5F5', // primary text
  colorNeutralForeground2: '#C8C8C8', // secondary text
  colorNeutralForeground3: '#8C8C8C', // tertiary: captions, hints
  /* Deliberately low contrast. Separation should come from the surface steps
     above, not from drawing lines between them. */
  colorNeutralStroke1: '#262626',
  colorNeutralStroke2: '#1C1C1C',
} as const satisfies Partial<Theme>;

/* Only the neutral steps are read from this: they do not depend on the ramp. */
const stockDark = createDarkTheme(primnoxBrandRamp);

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const hex = (c: number[]) => `#${c.map((v) => Math.max(0, Math.min(255, v)).toString(16).padStart(2, '0')).join('')}`;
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
const darkInteraction = {
  ...Object.fromEntries(
    PLANES.flatMap((plane) =>
      STATES.map((st) => [`${plane}${st}`, sameStep(darkNeutrals[plane], stockDark[plane], stockDark[`${plane}${st}`])]),
    ),
  ),
  ...Object.fromEntries(
    STATES.map((st) => [
      `colorSubtleBackground${st}`,
      sameStep(darkNeutrals.colorNeutralBackground1, stockDark.colorNeutralBackground1, stockDark[`colorSubtleBackground${st}`]),
    ]),
  ),
  colorNeutralBackgroundDisabled: darkNeutrals.colorNeutralBackground4,
} as Partial<Theme>;

/* Brand text in dark mode sits on step 120, the palette's main colour.
 *
 * Stock Fluent puts colorBrandForeground1 and links on step 100. With the
 * Designer's Lavender that was 4.43:1 on a card, just under AA's 4.5, and on
 * the generated palettes step 100 falls to about 3.2:1 on a raised surface.
 * Step 120 is at least 5.88:1 on every surface in all five palettes. Each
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

export function createPrimnoxDarkTheme(name: PaletteName = DEFAULT_PALETTE): Theme {
  const { ramp } = getPalette(name);
  return { ...createDarkTheme(ramp), ...darkNeutrals, ...darkInteraction, ...darkBrandText(ramp), ...focusRing(ramp, 'dark') };
}

// Light stays on Fluent's own neutrals: the board has no light-mode palette to
// derive from, and inventing one would be guessing rather than matching. Brand
// text there is on step 80, at least 8.7:1 on white in every palette.
export function createPrimnoxLightTheme(name: PaletteName = DEFAULT_PALETTE): Theme {
  const { ramp } = getPalette(name);
  return { ...createLightTheme(ramp), ...focusRing(ramp, 'light') };
}

/* Built once each: switching palette swaps between these, it does not rebuild. */
const built = Object.fromEntries(
  PALETTES.map((p) => [p.name, { dark: createPrimnoxDarkTheme(p.name), light: createPrimnoxLightTheme(p.name) }]),
) as Record<PaletteName, { dark: Theme; light: Theme }>;

export function primnoxTheme(name: PaletteName, mode: 'light' | 'dark'): Theme {
  return (built[name] ?? built[DEFAULT_PALETTE])[mode];
}

export const primnoxDarkTheme: Theme = primnoxTheme(DEFAULT_PALETTE, 'dark');
export const primnoxLightTheme: Theme = primnoxTheme(DEFAULT_PALETTE, 'light');
