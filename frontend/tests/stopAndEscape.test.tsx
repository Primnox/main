/* Stop gives queued messages back; Escape stops a reply; Escape on the "/"
 * menu closes it without erasing anything. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { emptyState, emptyTurn, type ConversationState, type Turn } from '../src/lib/crs';
import { ChatView } from '../src/app/views/ChatView';

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
  localStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const turn = (id: string, over: Partial<Turn> = {}): Turn => ({
  ...emptyTurn(id, `question ${id}`, 1_758_600_000_000),
  status: 'completed',
  assistantText: `reply to ${id}`,
  ...over,
});

function renderChat(turns: Turn[]) {
  const onCancel = vi.fn(async () => {});
  const state: ConversationState = { ...emptyState(), id: 'c1', turns, connected: true, synced: true };
  render(
    <PrimnoxFluentProvider>
      <ChatView
        state={state}
        conversationTitle="Chat"
        onSend={vi.fn(async () => {})}
        onCancel={onCancel}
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
  return { onCancel, box: screen.getByRole('textbox', { name: 'Message' }) as HTMLTextAreaElement };
}

const running = () => [
  turn('t1', { status: 'streaming', assistantText: 'Writing' }),
  turn('t2', { status: 'queued', assistantText: '', userText: 'and then this' }),
];

describe('stopping a reply', () => {
  it('puts a queued message back in the box', () => {
    const { onCancel, box } = renderChat(running());
    fireEvent.click(screen.getByRole('button', { name: /^stop/i }));
    expect(onCancel).toHaveBeenCalledWith('t1');
    expect(onCancel).toHaveBeenCalledWith('t2');
    expect(box.value).toBe('and then this');
  });

  it('works with Escape from the message box', () => {
    const { onCancel, box } = renderChat([turn('t1', { status: 'streaming', assistantText: 'Writing' })]);
    fireEvent.keyDown(box, { key: 'Escape' });
    expect(onCancel).toHaveBeenCalledWith('t1');
  });

  it('works with Escape after clicking on the chat', () => {
    const { onCancel } = renderChat([turn('t1', { status: 'streaming', assistantText: 'Writing' })]);
    fireEvent.keyDown(document.body, { key: 'Escape' });
    expect(onCancel).toHaveBeenCalledTimes(1);
  });
});

describe('Escape on the "/" menu', () => {
  it('closes the menu and keeps the text', async () => {
    const { box } = renderChat([turn('t1')]);
    await userEvent.type(box, '/su');
    expect(screen.getByRole('listbox')).toBeTruthy();
    fireEvent.keyDown(box, { key: 'Escape' });
    expect(box.value).toBe('/su');
    expect(screen.queryByRole('listbox')).toBeNull();
  });
});

describe('a message waiting its turn', () => {
  it('can be taken back to edit, leaving the reply running', () => {
    const { onCancel, box } = renderChat(running());
    fireEvent.click(screen.getByRole('button', { name: 'Edit waiting message' }));
    expect(box.value).toBe('and then this');
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onCancel).toHaveBeenCalledWith('t2');
  });

  it('can be sent now, which stops the reply ahead of it and keeps itself', () => {
    const { onCancel, box } = renderChat(running());
    fireEvent.click(screen.getByRole('button', { name: 'Send now, stopping the reply above' }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onCancel).toHaveBeenCalledWith('t1');
    expect(box.value).toBe('');
  });

  it('only the first waiting message offers Send now', () => {
    renderChat([
      turn('t1', { status: 'streaming', assistantText: 'Writing' }),
      turn('t2', { status: 'queued', assistantText: '', userText: 'first' }),
      turn('t3', { status: 'queued', assistantText: '', userText: 'second' }),
    ]);
    expect(screen.getAllByRole('button', { name: 'Send now, stopping the reply above' })).toHaveLength(1);
  });

  it('can be removed', () => {
    const { onCancel, box } = renderChat(running());
    fireEvent.click(screen.getByRole('button', { name: 'Remove waiting message' }));
    expect(onCancel).toHaveBeenCalledWith('t2');
    expect(box.value).toBe('');
  });
});
