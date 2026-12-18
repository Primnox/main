import { afterEach, describe, expect, it } from 'vitest';
import { act, cleanup, render, screen } from '@testing-library/react';
import { NoticeHost } from '../src/app/NoticeHost';
import { failed, notice } from '../src/lib/notice';

describe('saying an action failed', () => {
  afterEach(cleanup);

  it('shows what failed and why, where it was silent before', () => {
    render(<NoticeHost />);
    act(() => failed('Could not delete that chat.')(new TypeError('Failed to fetch')));
    const shown = screen.getByRole('alert').textContent ?? '';
    expect(shown.startsWith('Could not delete that chat. ')).toBe(true);
    expect(shown).not.toMatch(/TypeError|Failed to fetch/);
  });

  it('shows the newest line, and nothing until there is one', () => {
    const { container } = render(<NoticeHost />);
    expect(container.textContent).toBe('');
    act(() => notice('First.'));
    act(() => notice('Second.'));
    expect(screen.getByRole('alert').textContent).toContain('Second.');
  });
});
