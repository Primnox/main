/* Any colour someone picks has to leave the app readable (lib/ownColour.ts). */
import { beforeEach, describe, expect, it } from 'vitest';
import { act, render, screen } from '@testing-library/react';
import { hexToLch, lchToHex, ownRamp, wasMoved } from '../src/lib/ownColour';
import { getPalette, isPaletteName, ownPalette, PALETTES, setOwnColour } from '../src/lib/palettes';
import { primnoxTheme } from '../src/lib/fluent-theme';
import { usePalette } from '../src/lib/palette';
import { PrimnoxFluentProvider } from '../src/components/PrimnoxFluentProvider';

const lum = (hex: string) => {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
const contrast = (a: string, b: string) => {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};
/* All round the wheel, from grey to as strong as it gets, from black to white; and the awkward ones. */
const wheel: string[] = ['#000000', '#FFFFFF', '#808080', '#FFFF00', '#0000FF', '#00FF00', '#FF0000', '#00FFFF', '#FF00FF', '#330000', '#FFFFCC'];
for (let h = 0; h < 360; h += 12) for (const s of [0.25, 0.6, 1]) for (const l of [0.12, 0.35, 0.5, 0.65, 0.9]) {
  const f = (n: number) => {
    const k = (n + h / 30) % 12;
    return Math.round(255 * (l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1)))).toString(16).padStart(2, '0');
  };
  wheel.push(`#${f(0)}${f(8)}${f(4)}`.toUpperCase());
}

beforeEach(() => localStorage.clear());

describe('a colour of your own', () => {
  it('is readable whatever it is: text, buttons, the drop and the focus ring, in dark and light', () => {
    for (const hex of wheel) {
      setOwnColour(hex);
      const p = getPalette('own');
      const steps = Object.keys(p.ramp).map(Number).sort((a, b) => a - b).map((s) => lum(p.ramp[s as 10]));
      for (let i = 1; i < steps.length; i++) expect(steps[i], `${hex} step ${i}`).toBeGreaterThan(steps[i - 1]);
      for (const back of ['black', 'charcoal', 'tinted'] as const) {
        const t = primnoxTheme('own', 'dark', back);
        for (const on of [t.colorNeutralBackground3, t.colorNeutralBackground1, t.colorNeutralBackground4]) {
          expect(contrast(t.colorBrandForeground1, on), `${hex} text, ${back}`).toBeGreaterThanOrEqual(4.5);
          expect(contrast(t.colorBrandForegroundLink, on), `${hex} link, ${back}`).toBeGreaterThanOrEqual(4.5);
          expect(contrast(t.colorStrokeFocus2, on), `${hex} ring, ${back}`).toBeGreaterThanOrEqual(3);
        }
      }
      const light = primnoxTheme('own', 'light');
      expect(contrast(light.colorBrandForeground1, light.colorNeutralBackground1), `${hex} light text`).toBeGreaterThanOrEqual(4.5);
      expect(contrast(light.colorNeutralForegroundOnBrand, light.colorBrandBackground), `${hex} light button`).toBeGreaterThanOrEqual(4.5);
      expect(contrast(light.colorStrokeFocus2, light.colorNeutralBackground3), `${hex} light ring`).toBeGreaterThanOrEqual(3);
      for (const stop of p.drop) expect(contrast('#FFFFFF', stop), `${hex} drop`).toBeGreaterThanOrEqual(4.5);
    }
  });
  it('keeps the hue that was picked', () => {
    for (const hex of ['#4FB3BF', '#D94F8A', '#7BC043', '#F2A33A']) {
      const [, , h] = hexToLch(hex);
      for (const s of [90, 120, 150] as const) expect(Math.abs(Math.atan2(Math.sin(hexToLch(ownRamp(hex)[s])[2] - h), Math.cos(hexToLch(ownRamp(hex)[s])[2] - h))), `${hex} ${s}`).toBeLessThan(0.08);
    }
  });
  it('leaves one that already reads as it is, and says when it had to be moved', () => {
    const [L, C, H] = hexToLch(ownRamp('#4FB3BF')[120]);
    const same = lchToHex([L, C, H]);
    expect(Math.abs(hexToLch(ownRamp(same)[120])[0] - L)).toBeLessThan(0.01);
    expect(wasMoved(same)).toBe(false);
    expect(wasMoved('#330000')).toBe(true);
    expect(wasMoved('#FFFFCC')).toBe(true);
  });
  it('is not one of the nine, and nonsense never becomes a colour', () => {
    expect(PALETTES.some((p) => p.name === 'own')).toBe(false);
    expect(isPaletteName('own')).toBe(true);
    setOwnColour('#4FB3BF');
    for (const bad of ['red', '#12', 'url(x)', '#GGGGGG']) setOwnColour(bad);
    expect(ownPalette().picked).toBe('#4FB3BF');
  });
  it('is on at once, and there after a restart', () => {
    const Pick = () => {
      const { palette, own, setOwn } = usePalette();
      return <button type="button" onClick={() => setOwn('#d94f8a')}>{`${palette} ${own}`}</button>;
    };
    const { unmount } = render(<PrimnoxFluentProvider><Pick /></PrimnoxFluentProvider>);
    act(() => screen.getByRole('button').click());
    expect(screen.getByRole('button').textContent).toBe('own #D94F8A');
    expect(document.documentElement.style.getPropertyValue('--pnx-main').toUpperCase()).toBe(getPalette('own').ramp[120]);
    unmount();
    render(<PrimnoxFluentProvider><Pick /></PrimnoxFluentProvider>);
    expect(screen.getByRole('button').textContent).toBe('own #D94F8A');
  });
});
