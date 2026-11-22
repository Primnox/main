/* Edge cases found by driving the app with extreme data (2026-11-22): long
 * titles and unbroken text, wide tables, 150 chats, and a backend that fails
 * to answer. Each states what must hold. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { ApiError, api, emptyState, emptyTurn, type ConversationState } from '../src/lib/crs';
import { useChat } from '../src/app/data/useChat';
import { ChatView } from '../src/app/views/ChatView';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import { OverflowText } from '../src/app/OverflowTooltip';

class FakeWS {
  static OPEN = 1;
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((m: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  send() {}
  close() {}
}

beforeEach(() => {
  vi.stubGlobal('WebSocket', FakeWS as unknown as typeof WebSocket);
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const serverError = () => new ApiError('Database is locked', 500, 'internal');

function renderChat(state: ConversationState) {
  return render(
    <PrimnoxFluentProvider>
      <ChatView
        state={state}
        conversationTitle="Chat"
        onSend={async () => {}}
        onCancel={async () => {}}
        onRetry={async () => {}}
        onOpenSearch={() => {}}
        onOpenMemory={() => {}}
        contextOpen={false}
        onToggleContext={() => {}}
        onResume={() => {}}
        onEndIncognito={() => {}}
        onManageModels={() => {}}
        onRenameConversation={async () => {}}
        onStartIncognito={() => {}}
        onDeleteConversation={() => {}}
        railCollapsed={false}
        onExpandRail={() => {}}
        onOpenToolSettings={() => {}}
      />
    </PrimnoxFluentProvider>,
  );
}

const chatWith = (...turns: ConversationState['turns']): ConversationState => ({
  ...emptyState(), id: 'c1', connected: true, synced: true, turns,
});

describe('a backend that fails to answer is said, with a way to retry', () => {
  it('e01 — the chat list failing to load is held as listError, and a retry that works clears it', async () => {
    const list = vi.spyOn(api, 'listConversations').mockRejectedValueOnce(serverError());
    const { result } = renderHook(() => useChat());
    await waitFor(() => expect(result.current.listError).toBe('Database is locked'));
    expect(result.current.conversationsLoaded).toBe(false);

    list.mockResolvedValue({ conversations: [], folders: [] } as never);
    await act(async () => {
      await result.current.refreshList();
    });
    expect(result.current.listError).toBeNull();
    expect(result.current.conversationsLoaded).toBe(true);
  });

  it('e02 — a chat that will not open names itself in openError; opening another clears it', async () => {
    vi.spyOn(api, 'listConversations').mockResolvedValue({ conversations: [], folders: [] } as never);
    vi.spyOn(api, 'history').mockImplementation((id: string) =>
      id === 'broken'
        ? (Promise.reject(serverError()) as never)
        : (Promise.resolve({ turns: [], head: 1, incognito: false, gone: false }) as never),
    );
    const { result } = renderHook(() => useChat());
    await act(async () => {
      await result.current.openConversation('broken').catch(() => undefined);
    });
    expect(result.current.openError).toEqual({ id: 'broken', message: 'Database is locked' });
    expect(result.current.state.id).toBeNull();

    await act(async () => {
      await result.current.openConversation('fine');
    });
    expect(result.current.openError).toBeNull();
    expect(result.current.state.id).toBe('fine');
  });

  it('e03 — a new chat that cannot be made is an openError with no id', async () => {
    vi.spyOn(api, 'listConversations').mockResolvedValue({ conversations: [], folders: [] } as never);
    vi.spyOn(api, 'createConversation').mockRejectedValue(serverError());
    const { result } = renderHook(() => useChat());
    await act(async () => {
      await result.current.newChat().catch(() => undefined);
    });
    expect(result.current.openError).toEqual({ id: null, message: 'Database is locked' });
  });
});

describe('long text', () => {
  const measure = (el: HTMLElement, scrollWidth: number, clientWidth: number) => {
    Object.defineProperty(el, 'scrollWidth', { configurable: true, value: scrollWidth });
    Object.defineProperty(el, 'clientWidth', { configurable: true, value: clientWidth });
  };

  it('e04 — a cut-off title shows its full text on hover; one that fits shows no tooltip', async () => {
    render(
      <PrimnoxFluentProvider>
        <OverflowText text="A title that is far too long for the rail" tabIndex={0} />
        <OverflowText text="Short" tabIndex={0} />
      </PrimnoxFluentProvider>,
    );
    const long = screen.getByText('A title that is far too long for the rail');
    const short = screen.getByText('Short');
    measure(long, 400, 200);
    measure(short, 40, 200);

    // Fluent opens a tooltip on focus only when it sees keyboard navigation;
    // hover is what a person pointing at a cut-off row does.
    fireEvent.pointerEnter(short);
    await act(async () => new Promise((r) => setTimeout(r, 400)));
    expect(screen.queryByRole('tooltip')).toBeNull();
    fireEvent.pointerLeave(short);

    fireEvent.pointerEnter(long);
    await waitFor(() => expect(screen.getByRole('tooltip')).toHaveTextContent('A title that is far too long for the rail'));
  });

  it('e05 — the composer grows with the draft instead of holding three lines', () => {
    const height = vi.spyOn(HTMLTextAreaElement.prototype, 'scrollHeight', 'get').mockReturnValue(180);
    renderChat(chatWith({ ...emptyTurn('t1', 'hi', 1_758_600_000_000), status: 'completed', assistantText: 'hello' }));
    const box = screen.getByPlaceholderText(/Ask anything/) as HTMLTextAreaElement;
    fireEvent.change(box, { target: { value: 'line\n'.repeat(12) } });
    expect(box.style.height).toBe('180px');
    height.mockRestore();
  });

  it('e06 — a reply table is sized by its content, not split into equal fixed columns', () => {
    const { container } = render(
      <PrimnoxFluentProvider>
        <MarkdownMessage text={'| Region | Q1 revenue |\n|---|---:|\n| North America | $12,400,000 |'} />
      </PrimnoxFluentProvider>,
    );
    const table = container.querySelector('table') as HTMLTableElement;
    expect(getComputedStyle(table).tableLayout).toBe('auto');
    const cell = container.querySelector('td') as HTMLElement;
    // anywhere-wrapping let the browser size a column to one character.
    expect(getComputedStyle(cell).overflowWrap).toBe('break-word');
  });

  it('e07 — a turn that finished with nothing at all says so; one that only used tools does not', () => {
    const empty = { ...emptyTurn('t1', 'k', 1_758_600_000_000), status: 'completed' as const, assistantText: '' };
    const { unmount } = renderChat(chatWith(empty));
    expect(screen.getByText('Finished without writing a reply.')).toBeInTheDocument();
    unmount();

    renderChat(chatWith({ ...empty, toolCalls: [{ name: 'run_python', status: 'success', arguments: {}, summary: 'ran' }] as never }));
    expect(screen.queryByText('Finished without writing a reply.')).toBeNull();
  });
});
