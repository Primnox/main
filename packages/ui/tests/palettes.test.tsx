import { describe, expect, it, beforeEach } from 'vitest';
import { act, render, screen } from '@testing-library/react';
import { PALETTES, getPalette, isPaletteName } from '../src/lib/palettes';
import { primnoxTheme } from '../src/lib/fluent-theme';
import { usePalette } from '../src/lib/palette';
import { PrimnoxFluentProvider } from '../src/components/PrimnoxFluentProvider';

/* The palettes are a contrast promise as much as a colour choice: every one
 * of them has to keep brand text and the drop button's white label at WCAG AA
 * (4.5:1), in both modes. These fail if a palette or ramp edit breaks that. */

const lum = (hex: string) => {
  const c = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
const contrast = (a: string, b: string) => {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};

describe('palettes', () => {
  it('has the nine palettes, Lavender first', () => {
    expect(PALETTES.map((p) => p.name)).toEqual(['lavender', 'dusk', 'mercury', 'deepsea', 'candlelight', 'rose', 'forest', 'ocean', 'violet']);
    expect(isPaletteName('dusk')).toBe(true);
    expect(isPaletteName('tactical')).toBe(false);
  });

  it('puts each palette’s three colours on steps 90, 120 and 150', () => {
    const want: Record<string, [string, string, string]> = {
      lavender: ['#676CA3', '#8E95E1', '#C2C4EF'],
      dusk: ['#7A4650', '#D9826C', '#F0B49A'],
      mercury: ['#4A4D55', '#A9ACB4', '#E4E2DC'],
      deepsea: ['#145A63', '#3FB8AE', '#A8EDE4'],
      candlelight: ['#7A4A1E', '#E0A85C', '#F6D9A8'],
      rose: ['#7A3B5A', '#E07FAF', '#F5BCD6'],
      forest: ['#2F5E3A', '#6CC183', '#B7E9C2'],
      ocean: ['#1F4C7A', '#5EA2EB', '#B5D7F8'],
      violet: ['#5B3E8F', '#B08AF0', '#DCCBFA'],
    };
    for (const p of PALETTES) {
      expect([p.ramp[90], p.ramp[120], p.ramp[150]]).toEqual(want[p.name]);
      expect([p.deep, p.main, p.light]).toEqual(want[p.name]);
    }
  });

  it('keeps every ramp getting lighter step by step', () => {
    for (const p of PALETTES) {
      const steps = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160] as const;
      const l = steps.map((s) => lum(p.ramp[s]));
      for (let i = 1; i < l.length; i++) expect(l[i], `${p.name} step ${steps[i]}`).toBeGreaterThan(l[i - 1]);
    }
  });

  /* The keyboard focus ring was Fluent's stock white (dark) or black (light),
   * the one outline in the app that ignored the palette. It takes the palette's
   * light tone in dark mode and its brand-text step in light mode, and must
   * stay at least 3:1 (WCAG 1.4.11) on every surface it can sit on. */
  it('tints the focus ring with the palette and keeps it visible', () => {
    for (const p of PALETTES) {
      const dark = primnoxTheme(p.name, 'dark');
      expect(dark.colorStrokeFocus2).toBe(p.ramp[150]);
      for (const surface of [dark.colorNeutralBackground3, dark.colorNeutralBackground1, dark.colorNeutralBackground4]) {
        expect(contrast(dark.colorStrokeFocus2, surface), `${p.name} dark on ${surface}`).toBeGreaterThanOrEqual(3);
      }
      const light = primnoxTheme(p.name, 'light');
      expect(light.colorStrokeFocus2).toBe(p.ramp[80]);
      for (const surface of [light.colorNeutralBackground1, light.colorNeutralBackground2, light.colorNeutralBackground3]) {
        expect(contrast(light.colorStrokeFocus2, surface), `${p.name} light on ${surface}`).toBeGreaterThanOrEqual(3);
      }
    }
  });

  it('keeps dark-mode brand text at AA on every surface', () => {
    for (const p of PALETTES) {
      const t = primnoxTheme(p.name, 'dark');
      for (const surface of [t.colorNeutralBackground3, t.colorNeutralBackground1, t.colorNeutralBackground4]) {
        expect(contrast(t.colorBrandForeground1, surface), `${p.name} on ${surface}`).toBeGreaterThanOrEqual(4.5);
        expect(contrast(t.colorBrandForegroundLink, surface), `${p.name} link on ${surface}`).toBeGreaterThanOrEqual(4.5);
      }
    }
  });

  it('keeps light-mode brand text and button labels at AA', () => {
    for (const p of PALETTES) {
      const t = primnoxTheme(p.name, 'light');
      expect(contrast(t.colorBrandForeground1, t.colorNeutralBackground1), p.name).toBeGreaterThanOrEqual(4.5);
      expect(contrast(t.colorNeutralForegroundOnBrand, t.colorBrandBackground), p.name).toBeGreaterThanOrEqual(4.5);
    }
  });

  it('keeps the drop button’s white label at AA across its whole gradient', () => {
    for (const p of PALETTES) {
      for (const stop of p.drop) expect(contrast('#FFFFFF', stop), `${p.name} ${stop}`).toBeGreaterThanOrEqual(4.5);
    }
  });

  it('leaves Lavender exactly as the Fluent Theme Designer made it', () => {
    expect(getPalette('lavender').ramp[100]).toBe('#737AB8');
    expect(getPalette('lavender').ramp[160]).toBe('#D3D3F4');
  });
});

function Picker() {
  const { palette, setPalette } = usePalette();
  return (
    <button type="button" onClick={() => setPalette('deepsea')}>
      {palette}
    </button>
  );
}

describe('palette choice', () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.documentElement.removeAttribute('style');
  });

  it('starts on Lavender and puts its colours on the page for the loaders', () => {
    render(
      <PrimnoxFluentProvider>
        <Picker />
      </PrimnoxFluentProvider>,
    );
    expect(screen.getByRole('button').textContent).toBe('lavender');
    const root = document.documentElement.style;
    expect(root.getPropertyValue('--pnx-main')).toBe('#8E95E1');
    expect(root.getPropertyValue('--pnx-light')).toBe('#C2C4EF');
    expect(root.getPropertyValue('--pnx-mark')).toBe('#8E95E1');
  });

  it('switches every colour and remembers the choice', () => {
    const { unmount } = render(
      <PrimnoxFluentProvider>
        <Picker />
      </PrimnoxFluentProvider>,
    );
    act(() => screen.getByRole('button').click());
    expect(screen.getByRole('button').textContent).toBe('deepsea');
    expect(document.documentElement.style.getPropertyValue('--pnx-main')).toBe('#3FB8AE');
    expect(document.documentElement.dataset.pnxPalette).toBe('deepsea');
    expect(window.localStorage.getItem('primnox.palette')).toBe('deepsea');
    unmount();

    render(
      <PrimnoxFluentProvider>
        <Picker />
      </PrimnoxFluentProvider>,
    );
    expect(screen.getByRole('button').textContent).toBe('deepsea');
  });

  it('ignores a stored value that is not a palette', () => {
    window.localStorage.setItem('primnox.palette', 'tactical');
    render(
      <PrimnoxFluentProvider>
        <Picker />
      </PrimnoxFluentProvider>,
    );
    expect(screen.getByRole('button').textContent).toBe('lavender');
  });
});
