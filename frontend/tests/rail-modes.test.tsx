import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { FluentRail, PEEK_OPEN_MS, type RailView } from '@primnox/ui';
import { CodeView } from '../src/app/views/CodeView';
import { CodeRailSlot } from '../src/app/CodeRailSlot';
import { api } from '../src/lib/crs';
import { useState } from 'react';

/* One sidebar, two modes: a Chat / Code switch in its header, and under it
   only that mode's list. */

const row = (id: string, title: string, folder = '/w/proj', extra: object = {}) => ({
  id, title, folder, created_at: 1, updated_at: 1, turn_count: 1, ...extra,
});

function rail(opts: { view?: RailView; collapsed?: boolean; onNavigate?: (v: RailView) => void; onNewChat?: () => void; onNewSession?: () => void; children?: React.ReactNode } = {}) {
  return (
    <FluentProvider theme={webLightTheme}>
      <FluentRail
        activeView={opts.view ?? 'chats'}
        onNavigate={opts.onNavigate ?? (() => {})}
        onNewChat={opts.onNewChat ?? (() => {})}
        onNewSession={opts.onNewSession}
        onSearch={() => {}}
        connected
        onSettings={() => {}}
        collapsed={opts.collapsed}
        onToggleCollapsed={() => {}}
      >
        {opts.children ?? <div>chat list</div>}
      </FluentRail>
    </FluentProvider>
  );
}

/* A bubble with a plus in it was too full to read at this size (2026-12-31). */
it('New chat and New session are a plain plus, on the strip as in the open sidebar', () => {
  for (const [view, name] of [['chats', 'New chat'], ['code', 'New session']] as const) {
    for (const collapsed of [false, true]) {
      const { unmount } = render(rail({ view, collapsed, onNewSession: () => {} }));
      expect(screen.getByRole('button', { name: new RegExp(`^${name}`) }).querySelector('svg')?.getAttribute('data-pnx')).toBe('Add');
      unmount();
    }
  }
});

