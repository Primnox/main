import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { QuietNotice } from '../src/app/QuietNotice';

const ui = (signature: string, live = true) => (
  <FluentProvider theme={webDarkTheme}>
    <QuietNotice signature={signature} live={live} />
  </FluentProvider>
);

describe('QuietNotice', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('says nothing for the first two minutes', () => {
    render(ui('a'));
    act(() => { vi.advanceTimersByTime(110_000); });
    expect(screen.queryByRole('status')).toBeNull();
  });

  it('says so after two quiet minutes, and counts up', () => {
    render(ui('a'));
    act(() => { vi.advanceTimersByTime(125_000); });
    expect(screen.getByRole('status').textContent).toMatch(/Nothing new from Primnox for/);
  });

  it('starts over when the reply moves', () => {
    const { rerender } = render(ui('a'));
    act(() => { vi.advanceTimersByTime(125_000); });
    expect(screen.queryByRole('status')).not.toBeNull();
    rerender(ui('b'));
    act(() => { vi.advanceTimersByTime(6_000); });
    expect(screen.queryByRole('status')).toBeNull();
  });

  it('is silent once the reply is not live', () => {
    const { rerender } = render(ui('a'));
    act(() => { vi.advanceTimersByTime(125_000); });
    rerender(ui('a', false));
    expect(screen.queryByRole('status')).toBeNull();
  });
});
