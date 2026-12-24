/* Value assertions, not just "does it mount" — every other feature in the
   Fluent redesign epic depends on this file, so a typo'd hex here should fail
   a test, not wait to be noticed by someone eyeballing the smoke view. */
import { describe, expect, it } from 'vitest';
import { createDarkTheme, webDarkTheme, webLightTheme } from '@fluentui/react-components';
import { primnoxBrandRamp, primnoxTheme } from '../src/lib/fluent-theme';
import { DEFAULT_PALETTE } from '../src/lib/palettes';

const primnoxDarkTheme = primnoxTheme(DEFAULT_PALETTE, 'dark');
const primnoxLightTheme = primnoxTheme(DEFAULT_PALETTE, 'light');

const RAMP_STEPS = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160] as const;

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.replace('#', ''), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function rgbDistance(a: string, b: string): number {
  const [ar, ag, ab] = hexToRgb(a);
  const [br, bg, bb] = hexToRgb(b);
  return Math.sqrt((ar - br) ** 2 + (ag - bg) ** 2 + (ab - bb) ** 2);
}

function hue([r, g, b]: [number, number, number]): number {
  const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
  if (d === 0) return 0;
  let h: number;
  if (max === r) h = ((g - b) / d) % 6;
  else if (max === g) h = (b - r) / d + 2;
  else h = (r - g) / d + 4;
  h *= 60;
  return h < 0 ? h + 360 : h;
}

