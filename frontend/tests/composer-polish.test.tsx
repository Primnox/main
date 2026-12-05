/* UI pass: files dropped or pasted onto the composer attach like the + button,
 * and the newest finished reply can be asked again. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api, emptyState, emptyTurn, type ConversationState, type Turn } from '../src/lib/crs';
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
const chatState = (turns: Turn[], over: Partial<ConversationState> = {}): ConversationState => ({
  ...emptyState(), id: 'c1', turns, connected: true, synced: true, ...over,
});

function renderChat(state: ConversationState) {
  const onRetry = vi.fn(async () => {});
  render(
    <PrimnoxFluentProvider>
      <ChatView
        state={state}
        conversationTitle="Chat"
        onSend={vi.fn(async () => {})}
        onCancel={vi.fn(async () => {})}
        onRetry={onRetry}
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
  return { onRetry };
}

const file = () => new File(['hello'], 'notes.txt', { type: 'text/plain' });
const composerBox = () => screen.getByLabelText('Message').closest('.pnx-composer') as HTMLElement;

describe('dropping and pasting files', () => {
  it('a dropped file uploads into this chat', async () => {
    const upload = vi.spyOn(api, 'upload').mockResolvedValue({ id: 'a1', original_name: 'notes.txt' } as never);
    renderChat(chatState([turn('t1')]));
    const f = file();
    fireEvent.dragOver(composerBox(), { dataTransfer: { types: ['Files'], files: [f] } });
    expect(composerBox().dataset.dropping).toBe('true');
    fireEvent.drop(composerBox(), { dataTransfer: { types: ['Files'], files: [f] } });
    await waitFor(() => expect(upload).toHaveBeenCalledWith(f, 'c1'));
    expect(composerBox().dataset.dropping).toBeUndefined();
  });

  it('a pasted file uploads; pasted text does not', async () => {
    const upload = vi.spyOn(api, 'upload').mockResolvedValue({ id: 'a1', original_name: 'notes.txt' } as never);
    renderChat(chatState([turn('t1')]));
    fireEvent.paste(screen.getByLabelText('Message'), { clipboardData: { files: [] } });
    expect(upload).not.toHaveBeenCalled();
    const f = file();
    fireEvent.paste(screen.getByLabelText('Message'), { clipboardData: { files: [f] } });
    await waitFor(() => expect(upload).toHaveBeenCalledWith(f, 'c1'));
  });

  it('an incognito chat refuses the drop and says why', async () => {
    const upload = vi.spyOn(api, 'upload');
    renderChat(chatState([turn('t1')], { incognito: true }));
    fireEvent.drop(composerBox(), { dataTransfer: { types: ['Files'], files: [file()] } });
    expect(upload).not.toHaveBeenCalled();
    expect(await screen.findByText(/unavailable in an incognito chat/)).toBeTruthy();
  });
});

describe('regenerate', () => {
  it('is offered on the newest finished reply only, and asks again', async () => {
    const { onRetry } = renderChat(chatState([turn('t1'), turn('t2')]));
    const buttons = screen.getAllByRole('button', { name: 'Ask again for a new reply' });
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    await waitFor(() => expect(onRetry).toHaveBeenCalledWith('t2'));
  });

  it('is not offered while a reply is running', () => {
    renderChat(chatState([turn('t1'), turn('t2', { status: 'streaming', assistantText: 'part' })]));
    expect(screen.queryByRole('button', { name: 'Ask again for a new reply' })).toBeNull();
  });
});

describe('edit and ask again', () => {
  const box = () => screen.getByLabelText('Message') as HTMLTextAreaElement;

  it('is offered on your newest message only, and brings its words back', async () => {
    renderChat(chatState([turn('t1'), turn('t2')]));
    const buttons = screen.getAllByRole('button', { name: 'Edit and ask again' });
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    await waitFor(() => expect(box().value).toBe('question t2'));
  });

  it('keeps a draft already being typed, under the words brought back', async () => {
    renderChat(chatState([turn('t1')]));
    fireEvent.change(box(), { target: { value: 'half a thought' } });
    fireEvent.click(screen.getByRole('button', { name: 'Edit and ask again' }));
    await waitFor(() => expect(box().value).toBe('question t1\n\nhalf a thought'));
  });

  it('is not offered while a reply is running', () => {
    renderChat(chatState([turn('t1', { status: 'streaming', assistantText: 'part' })]));
    expect(screen.queryByRole('button', { name: 'Edit and ask again' })).toBeNull();
  });
});
