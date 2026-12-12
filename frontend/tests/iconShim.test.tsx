import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Ban, Check, Loader2, Terminal, X } from '../../packages/ui/src/lib/icons';

describe('one icon family', () => {
  it('draws Fluent svgs, sized by the old `size` prop, passing class and aria through', () => {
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
    expect(svgs[0].getAttribute('fill')).toBe('currentColor');
    expect(svgs[1].getAttribute('class')).toContain('px-spin');
    expect(svgs[2].getAttribute('stroke-width')).toBeNull();
  });
});