describe('the Chat / Code switch', () => {
  it('has a radio per mode, the current one checked', () => {
    render(rail({ view: 'chats' }));
    const group = screen.getByRole('radiogroup', { name: 'Mode' });
    expect(within(group).getByRole('radio', { name: 'Chat' })).toHaveAttribute('aria-checked', 'true');
    expect(within(group).getByRole('radio', { name: 'Code' })).toHaveAttribute('aria-checked', 'false');
  });

  it('checks Code in Code mode', () => {
    render(rail({ view: 'code' }));
    expect(screen.getByRole('radio', { name: 'Code' })).toHaveAttribute('aria-checked', 'true');
    expect(screen.getByRole('radio', { name: 'Chat' })).toHaveAttribute('aria-checked', 'false');
  });

  it('shows Chat while you are in Library, which keeps the chat list', () => {
    render(rail({ view: 'library' }));
    expect(screen.getByRole('radio', { name: 'Chat' })).toHaveAttribute('aria-checked', 'true');
  });

  it('navigates to the other mode, and does nothing on the mode you are in', () => {
    const onNavigate = vi.fn();
    render(rail({ view: 'chats', onNavigate }));
    fireEvent.click(screen.getByRole('radio', { name: 'Chat' }));
    expect(onNavigate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('radio', { name: 'Code' }));
    expect(onNavigate).toHaveBeenCalledWith('code');
  });

  it('goes back to chats from Code', () => {
    const onNavigate = vi.fn();
    render(rail({ view: 'code', onNavigate }));
    fireEvent.click(screen.getByRole('radio', { name: 'Chat' }));
    expect(onNavigate).toHaveBeenCalledWith('chats');
  });

  it('is two real buttons with one Tab stop: the mode you are in', () => {
    render(rail({ view: 'code' }));
    const radios = within(screen.getByRole('radiogroup', { name: 'Mode' })).getAllByRole('radio');
    expect(radios).toHaveLength(2);
    for (const b of radios) expect(b.tagName).toBe('BUTTON');
    expect(screen.getByRole('radio', { name: 'Code' })).toHaveAttribute('tabindex', '0');
    expect(screen.getByRole('radio', { name: 'Chat' })).toHaveAttribute('tabindex', '-1');
  });

  it('moves between the modes with the arrow keys, Home and End, and keeps focus on the one chosen', () => {
    const onNavigate = vi.fn();
    render(rail({ view: 'chats', onNavigate }));
    const chat = screen.getByRole('radio', { name: 'Chat' });
    chat.focus();
    fireEvent.keyDown(chat, { key: 'ArrowRight' });
    expect(onNavigate).toHaveBeenLastCalledWith('code');
    expect(screen.getByRole('radio', { name: 'Code' })).toHaveFocus();
    fireEvent.keyDown(chat, { key: 'ArrowLeft' });
    expect(onNavigate).toHaveBeenLastCalledWith('code'); // wraps round: from Chat, left is Code
    onNavigate.mockClear();
    fireEvent.keyDown(chat, { key: 'Home' });
    expect(onNavigate).not.toHaveBeenCalled(); // Chat is already the mode
    fireEvent.keyDown(chat, { key: 'End' });
    expect(onNavigate).toHaveBeenCalledWith('code');
    fireEvent.keyDown(chat, { key: 'a' });
    expect(onNavigate).toHaveBeenCalledTimes(1);
  });

  it('is operated from the keyboard end to end in the shell', () => {
    render(<Shell />);
    const chat = screen.getByRole('radio', { name: 'Chat' });
    chat.focus();
    fireEvent.keyDown(chat, { key: 'ArrowRight' });
    expect(screen.getByRole('radio', { name: 'Code' })).toHaveAttribute('aria-checked', 'true');
    expect(screen.getByRole('radio', { name: 'Code' })).toHaveFocus();
    fireEvent.keyDown(screen.getByRole('radio', { name: 'Code' }), { key: 'ArrowLeft' });
    expect(screen.getByRole('radio', { name: 'Chat' })).toHaveAttribute('aria-checked', 'true');
    expect(screen.getByRole('radio', { name: 'Chat' })).toHaveFocus();
  });

  it('no longer has a Code place under it; Library stays', () => {
    render(rail());
    expect(screen.queryByRole('menuitem', { name: 'Code' })).toBeNull();
    expect(screen.getAllByRole('radio', { name: 'Code' })).toHaveLength(1);
    expect(screen.getByText('Library')).toBeInTheDocument();
    expect(screen.queryByText('Projects')).toBeNull();
    expect(screen.queryByText('Artifacts')).toBeNull();
    expect(screen.queryByText('Plugins')).toBeNull();
  });

  it('is in the icon strip too', () => {
    const onNavigate = vi.fn();
    render(rail({ collapsed: true, onNavigate }));
    fireEvent.click(screen.getByRole('radio', { name: 'Code' }));
    expect(onNavigate).toHaveBeenCalledWith('code');
  });
});

describe('New chat / New session', () => {
  it('says New chat in Chat mode and starts a chat', () => {
    const onNewChat = vi.fn();
    const onNewSession = vi.fn();
    render(rail({ view: 'chats', onNewChat, onNewSession }));
    fireEvent.click(screen.getByRole('button', { name: /New chat/ }));
    expect(onNewChat).toHaveBeenCalled();
    expect(onNewSession).not.toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: /New session/ })).toBeNull();
  });

  it('says New session in Code mode and starts a session', () => {
    const onNewChat = vi.fn();
    const onNewSession = vi.fn();
    render(rail({ view: 'code', onNewChat, onNewSession }));
    fireEvent.click(screen.getByRole('button', { name: /New session/ }));
    expect(onNewSession).toHaveBeenCalled();
    expect(onNewChat).not.toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: /New chat/ })).toBeNull();
  });

  it('keeps New chat in Code if the host gives no session action', () => {
    render(rail({ view: 'code' }));
    expect(screen.getByRole('button', { name: /New chat/ })).toBeInTheDocument();
  });

  it('is labelled by mode in the icon strip as well', () => {
    const onNewSession = vi.fn();
    render(rail({ view: 'code', collapsed: true, onNewSession }));
    fireEvent.click(screen.getByRole('button', { name: 'New session' }));
    expect(onNewSession).toHaveBeenCalled();
  });
});

