import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';

/* A Code terminal whose connection drops (the backend restarted, or a PC used
   from Primnox Web slept) connects again by itself, and stops trying when the
   shell really ended. xterm can't draw in jsdom, so it is stood in. */

vi.mock('@xterm/xterm', () => ({
  Terminal: class {
    cols = 80;
    rows = 24;
    private typed: ((d: string) => void) | null = null;
    open() {}
    loadAddon() {}
    /* Like xterm: a "what are you?" query in the output is answered as input. */
    write(data: string, done?: () => void) {
      if (data.includes('\x1b[c')) this.typed?.('\x1b[?1;2c');
      done?.();
    }
    focus() {}
    reset() {}
    dispose() {}
    onData(fn: (d: string) => void) {
      this.typed = fn;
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

import { XtermPane } from '../src/app/code/XtermPane';

let sockets: FakeSocket[] = [];
class FakeSocket {
  static OPEN = 1;
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  sent: string[] = [];
  constructor(readonly url: string) {
    sockets.push(this);
  }
  send(raw: string) {
    this.sent.push(raw);
  }
  close() {}
  open() {
    this.readyState = 1;
    this.onopen?.();
  }
  drop() {
    this.readyState = 3;
    this.onclose?.();
  }
}

const show = () =>
  render(
    <FluentProvider theme={webLightTheme}>
      <XtermPane sessionId="s1" folder="C:/proj" onClose={() => {}} onSendToChat={() => {}} />
    </FluentProvider>,
  );

beforeEach(() => {
  sockets = [];
  vi.useFakeTimers();
  vi.stubGlobal('WebSocket', FakeSocket);
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('a dropped terminal', () => {
  it('connects again by itself, waiting a little longer each time', async () => {
    show();
    act(() => sockets[0]!.open());
    act(() => sockets[0]!.drop());
    expect(screen.getByText('Disconnected. Reconnecting…')).toBeInTheDocument();
    expect(sockets).toHaveLength(1);
    await act(async () => vi.advanceTimersByTime(1000));
    expect(sockets).toHaveLength(2);
    act(() => sockets[1]!.drop());
    await act(async () => vi.advanceTimersByTime(1000));
    expect(sockets).toHaveLength(2); // the second wait is two seconds
    await act(async () => vi.advanceTimersByTime(1000));
    expect(sockets).toHaveLength(3);
    act(() => sockets[2]!.open());
    expect(screen.queryByText(/Disconnected/)).toBeNull();
  });

  it('gives up after a while and asks for Restart', async () => {
    show();
    for (let i = 0; i < 9; i++) {
      act(() => sockets[sockets.length - 1]!.drop());
      await act(async () => vi.advanceTimersByTime(20_000));
    }
    expect(screen.getByText('Disconnected. Restart to reconnect.')).toBeInTheDocument();
    expect(sockets).toHaveLength(9);
  });

  it("doesn't reconnect a shell that exited", async () => {
    show();
    act(() => sockets[0]!.open());
    act(() => sockets[0]!.onmessage?.({ data: JSON.stringify({ type: 'exit' }) }));
    act(() => sockets[0]!.drop());
    await act(async () => vi.advanceTimersByTime(20_000));
    expect(sockets).toHaveLength(1);
    expect(screen.getByText('The shell exited. Restart to open a new one.')).toBeInTheDocument();
  });

  it('doesn’t type the terminal’s own answers into the shell when its history comes back', async () => {
    show();
    act(() => sockets[0]!.open());
    act(() => sockets[0]!.drop());
    await act(async () => vi.advanceTimersByTime(1000));
    const again = sockets[1]!;
    act(() => again.open());
    act(() => again.onmessage?.({ data: JSON.stringify({ type: 'output', data: 'PS> \x1b[c' }) }));
    expect(again.sent.filter((m) => m.includes('"input"'))).toEqual([]);
  });
});
