import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Ban, Check, Loader2, Terminal, X } from '../../packages/ui/src/lib/icons';

describe('one icon family', () => {
  it('draws the Primnox outline family, sized by the old `size` prop, passing class and aria through', () => {
    const { container } = render(
      <>
        <Check size={12} className="text-primary" aria-hidden="true" />
        <Loader2 size={10} className="px-spin" />
        <X size={13} strokeWidth={2.5} />
        <Ban />
        <Terminal size="1.5em" />
      </>,
    );
    const svgs = [...container.querySelectorAll('svg')];
    expect(svgs).toHaveLength(5);
    expect(svgs[0].getAttribute('class')).toContain('text-primary');
    expect(svgs[0].getAttribute('aria-hidden')).toBe('true');
    // Outline drawings in the text colour, not filled shapes.
    expect(svgs[0].getAttribute('fill')).toBe('none');
    expect(svgs[0].getAttribute('stroke')).toBe('currentColor');
    expect(svgs[1].getAttribute('class')).toContain('px-spin');
    // One weight for the family: a caller's strokeWidth is ignored.
    expect(svgs[2].getAttribute('stroke-width')).toBe('1.5');
  });
});