describe('primnoxBrandRamp', () => {
  it('has all 16 Fluent BrandVariants steps', () => {
    for (const step of RAMP_STEPS) {
      expect(primnoxBrandRamp[step], `ramp[${step}]`).toMatch(/^#[0-9A-Fa-f]{6}$/);
    }
  });

  it('was generated from (a color near) the brand mark seed #8B93E0', () => {
    // Which step lands closest to the seed isn't fixed by the algorithm — it
    // was step 100 for the old purple seed, step 90 here. Checking the
    // minimum distance across all 16 steps, not one fixed step, tests
    // "this ramp really traces back to this seed" without being brittle to
    // which specific step the tool happens to land it on.
    const distances = RAMP_STEPS.map((s) => rgbDistance(primnoxBrandRamp[s], '#8B93E0'));
    expect(Math.min(...distances)).toBeLessThan(15);
  });

  it('is monotonically lighter from step 10 to step 160', () => {
    const luminance = (hex: string) => {
      const [r, g, b] = hexToRgb(hex);
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    for (let i = 1; i < RAMP_STEPS.length; i++) {
      expect(
        luminance(primnoxBrandRamp[RAMP_STEPS[i]]),
        `step ${RAMP_STEPS[i]} vs ${RAMP_STEPS[i - 1]}`,
      ).toBeGreaterThan(luminance(primnoxBrandRamp[RAMP_STEPS[i - 1]]));
    }
  });

  it('holds one consistent hue across the ramp, not a gradient of different colors', () => {
    // A real perceptual ramp shifts lightness/saturation while keeping hue
    // essentially fixed — this is the same signature an independent reviewer
    // checked by hand for the previous (purple) ramp; asserting it here means
    // a future re-seed that accidentally drifts hue between steps fails loud.
    const hues = RAMP_STEPS.map((s) => hue(hexToRgb(primnoxBrandRamp[s])));
    const spread = Math.max(...hues) - Math.min(...hues);
    // A real ramp drifts a little at the algorithm's discretion (measured:
    // ~17° here) — the bug this guards against is a hue that swings into a
    // different color family entirely (blue drifting into green/purple),
    // which would show up as 50-100°+, not single digits.
    expect(spread).toBeLessThan(25);
  });
});

describe('primnoxDarkTheme', () => {
  /* The board's surfaces come FORWARD as they lighten: canvas is the darkest
     plane, then rail, then card, then raised. Fluent's stock dark theme
     inverts that (its canvas is lighter than its rail), which is what made
     the app read as grey-and-flat against the board. Asserting the ordering
     rather than the exact hexes keeps the intent testable while leaving the
     values free to be replaced by sampled ones later. */
  it('orders dark surfaces canvas < rail < card < raised', () => {
    const lum = (hex: string) => {
      const [r, g, b] = hexToRgb(hex);
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const canvas = lum(primnoxDarkTheme.colorNeutralBackground3);
    const rail = lum(primnoxDarkTheme.colorNeutralBackground2);
    const card = lum(primnoxDarkTheme.colorNeutralBackground1);
    const raised = lum(primnoxDarkTheme.colorNeutralBackground4);
    expect(canvas).toBeLessThan(rail);
    expect(rail).toBeLessThan(card);
    expect(card).toBeLessThan(raised);
  });

  it('is near-black, not Fluent\'s mid grey', () => {
    // Fluent's stock dark canvas is #292929; the board's is far darker. This
    // is the single difference most responsible for how the app reads.
    const [r, g, b] = hexToRgb(primnoxDarkTheme.colorNeutralBackground3);
    expect(Math.max(r, g, b)).toBeLessThan(0x20);
    expect(primnoxDarkTheme.colorNeutralBackground3).not.toBe(webDarkTheme.colorNeutralBackground3);
  });

  it('takes Fluent\'s own hover/pressed/selected steps from our surfaces, not stock\'s absolute greys', () => {
    // Stock dark's states are tuned for its #292929 card; left as they were, a
    // #17171C card hovered to #3D3D3D. Each state should sit the same distance
    // from our plane as stock's sits from its own.
    const stock = createDarkTheme(primnoxBrandRamp);
    for (const plane of ['colorNeutralBackground1', 'colorNeutralBackground2', 'colorNeutralBackground3', 'colorNeutralBackground4'] as const) {
      for (const state of ['Hover', 'Pressed', 'Selected'] as const) {
        const key = `${plane}${state}` as const;
        const ours = hexToRgb(primnoxDarkTheme[key]).map((v, i) => v - hexToRgb(primnoxDarkTheme[plane])[i]);
        // The canvas is pitch black, so a step darker than it stops at #000.
        const floor = hexToRgb(primnoxDarkTheme[plane]);
        const theirs = hexToRgb(stock[key]).map((v, i) => Math.max(v - hexToRgb(stock[plane])[i], -floor[i]) + 0);
        expect(ours, key).toEqual(theirs);
      }
    }
  });

  it('draws a disabled control above the card, not as a hole in it', () => {
    const lum = (hex: string) => {
      const [r, g, b] = hexToRgb(hex);
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    expect(lum(primnoxDarkTheme.colorNeutralBackgroundDisabled)).toBeGreaterThan(lum(primnoxDarkTheme.colorNeutralBackground1));
  });

  it('is set in DM Sans, with Segoe and an Indian face behind it', () => {
    expect(primnoxDarkTheme.fontFamilyBase.startsWith("'DM Sans'")).toBe(true);
    expect(primnoxDarkTheme.fontFamilyBase).toContain('Nirmala UI');
    expect(primnoxDarkTheme.fontFamilyBase).toContain('Segoe UI');
  });

  it('derives brand tokens from the ramp rather than Fluent stock blue', () => {
    // Fluent's stock brand blue is a specific, different blue (#0f6cbd) — a
    // regression back to `webDarkTheme`'s default would fail this even though
    // both are technically "blue".
    expect(rgbDistance(primnoxDarkTheme.colorBrandBackground, '#0f6cbd')).toBeGreaterThan(20);
  });
});

describe('primnoxLightTheme', () => {
  it('shares the same font stack as dark', () => {
    expect(primnoxLightTheme.fontFamilyBase).toBe(primnoxDarkTheme.fontFamilyBase);
  });

  it('leaves neutral tokens at Fluent\'s own light values', () => {
    expect(primnoxLightTheme.colorNeutralBackground1).toBe(webLightTheme.colorNeutralBackground1);
    expect(primnoxLightTheme.colorNeutralForeground1).toBe(webLightTheme.colorNeutralForeground1);
  });

  it('is genuinely light, not the dark palette under another name', () => {
    expect(primnoxLightTheme.colorNeutralBackground1).not.toBe(primnoxDarkTheme.colorNeutralBackground1);
  });
});
