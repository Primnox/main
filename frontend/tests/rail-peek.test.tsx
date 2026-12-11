import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { FluentRail, PEEK_CLOSE_MS, PEEK_OPEN_MS, type RailView } from '@primnox/ui';

/* The collapsed rail has no Show sidebar button: resting the pointer on the
   icon strip slides the whole sidebar out over the page, and it tucks away
   when the pointer leaves, on Esc, or when you go somewhere from it. */

function setup(view: RailView = 'code', toggle = vi.fn()) {
  const ui = (v: RailView, collapsed = true) => (
    <FluentProvider theme={webLightTheme}>
      <FluentRail
        activeView={v}
        onNavigate={() => {}}
        onNewChat={() => {}}
        connected
        onSettings={() => {}}
        accountName="Tess"
        collapsed={collapsed}
        onToggleCollapsed={toggle}
      >
        <div>My chats</div>
      </FluentRail>
    </FluentProvider>
  );
  const r = render(ui(view));
  const host = screen.getByTestId('rail-strip');
  return { ...r, host, toggle, rerender: (v: RailView, c = true) => r.rerender(ui(v, c)) };
}

const peek = () => screen.queryByTestId('rail-peek');

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe('rail peek', () => {
  it('the strip has no Show sidebar button, and no chat list until it opens', () => {
    setup();
    expect(screen.queryByRole('button', { name: 'Show sidebar' })).toBeNull();
    expect(screen.queryByText('My chats')).toBeNull();
  });

  it('opens only after the pointer rests, not when it passes over', () => {
    const { host } = setup();
    fireEvent.mouseEnter(host);
    act(() => vi.advanceTimersByTime(PEEK_OPEN_MS - 20));
    fireEvent.mouseLeave(host);
    act(() => vi.advanceTimersByTime(PEEK_OPEN_MS));
    expect(peek()).toBeNull();
    fireEvent.mouseEnter(host);
    act(() => vi.advanceTimersByTime(PEEK_OPEN_MS));
    expect(peek()).not.toBeNull();
    expect(screen.getByText('My chats')).toBeInTheDocument();
  });

  it('closes a moment after the pointer leaves, and stays if it comes straight back', () => {
    const { host } = setup();
    fireEvent.mouseEnter(host);
    act(() => vi.advanceTimersByTime(PEEK_OPEN_MS));
    fireEvent.mouseLeave(host);
    act(() => vi.advanceTimersByTime(PEEK_CLOSE_MS - 50));
    fireEvent.mouseEnter(host);
    act(() => vi.advanceTimersByTime(PEEK_CLOSE_MS * 2));
    expect(peek()).not.toBeNull();
    fireEvent.mouseLeave(host);
    act(() => vi.advanceTimersByTime(PEEK_CLOSE_MS));
    expect(peek()).toBeNull();
  });

  it('stays open while a menu from it is open, so its items can be reached', () => {
    const { host } = setup();
    fireEvent.mouseEnter(host);
    act(() => vi.advanceTimersByTime(PEEK_OPEN_MS));
    // Menus are drawn in a portal outside the rail: the pointer moving onto
    // one is a mouseleave on the rail.
    const menu = document.createElement('div');
    menu.setAttribute('role', 'menu');
    document.body.appendChild(menu);
    fireEvent.mouseLeave(host);
    act(() => vi.advanceTimersByTime(PEEK_CLOSE_MS * 4));
    expect(peek()).not.toBeNull();
    menu.remove();
    act(() => vi.advanceTimersByTime(PEEK_CLOSE_MS * 2));
    expect(peek()).toBeNull();
  });

  it('Esc closes it wherever focus is', () => {
    const { host } = setup();
    fireEvent.mouseEnter(host);
    act(() => vi.advanceTimersByTime(PEEK_OPEN_MS));
    fireEvent.keyDown(document.body, { key: 'Escape' });
    expect(peek()).toBeNull();
  });

  it('"Keep sidebar open" closes the peek and opens the sidebar for good', () => {
    const { host, toggle } = setup();
    fireEvent.mouseEnter(host);
    act(() => vi.advanceTimersByTime(PEEK_OPEN_MS));
    fireEvent.click(screen.getByRole('button', { name: 'Keep sidebar open' }));
    expect(toggle).toHaveBeenCalledTimes(1);
    expect(peek()).toBeNull();
  });

  it('going to another place from it puts it away', () => {
    const { host, rerender } = setup('chats');
    fireEvent.mouseEnter(host);
    act(() => vi.advanceTimersByTime(PEEK_OPEN_MS));
    rerender('library');
    expect(peek()).toBeNull();
  });

  /* Intentional change: Code was a place the peek closed on. Chat and Code are
     now the two modes of one sidebar, so switching keeps the peek open and it
     shows the other mode's list. */
  it('switching between Chat and Code keeps it open', () => {
    const { host, rerender } = setup('code');
    fireEvent.mouseEnter(host);
    act(() => vi.advanceTimersByTime(PEEK_OPEN_MS));
    rerender('chats');
    expect(peek()).not.toBeNull();
    rerender('code');
    expect(peek()).not.toBeNull();
  });

  it('the open sidebar keeps its Collapse button and never peeks', () => {
    const { rerender } = setup();
    rerender('code', false);
    expect(screen.getByRole('button', { name: 'Collapse sidebar' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Keep sidebar open' })).toBeNull();
    expect(peek()).toBeNull();
  });

  it('a pending open is dropped when the rail unmounts', () => {
    const { host, unmount } = setup();
    fireEvent.mouseEnter(host);
    unmount();
    expect(() => act(() => vi.advanceTimersByTime(PEEK_OPEN_MS * 2))).not.toThrow();
  });
});
