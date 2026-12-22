/* A click on a place's icon opens it. Fluent's NavItem ignores a click whose
 * target is not an HTML element, so a click on the icon's <svg> did nothing,
 * and in the icon-only rail the icon is most of the button. jsdom does no hit
 * testing, so this checks the rule that sends the click past the icon; the
 * click itself was checked in Chromium. */
import { describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { FluentRail, PrimnoxFluentProvider } from '../src';

const rail = (collapsed: boolean, onNavigate = vi.fn()) => {
  render(
    <PrimnoxFluentProvider>
      <FluentRail activeView="chats" collapsed={collapsed} onNavigate={onNavigate} onNewChat={vi.fn()} connected onSettings={vi.fn()} onToggleCollapsed={vi.fn()} />
    </PrimnoxFluentProvider>,
  );
  return onNavigate;
};

describe('rail places', () => {
  it.each([false, true])('the icon passes clicks to its place (collapsed=%s)', (collapsed) => {
    rail(collapsed);
    const icon = screen.getByRole('button', { name: 'Library' }).querySelector('.fui-NavItem__icon')!;
    expect(getComputedStyle(icon).pointerEvents).toBe('none');
  });

  it('a click on the place opens it', () => {
    const onNavigate = rail(true);
    fireEvent.click(screen.getByRole('button', { name: 'Library' }));
    expect(onNavigate).toHaveBeenCalledWith('library');
  });
});

/* In Settings the strip has a list right beside it. The sidebar slid out over that list on the way there from the
 * account button, and a press on "Models" landed on "New chat" (2026-12-22). */
describe('the sidebar that slides out of the strip', () => {
  it.each([[false, true], [true, false]])('still=%s: opens on hover %s', (still, opens) => {
    vi.useFakeTimers();
    render(
      <PrimnoxFluentProvider>
        <FluentRail activeView="chats" collapsed still={still} onNavigate={vi.fn()} onNewChat={vi.fn()} connected onSettings={vi.fn()} onToggleCollapsed={vi.fn()} />
      </PrimnoxFluentProvider>,
    );
    fireEvent.mouseEnter(screen.getByTestId('rail-strip'));
    act(() => { vi.advanceTimersByTime(600); });
    expect(!!screen.queryByTestId('rail-peek')).toBe(opens);
    vi.useRealTimers();
  });
});