describe('the list under the switch', () => {
  it('shows only what the host passes for the mode', () => {
    const { rerender } = render(rail({ view: 'chats', children: <div>chat list</div> }));
    expect(screen.getByText('chat list')).toBeInTheDocument();
    rerender(rail({ view: 'code', children: <CodeRailSlot onSlot={() => {}} /> }));
    expect(screen.queryByText('chat list')).toBeNull();
    expect(screen.getByTestId('code-rail-slot')).toBeInTheDocument();
  });
});

/* A small shell the way App wires it: Chat shows the chat list, Code shows the
   slot that CodeView draws its sessions into. */
function Shell({ initial = 'chats' as RailView, collapsed = false, width }: { initial?: RailView; collapsed?: boolean; width?: number }) {
  const [view, setView] = useState<RailView>(initial);
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  const [tick, setTick] = useState(0);
  void width;
  return (
    <FluentProvider theme={webLightTheme}>
      <div style={{ display: 'flex' }}>
        <FluentRail
          activeView={view}
          onNavigate={setView}
          onNewChat={() => setView('chats')}
          onNewSession={() => setTick((n) => n + 1)}
          connected
          onSettings={() => {}}
          collapsed={collapsed}
          onToggleCollapsed={() => {}}
        >
          {view === 'code' ? <CodeRailSlot onSlot={setSlot} /> : <div>My chats: Plan the trip</div>}
        </FluentRail>
        {view === 'code' && <CodeView railSlot={slot} newSessionTick={tick} />}
      </div>
    </FluentProvider>
  );
}

