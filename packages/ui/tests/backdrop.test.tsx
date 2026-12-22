import { describe, expect, it, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { BACKDROPS, daySteps, daylightStep, PALETTES, PrimnoxFluentProvider, primnoxTheme, useBackdrop } from '../src';

const lum = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a: string, b: string) => {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};

describe('background', () => {
  it('pitch black is the default and its canvas is #000', () => {
    expect(primnoxTheme('lavender', 'dark').colorNeutralBackground3).toBe('#000000');
  });

  it('keeps every surface in order, canvas < rail < card < raised, on every background and palette', () => {
    for (const { name } of BACKDROPS) {
      for (const p of PALETTES) {
        const t = primnoxTheme(p.name, 'dark', name);
        const steps = [t.colorNeutralBackground3, t.colorNeutralBackground2, t.colorNeutralBackground1, t.colorNeutralBackground4].map(lum);
        for (let i = 1; i < steps.length; i++) expect(steps[i], `${name}/${p.name}`).toBeGreaterThan(steps[i - 1]);
      }
    }
  });

  it('keeps text and brand text readable on a card everywhere (AA)', () => {
    for (const { name } of BACKDROPS) {
      for (const p of PALETTES) {
        const t = primnoxTheme(p.name, 'dark', name);
        expect(contrast(t.colorNeutralForeground1, t.colorNeutralBackground4), `${name}/${p.name}`).toBeGreaterThan(7);
        expect(contrast(t.colorBrandForeground1, t.colorNeutralBackground4), `${name}/${p.name}`).toBeGreaterThan(4.5);
      }
    }
  });

  it('tinted takes the palette’s hue; black and charcoal stay neutral grey', () => {
    const grey = (hex: string) => new Set([1, 3, 5].map((i) => hex.slice(i, i + 2).toUpperCase())).size === 1;
    expect(grey(primnoxTheme('dusk', 'dark', 'black').colorNeutralBackground1)).toBe(true);
    expect(grey(primnoxTheme('dusk', 'dark', 'charcoal').colorNeutralBackground1)).toBe(true);
    expect(primnoxTheme('dusk', 'dark', 'tinted').colorNeutralBackground1).not.toBe(primnoxTheme('ocean', 'dark', 'tinted').colorNeutralBackground1);
  });

  it('follows the day: readable and in order at every quarter of an hour, on every palette', () => {
    for (const p of PALETTES) {
      for (let step = 0; step < daySteps; step++) {
        const t = primnoxTheme(p.name, 'dark', 'day', step);
        const planes = [t.colorNeutralBackground3, t.colorNeutralBackground2, t.colorNeutralBackground1, t.colorNeutralBackground4];
        for (let i = 1; i < planes.length; i++) expect(lum(planes[i]), `${p.name} ${step}`).toBeGreaterThan(lum(planes[i - 1]));
        expect(contrast(t.colorNeutralForeground1, planes[3]), `${p.name} ${step}`).toBeGreaterThan(7);
        expect(contrast(t.colorBrandForeground1, planes[3]), `${p.name} ${step}`).toBeGreaterThan(4.5);
        // Captions sit on the canvas and on cards.
        expect(contrast(t.colorNeutralForeground3, planes[2]), `${p.name} ${step}`).toBeGreaterThan(4.5);
      }
    }
  });
  it('is the black ground exactly at night, cool in the morning and warm by evening', () => {
    const at = (h: number, m = 0) => primnoxTheme('lavender', 'dark', 'day', daylightStep(new Date(2026, 11, 22, h, m))).colorNeutralBackground1;
    const [r, , b] = [0, 1, 2];
    const parts = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
    for (const h of [22, 23, 0, 2, 4]) expect(at(h)).toBe(primnoxTheme('lavender', 'dark', 'black').colorNeutralBackground1);
    expect(parts(at(10))[b]).toBeGreaterThan(parts(at(10))[r]);
    expect(parts(at(18, 30))[r]).toBeGreaterThan(parts(at(18, 30))[b]);
  });
  it('never jumps: a quarter of an hour is a step of a few points at most', () => {
    for (let step = 0; step < daySteps; step++) {
      const [a, z] = [step, (step + 1) % daySteps].map((s) => primnoxTheme('lavender', 'dark', 'day', s).colorNeutralBackground3);
      for (const i of [1, 3, 5]) expect(Math.abs(parseInt(a.slice(i, i + 2), 16) - parseInt(z.slice(i, i + 2), 16)), `${step}`).toBeLessThanOrEqual(3);
    }
  });

  it('leaves light mode alone', () => {
    expect(primnoxTheme('lavender', 'light', 'charcoal')).toBe(primnoxTheme('lavender', 'light', 'black'));
  });

  describe('choice', () => {
    beforeEach(() => window.localStorage.clear());
    const Picker = () => {
      const { backdrop, setBackdrop } = useBackdrop();
      return <button onClick={() => setBackdrop('charcoal')}>{backdrop}</button>;
    };

    it('starts on pitch black, switches, and remembers', () => {
      const { unmount } = render(<PrimnoxFluentProvider><Picker /></PrimnoxFluentProvider>);
      expect(screen.getByRole('button').textContent).toBe('black');
      fireEvent.click(screen.getByRole('button'));
      expect(screen.getByRole('button').textContent).toBe('charcoal');
      expect(document.documentElement.dataset.pnxBackdrop).toBe('charcoal');
      unmount();
      render(<PrimnoxFluentProvider><Picker /></PrimnoxFluentProvider>);
      expect(screen.getByRole('button').textContent).toBe('charcoal');
    });

    it('ignores a stored value that is not a background', () => {
      window.localStorage.setItem('primnox.background', 'neon');
      render(<PrimnoxFluentProvider><Picker /></PrimnoxFluentProvider>);
      expect(screen.getByRole('button').textContent).toBe('black');
    });
  });
});
