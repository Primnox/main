/* The main chat's drift notice: what the reducer keeps from drift.notice, what the
 * reply shows beside it, and what Retry focused and Dismiss do. The reply itself
 * is never touched by any of it. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api, emptyState, emptyTurn, reduce, type ConversationState, type Turn } from '../src/lib/crs';
import { ChatView } from '../src/app/views/ChatView';

beforeEach(() => {
  localStorage.clear(); // a dismissal is remembered, so each test starts without one
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const MESSAGE = 'This may have drifted from your question.';

const turn = (id: string, over: Partial<Turn> = {}): Turn => ({
  ...emptyTurn(id, `question ${id}`, 1_758_600_000_000),
  status: 'completed',
  assistantText: `reply to ${id}`,
  ...over,
});

const chatState = (turns: Turn[]): ConversationState => ({
  ...emptyState(), id: 'c1', turns, connected: true, synced: true,
});

const driftEvent = (turnId: string) => ({
  event_id: `drift-${turnId}`, sequence: 9, ts: 0, scope: 'conversation' as const,
  conversation_id: 'c1', turn_id: turnId, kind: 'drift.notice',
  payload: {
    message: MESSAGE,
    checks: ['answers'],
    reasons: ['The answer does not address the question.'],
  },
});

function renderChat(state: ConversationState, props: { onRetryFocused?: (id: string) => Promise<unknown> } = {}) {
  const onRetry = vi.fn(async () => {});
  const onRetryFocused = props.onRetryFocused ?? vi.fn(async () => {});
  render(
    <PrimnoxFluentProvider>
      <ChatView
        state={state}
        conversationTitle="Chat"
        onSend={vi.fn(async () => {})}
        onCancel={vi.fn(async () => {})}
        onRetry={onRetry}
        onRetryFocused={props.onRetryFocused === undefined ? undefined : onRetryFocused}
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
  return { onRetry, onRetryFocused };
}

describe('drift.notice in the reducer', () => {
  it('keeps the message, the failed checks and their reasons on the turn it names', () => {
    const s = reduce(chatState([turn('t1'), turn('t2')]), driftEvent('t1'));
    const [t1, t2] = s.turns;
    expect(t1.driftNotice).toEqual({
      message: MESSAGE,
      checks: ['answers'],
      reasons: ['The answer does not address the question.'],
    });
    expect(t2.driftNotice).toBeUndefined();
  });

  it('leaves the reply text exactly as it was streamed', () => {
    const s = reduce(chatState([turn('t1')]), driftEvent('t1'));
    expect(s.turns[0].assistantText).toBe('reply to t1');
    expect(s.turns[0].status).toBe('completed');
  });
});

describe('the notice beside the reply', () => {
  it('shows the message with Retry focused and Dismiss, under the reply it is about', () => {
    const s = reduce(chatState([turn('t1')]), driftEvent('t1'));
    renderChat(s, { onRetryFocused: vi.fn(async () => {}) });
    expect(screen.getByText('reply to t1')).toBeInTheDocument();
    expect(screen.getByText(MESSAGE)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Retry focused/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Dismiss/ })).toBeInTheDocument();
  });

  it('Retry focused asks for a focused retry of that turn, not a plain one', () => {
    const s = reduce(chatState([turn('t1')]), driftEvent('t1'));
    const { onRetry, onRetryFocused } = renderChat(s, { onRetryFocused: vi.fn(async () => {}) });
    fireEvent.click(screen.getByRole('button', { name: /Retry focused/ }));
    expect(onRetryFocused).toHaveBeenCalledWith('t1');
    expect(onRetry).not.toHaveBeenCalled();
  });

  it('Dismiss hides the notice and keeps the reply', () => {
    const s = reduce(chatState([turn('t1')]), driftEvent('t1'));
    renderChat(s, { onRetryFocused: vi.fn(async () => {}) });
    fireEvent.click(screen.getByRole('button', { name: /Dismiss/ }));
    expect(screen.queryByText(MESSAGE)).not.toBeInTheDocument();
    expect(screen.getByText('reply to t1')).toBeInTheDocument();
  });

  it('without a focused-retry handler the message still shows, with no Retry focused button', () => {
    const s = reduce(chatState([turn('t1')]), driftEvent('t1'));
    renderChat(s);
    expect(screen.getByText(MESSAGE)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Retry focused/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Dismiss/ })).toBeInTheDocument();
  });

  it('goes once a retry of that reply exists, since it is then out of date', () => {
    const s = chatState([
      turn('t1', { driftNotice: { message: MESSAGE, checks: ['answers'], reasons: [] } }),
      turn('t2', { retryOf: 't1' }),
    ]);
    renderChat(s, { onRetryFocused: vi.fn(async () => {}) });
    expect(screen.queryByText(MESSAGE)).not.toBeInTheDocument();
    // The old reply sits behind the version arrows, still without its notice.
    fireEvent.click(screen.getByRole('button', { name: 'Previous version' }));
    expect(screen.getByText('reply to t1')).toBeInTheDocument();
    expect(screen.queryByText(MESSAGE)).not.toBeInTheDocument();
  });

  it('a reply with no drift notice shows no notice at all', () => {
    renderChat(chatState([turn('t1')]), { onRetryFocused: vi.fn(async () => {}) });
    expect(screen.queryByText(MESSAGE)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Retry focused/ })).not.toBeInTheDocument();
  });
});

describe('api.retryFocused', () => {
  it('posts to the focused-retry route of that turn', async () => {
    await api.retryFocused('t9');
    const [url, init] = (fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/turns\/t9\/retry-focused$/);
    expect(init.method).toBe('POST');
  });
});
