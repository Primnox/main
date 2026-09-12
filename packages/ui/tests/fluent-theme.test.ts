/* Value assertions, not just "does it mount" — every other feature in the
   Fluent redesign epic depends on this file, so a typo'd hex here should fail
   a test, not wait to be noticed by someone eyeballing the smoke view. */
import { describe, expect, it } from 'vitest';
import { primnoxBrandRamp, primnoxDarkTheme, primnoxLightTheme } from '../src/lib/fluent-theme';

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

  it('was generated from (a color near) the board seed #3868e0', () => {
    // Which step lands closest to the seed isn't fixed by the algorithm — it
    // was step 100 for the old purple seed, step 90 here. Checking the
    // minimum distance across all 16 steps, not one fixed step, tests
    // "this ramp really traces back to this seed" without being brittle to
    // which specific step the tool happens to land it on.
    const distances = RAMP_STEPS.map((s) => rgbDistance(primnoxBrandRamp[s], '#3868e0'));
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
  it('overrides neutral tokens to the navy product-board palette', () => {
    expect(primnoxDarkTheme.colorNeutralBackground1).toBe('#111627'); // surface
    expect(primnoxDarkTheme.colorNeutralBackground2).toBe('#0d1119'); // rail
    expect(primnoxDarkTheme.colorNeutralBackground3).toBe('#0a0d16'); // bg
    expect(primnoxDarkTheme.colorNeutralBackground4).toBe('#161c30'); // surface-2
    expect(primnoxDarkTheme.colorNeutralForeground1).toBe('#eef0f5'); // text
    expect(primnoxDarkTheme.colorNeutralForeground2).toBe('#9aa1b5'); // text-2
    expect(primnoxDarkTheme.colorNeutralStroke1).toBe('#232a42'); // border
  });

  it('sets the self-hosted Inter font stack', () => {
    expect(primnoxDarkTheme.fontFamilyBase).toBe("'Inter', system-ui, -apple-system, Roboto, sans-serif");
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

  it('does not carry the dark theme neutral overrides', () => {
    // Requirements explicitly leave light on Fluent's own neutrals — this
    // guards against someone copy-pasting the dark overrides into light later.
    expect(primnoxLightTheme.colorNeutralBackground1).not.toBe(primnoxDarkTheme.colorNeutralBackground1);
  });
});