describe('Code in the sidebar', () => {
  beforeEach(() => {
    vi.spyOn(api, 'codeEvents').mockResolvedValue({ events: [], head: 0, truncated: false });
    vi.spyOn(api, 'history').mockResolvedValue({ turns: [], head: 0 } as never);
  });
  afterEach(() => vi.restoreAllMocks());

  const sessions = (rows: ReturnType<typeof row>[]) =>
    vi.spyOn(api, 'codeSessions').mockResolvedValue({ sessions: rows, recent_folders: ['/w/proj'], projects: [], editors: { vscode: false } } as never);

  it('lists chats in Chat mode and Code sessions in Code mode, never both', async () => {
    sessions([row('s1', 'Fix login'), row('s2', 'Add tests', '/w/other')]);
    render(<Shell />);
    expect(screen.getByText(/My chats/)).toBeInTheDocument();
    expect(screen.queryByText('Fix login')).toBeNull();
    fireEvent.click(screen.getByRole('radio', { name: 'Code' }));
    expect(await screen.findByText('Add tests')).toBeInTheDocument();
    const slot = screen.getByTestId('code-rail-slot');
    expect(within(slot).getByText('Fix login')).toBeInTheDocument();
    expect(within(slot).getByText('Add tests')).toBeInTheDocument();
    expect(screen.queryByText(/My chats/)).toBeNull();
    fireEvent.click(screen.getByRole('radio', { name: 'Chat' }));
    expect(screen.getByText(/My chats/)).toBeInTheDocument();
    expect(screen.queryByText('Add tests')).toBeNull();
  });

  it('has no separate Code panel: the list is inside the sidebar, grouped by folder', async () => {
    sessions([row('s1', 'Fix login'), row('s2', 'Add tests', '/w/other')]);
    render(<Shell initial="code" />);
    await screen.findAllByText('Fix login');
    expect(screen.queryByLabelText('Code sessions')).toBeNull();
    expect(screen.queryByRole('complementary')).toBeNull();
    const slot = screen.getByTestId('code-rail-slot');
    expect(within(slot).getByRole('group', { name: 'proj' })).toBeInTheDocument();
    expect(within(slot).getByRole('group', { name: 'other' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Resize sessions list' })).toBeNull();
  });

  it('opens a session from the rail, and its menu is there', async () => {
    sessions([row('s1', 'Fix login'), row('s2', 'Add tests', '/w/other')]);
    render(<Shell initial="code" />);
    const slot = await screen.findByTestId('code-rail-slot');
    await within(slot).findByText('Add tests');
    fireEvent.click(within(slot).getByRole('button', { name: /^Add tests/ }));
    expect(within(slot).getByRole('button', { name: /^Add tests/ })).toHaveAttribute('aria-current', 'true');
    expect(within(slot).getByRole('button', { name: 'More for Fix login' })).toBeInTheDocument();
  });

  it('shows a skeleton while loading', () => {
    vi.spyOn(api, 'codeSessions').mockReturnValue(new Promise(() => {}));
    render(<Shell initial="code" />);
    const slot = screen.getByTestId('code-rail-slot');
    expect(within(slot).getByLabelText('Loading sessions…')).toBeInTheDocument();
  });

  it('says so when there are no sessions', async () => {
    sessions([]);
    render(<Shell initial="code" />);
    expect(await screen.findByText('Sessions you start appear here.')).toBeInTheDocument();
    expect(within(screen.getByTestId('code-rail-slot')).getByText('Sessions you start appear here.')).toBeInTheDocument();
  });

  it('shows the list error in the rail', async () => {
    vi.spyOn(api, 'codeSessions').mockRejectedValue(new Error('backend down'));
    render(<Shell initial="code" />);
    const slot = screen.getByTestId('code-rail-slot');
    expect(await within(slot).findByText(/backend down|couldn|unavailable|reach/i)).toBeInTheDocument();
  });

  it('has no search of its own: the one Search above finds sessions too (GlobalSearch)', async () => {
    sessions(['a', 'b', 'c', 'd', 'e'].map((x) => row(x, `Task ${x}`)));
    render(<Shell initial="code" />);
    const slot = await screen.findByTestId('code-rail-slot');
    expect(await within(slot).findByText('Task c')).toBeInTheDocument();
    expect(within(slot).queryByRole('textbox')).toBeNull();
  });

  it('New session opens the start screen', async () => {
    sessions([row('s1', 'Fix login')]);
    render(<Shell initial="code" />);
    await screen.findAllByText('Fix login');
    fireEvent.click(within(document.querySelector('.pnx-rail') as HTMLElement).getByRole('button', { name: 'New session' }));
    expect(await screen.findByRole('heading', { name: 'New session' })).toBeInTheDocument();
  });

  it('loses nothing when the strip is collapsed: the list only shows in the peek', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      sessions([row('s1', 'Fix login')]);
      render(<Shell initial="code" collapsed />);
      await act(async () => { await vi.advanceTimersByTimeAsync(50); });
      expect(screen.queryByTestId('code-rail-slot')).toBeNull();
      expect(screen.queryByText('Fix login', { selector: '[class*=rowTitle], [class*=rowTitle] *' })).toBeNull();
      fireEvent.mouseEnter(screen.getByTestId('rail-strip'));
      await act(async () => { await vi.advanceTimersByTimeAsync(PEEK_OPEN_MS + 20); });
      const slot = screen.getByTestId('code-rail-slot');
      expect(await within(slot).findByText('Fix login')).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it('with a rail slot of null (no sidebar on screen) draws no panel of its own', async () => {
    sessions([row('s1', 'Fix login')]);
    render(<FluentProvider theme={webLightTheme}><CodeView railSlot={null} onShowSessions={() => {}} /></FluentProvider>);
    await act(async () => {});
    expect(screen.queryByLabelText('Code sessions')).toBeNull();
    expect(screen.queryByText('Sessions you start appear here.')).toBeNull();
  });

  it('standalone (no railSlot given) still draws its own panel', async () => {
    sessions([row('s1', 'Fix login')]);
    render(<FluentProvider theme={webLightTheme}><CodeView /></FluentProvider>);
    expect(await screen.findByLabelText('Code sessions')).toBeInTheDocument();
  });
});
