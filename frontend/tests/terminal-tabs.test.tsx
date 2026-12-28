import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';

/* Tracker 9.5: more than one terminal in a Code session. xterm can't draw in
   jsdom, so it is stood in; what is tested is which terminal each tab opens,
   that hidden tabs stay connected, and that closing stops only that one. */

vi.mock('@xterm/xterm', () => ({
  Terminal: class {
    cols = 80;
    rows = 24;
    open() {}
    loadAddon() {}
    write() {}
    focus() {}
    reset() {}
    dispose() {}
    onData() {
      return { dispose() {} };
    }
    attachCustomKeyEventHandler() {}
    hasSelection() {
      return false;
    }
  },
}));
vi.mock('@xterm/addon-fit', () => ({ FitAddon: class { fit() {} } }));
vi.mock('@xterm/xterm/css/xterm.css', () => ({}));

import { TerminalTabs } from '../src/app/code/XtermPane';
import { api } from '../src/lib/crs';

let sockets: { url: string; closed: boolean }[] = [];
class FakeSocket {
  static OPEN = 1;
  readyState = 0;
  url: string;
  rec: { url: string; closed: boolean };
  onopen: (() => void) | null = null;
  onmessage = null;
  onclose = null;
  constructor(url: string) {
    this.url = url;
    this.rec = { url, closed: false };
    sockets.push(this.rec);
  }
  send() {}
  close() {
    this.rec.closed = true;
  }
}

const tabOf = (url: string) => new URL(url).searchParams.get('tab');
const open = () => sockets.filter((x) => !x.closed).map((x) => tabOf(x.url)).sort();

const show = (onClose = vi.fn()) => {
  render(
    <FluentProvider theme={webLightTheme}>
      <TerminalTabs sessionId="s1" folder="C:/proj" onClose={onClose} onSendToChat={() => {}} />
    </FluentProvider>,
  );
  return onClose;
};

