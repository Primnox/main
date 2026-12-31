import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import type { ComponentType, SVGProps } from 'react';
import * as icons from '../src/icons';

/* Every icon in the Primnox family renders an svg in the text colour, at both
   masters: 16 and below draws the 16 grid, above it the 20 grid. Filled
   variants paint with currentColor; outline ones stroke with it. */
const all = Object.entries(icons).filter(([name]) => /^Pnx/.test(name)) as [
  string, ComponentType<Omit<SVGProps<SVGSVGElement>, 'ref'>>,
][];

describe('the Primnox icon family', () => {
  it('has icons to test', () => {
    expect(all.length).toBeGreaterThan(100);
  });

  it.each(all)('%s renders at 16 and 20', (_name, Icon) => {
    for (const size of [16, 20]) {
      const { container, unmount } = render(<Icon fontSize={size} className="probe" />);
      const svg = container.querySelector('svg');
      expect(svg).not.toBeNull();
      expect(svg!.getAttribute('class')).toContain('probe');
      expect(svg!.getAttribute('stroke')).toBe('currentColor');
      expect(svg!.innerHTML.length).toBeGreaterThan(10);
      unmount();
    }
  });

  it('draws the 16 master at 16 and the 20 master above it', () => {
    const { PnxSearch } = icons;
    const small = render(<PnxSearch fontSize={16} />).container.querySelector('svg')!;
    const large = render(<PnxSearch fontSize={20} />).container.querySelector('svg')!;
    expect(small.getAttribute('viewBox')).toBe('0 0 16 16');
    expect(large.getAttribute('viewBox')).toBe('0 0 20 20');
  });
});

/* "Ask Primnox", "Build it", Explain and more had a four-pointed star, which is Gemini's logo (2026-12-31). */
describe('whose mark it is', () => {
  it('has Primnox’s own for what is asked of it, and no star', () => {
    expect(Object.keys(icons).filter((n) => /Sparkle|Wand|Star/.test(n))).toEqual([]);
    const { container } = render(<icons.PnxPrimnox />);
    expect(container.querySelectorAll('svg path')).toHaveLength(2);
  });
});
