import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { CardLinesSkeleton, ConversationSkeleton, RailListSkeleton } from '@primnox/ui';

/* Skeleton screens: the shape of what is coming, announced once. */

const rows = (c: HTMLElement) => c.querySelectorAll('.pnx-sk-row').length;

describe('skeleton screens', () => {
  it('each is one status with its label, and its blocks are hidden from assistive tech', () => {
    const { getByRole, container } = render(<ConversationSkeleton label="Opening your chat…" />);
    const s = getByRole('status', { name: 'Opening your chat…' });
    expect(s).toHaveAttribute('aria-busy', 'true');
    expect(container.querySelector('.pnx-sk-in')).toHaveAttribute('aria-hidden', 'true');
    expect(container.querySelectorAll('[role="status"]')).toHaveLength(1);
  });

  it('a conversation draws your message and the reply for each turn', () => {
    const { container } = render(<ConversationSkeleton turns={3} />);
    expect(container.querySelectorAll('.pnx-sk-turn')).toHaveLength(3);
    for (const t of container.querySelectorAll('.pnx-sk-turn')) {
      expect(t.querySelectorAll(':scope > .pnx-sk-b')).toHaveLength(1);
      expect(t.querySelectorAll('.pnx-sk-lines .pnx-sk-b').length).toBeGreaterThanOrEqual(3);
    }
  });

  it('rail rows add up to the number asked for, split across groups', () => {
    for (const [n, g] of [[6, 2], [5, 2], [7, 3], [1, 1], [3, 1]] as const) {
      const { container, unmount } = render(<RailListSkeleton rows={n} groups={g} />);
      expect(rows(container)).toBe(n);
      unmount();
    }
  });

  it('more groups than rows, or nonsense counts, draw what makes sense instead of crashing', () => {
    let r = render(<RailListSkeleton rows={2} groups={5} />);
    expect(rows(r.container)).toBe(2);
    expect(r.container.querySelectorAll('.pnx-sk-group')).toHaveLength(2);
    r.unmount();
    r = render(<RailListSkeleton rows={0} groups={2} />);
    expect(rows(r.container)).toBe(0);
    r.unmount();
    r = render(<RailListSkeleton rows={-3} groups={0} />);
    expect(rows(r.container)).toBe(0);
    r.unmount();
    r = render(<RailListSkeleton rows={2.7} groups={1.5} />);
    expect(rows(r.container)).toBe(2);
    r.unmount();
    expect(() => render(<ConversationSkeleton turns={-1} />)).not.toThrow();
    expect(() => render(<CardLinesSkeleton lines={-2} />)).not.toThrow();
  });

  it('two-line rows carry a second, shorter line (Code sessions: name, then age)', () => {
    const { container } = render(<RailListSkeleton rows={2} twoLine />);
    const row = container.querySelector('.pnx-sk-row')!;
    expect(row).toHaveClass('two');
    expect(row.querySelectorAll('.pnx-sk-b')).toHaveLength(2);
  });

  it('card lines draw an icon tile and two lines each', () => {
    const { container } = render(<CardLinesSkeleton lines={4} label="Loading course material…" />);
    expect(container.querySelectorAll('.pnx-sk-cardrow')).toHaveLength(4);
    expect(container.querySelector('.pnx-sk-cardrow')!.querySelectorAll('.pnx-sk-b')).toHaveLength(3);
  });
});