beforeEach(() => {
  sockets = [];
  vi.stubGlobal('WebSocket', FakeSocket);
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('terminal tabs', () => {
  it('one terminal looks as before: no tab strip, a + to add one', async () => {
    vi.spyOn(api, 'codeTerminals').mockResolvedValue({ tabs: [], max: 6 });
    show();
    // The first test in the file also pays for loading the terminal module,
    // which can pass the default second when the whole suite runs at once.
    expect(await screen.findByRole('button', { name: 'New terminal' }, { timeout: 5000 })).toBeEnabled();
    expect(screen.queryByRole('tablist')).toBeNull();
    // The + is enabled before the first socket is opened; under load the
    // socket can come a moment later.
    await waitFor(() => expect(open()).toEqual(['1']));
  });

  it('+ opens terminal 2 in front; terminal 1 stays connected behind it', async () => {
    vi.spyOn(api, 'codeTerminals').mockResolvedValue({ tabs: [], max: 6 });
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'New terminal' }));
    expect(screen.getByRole('tab', { name: 'Terminal 2' })).toHaveAttribute('aria-selected', 'true');
    expect(open()).toEqual(['1', '2']);
    expect(screen.getByRole('tabpanel', { name: 'Terminal 2' })).toBeVisible();
    expect(screen.getByLabelText('Terminal 1', { selector: 'section' })).not.toBeVisible();
  });

  it('reopening the pane shows the terminals that still run, and only those', async () => {
    vi.spyOn(api, 'codeTerminals').mockResolvedValue({ tabs: [{ tab: 2, exited: false }, { tab: 5, exited: true }], max: 6 });
    show();
    expect(await screen.findByRole('tab', { name: 'Terminal 2' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: 'Terminal 5' })).toBeInTheDocument();
    expect(open()).toEqual(['2', '5']);
  });

  it('a new tab takes the lowest free number', async () => {
    vi.spyOn(api, 'codeTerminals').mockResolvedValue({ tabs: [{ tab: 1, exited: false }, { tab: 3, exited: false }], max: 6 });
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'New terminal' }));
    expect(screen.getByRole('tab', { name: 'Terminal 2' })).toHaveAttribute('aria-selected', 'true');
  });

  it('at the most a session can have, + is off and says why', async () => {
    vi.spyOn(api, 'codeTerminals').mockResolvedValue({ tabs: [1, 2].map((tab) => ({ tab, exited: false })), max: 2 });
    show();
    expect(await screen.findByRole('button', { name: 'New terminal' })).toBeDisabled();
  });

  it('closing a tab stops that terminal only; the neighbour comes to the front', async () => {
    vi.spyOn(api, 'codeTerminals').mockResolvedValue({ tabs: [1, 2, 3].map((tab) => ({ tab, exited: false })), max: 6 });
    const closeT = vi.spyOn(api, 'codeCloseTerminal').mockResolvedValue({ closed: 1 });
    show();
    fireEvent.click(await screen.findByRole('tab', { name: 'Terminal 2' }));
    fireEvent.click(screen.getByRole('button', { name: /Close terminal 2/ }));
    expect(closeT).toHaveBeenCalledWith('s1', 2);
    expect(screen.queryByRole('tab', { name: 'Terminal 2' })).toBeNull();
    expect(screen.getByRole('tab', { name: 'Terminal 3' })).toHaveAttribute('aria-selected', 'true');
    expect(open()).toEqual(['1', '3']);
  });

  it('back to one terminal, the strip goes and the pane stays open', async () => {
    vi.spyOn(api, 'codeTerminals').mockResolvedValue({ tabs: [1, 2].map((tab) => ({ tab, exited: false })), max: 6 });
    vi.spyOn(api, 'codeCloseTerminal').mockResolvedValue({ closed: 1 });
    const onClose = show();
    fireEvent.click(await screen.findByRole('button', { name: /Close terminal 2/ }));
    expect(onClose).not.toHaveBeenCalled();
    expect(screen.queryByRole('tablist')).toBeNull();
  });

  it('arrow keys move between tabs, wrapping; Delete closes the one in front', async () => {
    vi.spyOn(api, 'codeTerminals').mockResolvedValue({ tabs: [1, 2, 3].map((tab) => ({ tab, exited: false })), max: 6 });
    const closeT = vi.spyOn(api, 'codeCloseTerminal').mockResolvedValue({ closed: 1 });
    show();
    const one = await screen.findByRole('tab', { name: 'Terminal 1' });
    fireEvent.keyDown(one, { key: 'ArrowLeft' });
    expect(screen.getByRole('tab', { name: 'Terminal 3' })).toHaveAttribute('aria-selected', 'true');
    fireEvent.keyDown(one, { key: 'ArrowRight' });
    expect(screen.getByRole('tab', { name: 'Terminal 1' })).toHaveAttribute('aria-selected', 'true');
    fireEvent.keyDown(one, { key: 'End' });
    fireEvent.keyDown(one, { key: 'Delete' });
    expect(closeT).toHaveBeenCalledWith('s1', 3);
  });

  it('when the list cannot be read, the first terminal still opens', async () => {
    vi.spyOn(api, 'codeTerminals').mockRejectedValue(new Error('offline'));
    show();
    await waitFor(() => expect(open()).toEqual(['1']));
  });

  it('a close that fails on the backend still takes the tab away', async () => {
    vi.spyOn(api, 'codeTerminals').mockResolvedValue({ tabs: [1, 2].map((tab) => ({ tab, exited: false })), max: 6 });
    vi.spyOn(api, 'codeCloseTerminal').mockRejectedValue(new Error('gone'));
    show();
    const x = await screen.findByRole('button', { name: /Close terminal 1/ });
    await act(async () => fireEvent.click(x));
    expect(open()).toEqual(['2']);
  });

  it('Claude Code opens in a tab of its own, once, and says it is seen to', async () => {
    vi.spyOn(api, 'codeTerminals').mockResolvedValue({ tabs: [{ tab: 1, exited: false }], max: 6 });
    const onClaude = vi.fn();
    const ui = (claude: boolean) => (
      <FluentProvider theme={webLightTheme}>
        <TerminalTabs sessionId="s1" folder="C:/proj" onClose={() => {}} onSendToChat={() => {}} claude={claude} onClaude={onClaude} />
      </FluentProvider>
    );
    const r = render(ui(true));
    const tab = await screen.findByRole('tab', { name: 'Claude Code, terminal 2' });
    expect(tab).toHaveAttribute('aria-selected', 'true');
    expect(onClaude).toHaveBeenCalledWith(true);
    await waitFor(() => expect(sockets.filter((x) => !x.closed).map((x) => new URL(x.url).searchParams.get('program'))).toEqual([null, 'claude']));
    // Asked for again from the shell's tab: the same one comes to the front.
    r.rerender(ui(false));
    fireEvent.click(screen.getByRole('tab', { name: 'Terminal 1' }));
    r.rerender(ui(true));
    await waitFor(() => expect(screen.getByRole('tab', { name: 'Claude Code, terminal 2' })).toHaveAttribute('aria-selected', 'true'));
    expect(open()).toEqual(['1', '2']);
  });

  it('with no terminal open yet it is the only one, and one that runs is found again', async () => {
    const have = vi.spyOn(api, 'codeTerminals').mockResolvedValue({ tabs: [], max: 6 });
    const ui = (
      <FluentProvider theme={webLightTheme}>
        <TerminalTabs sessionId="s1" folder="C:/proj" onClose={() => {}} onSendToChat={() => {}} claude onClaude={() => {}} />
      </FluentProvider>
    );
    render(ui);
    expect(await screen.findByText(/Claude Code · /)).toBeInTheDocument();
    await waitFor(() => expect(open()).toEqual(['1']));
    cleanup();
    sockets = [];
    have.mockResolvedValue({ tabs: [{ tab: 1, exited: false }, { tab: 3, exited: false, program: 'claude' }], max: 6 });
    render(ui);
    expect(await screen.findByRole('tab', { name: 'Claude Code, terminal 3' })).toHaveAttribute('aria-selected', 'true');
    await waitFor(() => expect(open()).toEqual(['1', '3']));
  });

  it('says so when there is no room for it', async () => {
    vi.spyOn(api, 'codeTerminals').mockResolvedValue({ tabs: [{ tab: 1, exited: false }, { tab: 2, exited: false }], max: 2 });
    const onClaude = vi.fn();
    render(
      <FluentProvider theme={webLightTheme}>
        <TerminalTabs sessionId="s1" folder="C:/proj" onClose={() => {}} onSendToChat={() => {}} claude onClaude={onClaude} />
      </FluentProvider>,
    );
    await waitFor(() => expect(onClaude).toHaveBeenCalledWith(false));
    expect(screen.getAllByRole('tab')).toHaveLength(2);
  });
});
