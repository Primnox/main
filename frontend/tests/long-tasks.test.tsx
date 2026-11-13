/* Long tasks in the chat: "step N of M" while a turn works, Continue on a
 * task that stopped at its step limit (kernel/checkpoints.py), and the screen
 * recording of a reply's desktop work (computer/footage.py). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { emptyState, emptyTurn, reduce, type ConversationState, type Turn } from '../src/lib/crs';
import { ChatView } from '../src/app/views/ChatView';

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const turn = (id: string, over: Partial<Turn> = {}): Turn => ({
  ...emptyTurn(id, `question ${id}`, 1_758_600_000_000),
  status: 'completed',
  assistantText: `reply to ${id}`,
  ...over,
});

const chatState = (turns: Turn[]): ConversationState => ({ ...emptyState(), id: 'c1', turns, connected: true, synced: true });

const event = (turnId: string, kind: string, payload: Record<string, unknown>, sequence = 5) => ({
  event_id: `${kind}-${turnId}-${sequence}`, sequence, ts: 0, scope: 'conversation' as const,
  conversation_id: 'c1', turn_id: turnId, kind, payload,
});

function renderChat(state: ConversationState, onContinue = vi.fn(async () => {})) {
  render(
    <PrimnoxFluentProvider>
      <ChatView
        state={state}
        conversationTitle="Chat"
        onSend={vi.fn(async () => {})}
        onContinue={onContinue}
        onCancel={vi.fn(async () => {})}
        onRetry={vi.fn(async () => {})}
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
  return onContinue;
}

describe('a long task', () => {
  it('shows which step it is on and the budget it has grown to', () => {
    let s = chatState([turn('t1', { status: 'tool_running', assistantText: '' })]);
    s = reduce(s, event('t1', 'turn.progress', { step: 17, budget: 24, tool: 'run_python' }));
    renderChat(s);
    expect(screen.getByText(/step 17 of 24/)).toBeInTheDocument();
  });

  it('offers Continue on a task that stopped at its step limit, once', async () => {
    let s = chatState([turn('t1')]);
    s = reduce(s, event('t1', 'turn.notice', {
      code: 'step_limit', message: 'Stopped after 48 tool steps, before the task was finished.' }));
    const onContinue = renderChat(s);
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect(onContinue).toHaveBeenCalledWith('t1');
    expect(screen.getByRole('button', { name: 'Continue' })).toBeDisabled();
  });

  it('offers Continue on a turn the step limit failed, beside Retry', () => {
    let s = chatState([turn('t1', { assistantText: '' })]);
    s = reduce(s, event('t1', 'turn.failed', {
      code: 'step_limit', message: 'Stopped after 48 tool steps without an answer.', retryable: true }));
    renderChat(s);
    expect(screen.getByRole('button', { name: 'Continue' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });

  it('does not offer Continue once the conversation has moved on', () => {
    let s = chatState([turn('t1'), turn('t2')]);
    s = reduce(s, event('t1', 'turn.notice', { code: 'step_limit', message: 'Stopped after 48 tool steps.' }));
    renderChat(s);
    expect(screen.queryByRole('button', { name: 'Continue' })).toBeNull();
  });
});

describe('a screen recording of the work', () => {
  it('is shown on the reply with its length, and can be saved', () => {
    let s = chatState([turn('t1')]);
    s = reduce(s, event('t1', 'computer.recording.saved', { asset_id: 'asset_v', name: 'Primnox at work.mp4', seconds: 42.4 }));
    renderChat(s);
    expect(screen.getByText('Screen recording · 0:42')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save Primnox at work.mp4 to…' })).toBeInTheDocument();
  });
});
