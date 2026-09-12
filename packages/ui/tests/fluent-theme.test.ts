/* Value assertions, not just "does it mount" — every other feature in the
   Fluent redesign epic depends on this file, so a typo'd hex here should fail
   a test, not wait to be noticed by someone eyeballing the smoke view. */
import { describe, expect, it } from 'vitest';
import { primnoxBrandRamp, primnoxDarkTheme, primnoxLightTheme } from '../src/lib/fluent-theme';

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.replace('#', ''), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function rgbDistance(a: string, b: string): number {
  const [ar, ag, ab] = hexToRgb(a);
  const [br, bg, bb] = hexToRgb(b);
  return Math.sqrt((ar - br) ** 2 + (ag - bg) ** 2 + (ab - bb) ** 2);
}

describe('primnoxBrandRamp', () => {
  it('has all 16 Fluent BrandVariants steps', () => {
    const steps = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160] as const;
    for (const step of steps) {
      expect(primnoxBrandRamp[step], `ramp[${step}]`).toMatch(/^#[0-9A-Fa-f]{6}$/);
    }
  });

  it('step 100 lands close to the reference seed #6b78d8', () => {
    // "Close" not "equal": the Theme Designer's algorithm doesn't guarantee an
    // exact round-trip at step 100, only that it's the nearest step to the
    // seed. A generous-but-meaningful bound catches "ramp regenerated from
    // the wrong seed" without being brittle to the tool's own rounding.
    expect(rgbDistance(primnoxBrandRamp[100], '#6b78d8')).toBeLessThan(20);
  });

  it('is monotonically lighter from step 10 to step 160', () => {
    const luminance = (hex: string) => {
      const [r, g, b] = hexToRgb(hex);
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const steps = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160] as const;
    for (let i = 1; i < steps.length; i++) {
      expect(luminance(primnoxBrandRamp[steps[i]]), `step ${steps[i]} vs ${steps[i - 1]}`).toBeGreaterThan(
        luminance(primnoxBrandRamp[steps[i - 1]]),
      );
    }
  });
});

describe('primnoxDarkTheme', () => {
  it('overrides neutral tokens to the Adaptive UI reference palette', () => {
    expect(primnoxDarkTheme.colorNeutralBackground1).toBe('#12151b'); // --surface
    expect(primnoxDarkTheme.colorNeutralBackground2).toBe('#0e1015'); // --rail
    expect(primnoxDarkTheme.colorNeutralBackground3).toBe('#0a0b0e'); // --bg
    expect(primnoxDarkTheme.colorNeutralBackground4).toBe('#171b22'); // --surface-2
    expect(primnoxDarkTheme.colorNeutralForeground1).toBe('#e9eaed'); // --text
    expect(primnoxDarkTheme.colorNeutralForeground2).toBe('#979ca5'); // --text-2
    expect(primnoxDarkTheme.colorNeutralStroke1).toBe('#242932'); // --border
  });

  it('sets the self-hosted Inter font stack', () => {
    expect(primnoxDarkTheme.fontFamilyBase).toBe("'Inter', system-ui, -apple-system, Roboto, sans-serif");
  });

  it('derives brand tokens from the ramp rather than Fluent stock blue', () => {
    // Fluent's stock brand ramp never lands in this hue neighborhood — a
    // regression back to `webDarkTheme`'s default would fail this.
    expect(rgbDistance(primnoxDarkTheme.colorBrandBackground, '#0f6cbd')).toBeGreaterThan(50);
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
