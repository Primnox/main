/* A reply that hit the length limit offers a Continue button, on the newest
 * reply only. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { emptyState, emptyTurn, type ConversationState, type Turn } from '../src/lib/crs';
import { ChatView } from '../src/app/views/ChatView';

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const cut = { code: 'reply_cut_off', message: 'This reply hit the length limit.' };

const turn = (id: string, over: Partial<Turn> = {}): Turn => ({
  ...emptyTurn(id, `question ${id}`, 1_758_600_000_000),
  status: 'completed',
  assistantText: `reply to ${id}`,
  ...over,
});

function renderChat(turns: Turn[]) {
  const onSend = vi.fn(async () => {});
  const state: ConversationState = { ...emptyState(), id: 'c1', turns, connected: true, synced: true };
  render(
    <PrimnoxFluentProvider>
      <ChatView
        state={state}
        conversationTitle="Chat"
        onSend={onSend}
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
  return onSend;
}

describe('a reply that hit the length limit', () => {
  it('asks for the rest with one click', () => {
    const onSend = renderChat([turn('t1', { notices: [cut] })]);
    expect(screen.getByText(cut.message)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect(onSend).toHaveBeenCalledWith('Continue exactly from where you stopped.');
  });

  it('a tool-step limit also offers Continue, resuming the task', () => {
    const limit = { code: 'step_limit', message: 'Stopped after 8 tool steps.' };
    const onSend = renderChat([turn('t1', { notices: [limit] })]);
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect(onSend).toHaveBeenCalledWith('Carry on with the task from where you stopped.');
  });

  it('offers nothing once there is a newer reply', () => {
    renderChat([turn('t1', { notices: [cut] }), turn('t2')]);
    expect(screen.queryByRole('button', { name: 'Continue' })).toBeNull();
  });
});
