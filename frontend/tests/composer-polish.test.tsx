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
  const onSend = vi.fn(async () => {});
  render(
    <PrimnoxFluentProvider>
      <ChatView
        state={state}
        conversationTitle="Chat"
        onSend={onSend}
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
  return { onRetry, onSend };
}

const file = () => new File(['hello'], 'notes.txt', { type: 'text/plain' });
const composerBox = () => screen.getByLabelText('Message').closest('.pnx-composer') as HTMLElement;

describe('typing while it waits for an answer', () => {
  const asking = (over = {}) => chatState([turn('t1', {
    status: 'awaiting_input', assistantText: '',
    questions: [{ id: 'ask_1', question: 'Which file?', options: [{ id: 'opt0', label: 'a.txt' }], answered: null, ...over }],
  } as Partial<Turn>)]);
  const type = (text: string) => {
    const box = screen.getByLabelText('Message');
    fireEvent.change(box, { target: { value: text } });
    fireEvent.keyDown(box, { key: 'Enter' });
  };

  it('is the answer, not a message that waits behind the question', async () => {
    const answer = vi.spyOn(api, 'resolvePermission').mockResolvedValue({ ok: true });
    const { onSend } = renderChat(asking());
    type('the second one, b.txt');
    await waitFor(() => expect(answer).toHaveBeenCalledWith('ask_1', '__text__', 'the second one, b.txt'));
    expect(onSend).not.toHaveBeenCalled();
  });

  it('is a message when the question has run out', async () => {
    const answer = vi.spyOn(api, 'resolvePermission').mockResolvedValue({ ok: false });
    const { onSend } = renderChat(asking());
    type('b.txt');
    await waitFor(() => expect(onSend).toHaveBeenCalledWith('b.txt', []));
    expect(answer).toHaveBeenCalledTimes(1);
  });
});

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

describe('a message that is only a file', () => {
  const here = { id: 'c-files' }; // its own chat: c1 keeps what was typed above
  const drop = (name = 'photo.png') => {
    vi.spyOn(api, 'upload').mockResolvedValue({ id: 'a1', original_name: name, kind: 'image' } as never);
    fireEvent.drop(composerBox(), { dataTransfer: { types: ['Files'], files: [new File(['x'], name)] } });
  };
  const sendButton = () => screen.getByRole('button', { name: 'Send message' }) as HTMLButtonElement;

  it('goes with nothing typed, by the button', async () => {
    const { onSend } = renderChat(chatState([turn('t1')], here));
    expect(sendButton().disabled).toBe(true);
    drop();
    await waitFor(() => expect(sendButton().disabled).toBe(false));
    fireEvent.click(sendButton());
    await waitFor(() => expect(onSend).toHaveBeenCalledWith('', ['a1']));
    await waitFor(() => expect(sendButton().disabled).toBe(true));
  });

  it('goes with Enter, also when that is pressed before the file is up', async () => {
    const { onSend } = renderChat(chatState([turn('t1')], here));
    drop();
    fireEvent.keyDown(screen.getByLabelText('Message'), { key: 'Enter' });
    await waitFor(() => expect(onSend).toHaveBeenCalledWith('', ['a1']));
    expect(onSend).toHaveBeenCalledTimes(1);
  });

  const alone = (over: Partial<Turn> = {}) => turn('t1', { userText: '', assets: [{ id: 'a1', name: 'photo.png', kind: 'image', sent: true }], ...over } as Partial<Turn>);

  it('stands in the chat as the file, with no empty bubble', () => {
    renderChat(chatState([alone(), turn('t2')]));
    const mine = document.querySelector('[data-turn="t1"]')!;
    expect(mine.querySelector('.pnx-you, .pnx-cover')).toBeNull();
    expect(mine.querySelector('[data-jump="prompt"]')!.getAttribute('aria-label')).toBe('Files you sent');
    expect(screen.getByRole('button', { name: 'Open photo.png' })).toBeTruthy();
  });

  it('says so when its file has been deleted since', () => {
    renderChat(chatState([alone({ assets: [] }), turn('t2')]));
    expect(screen.getByText('A file that has since been deleted.')).toBeTruthy();
  });

  it('comes back into the box when the reply before it is stopped', async () => {
    renderChat(chatState([turn('t0', { status: 'streaming', assistantText: 'part' }), alone({ status: 'queued', assistantText: '' })], here));
    fireEvent.click(screen.getAllByRole('button', { name: 'Stop' })[0]);
    await waitFor(() => expect(composerBox().textContent).toContain('photo.png'));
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

  const editBox = () => screen.getByLabelText('Edit your message') as HTMLTextAreaElement;

  it('is offered on your newest message only, and sends the change as a new try', async () => {
    const { onRetry } = renderChat(chatState([turn('t1'), turn('t2')]));
    const buttons = screen.getAllByRole('button', { name: 'Edit and ask again' });
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    expect(editBox().value).toBe('question t2');
    fireEvent.change(editBox(), { target: { value: 'a better question' } });
    fireEvent.keyDown(editBox(), { key: 'Enter' });
    await waitFor(() => expect(onRetry).toHaveBeenCalledWith('t2', 'a better question'));
    expect(screen.queryByLabelText('Edit your message')).toBeNull();
  });

  it('can be cancelled, leaving the message and a half-typed draft alone', () => {
    const { onRetry } = renderChat(chatState([turn('t1')]));
    fireEvent.change(box(), { target: { value: 'half a thought' } });
    fireEvent.click(screen.getByRole('button', { name: 'Edit and ask again' }));
    fireEvent.keyDown(editBox(), { key: 'Escape' });
    expect(screen.queryByLabelText('Edit your message')).toBeNull();
    expect(box().value).toBe('half a thought');
    expect(onRetry).not.toHaveBeenCalled();
  });

  it('is not offered while a reply is running', () => {
    renderChat(chatState([turn('t1', { status: 'streaming', assistantText: 'part' })]));
    expect(screen.queryByRole('button', { name: 'Edit and ask again' })).toBeNull();
  });
});

describe('editing an older message', () => {
  it('is sent as a new chat, not as a retry', async () => {
    const onRetry = vi.fn(async () => {});
    const onBranch = vi.fn(async () => {});
    render(
      <PrimnoxFluentProvider>
        <ChatView
          state={chatState([turn('t1'), turn('t2')])}
          conversationTitle="Chat"
          onSend={vi.fn(async () => {})}
          onCancel={vi.fn(async () => {})}
          onRetry={onRetry}
          onBranch={onBranch}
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
    fireEvent.click(screen.getByRole('button', { name: 'Edit in a new chat' }));
    const edit = screen.getByLabelText('Edit your message');
    fireEvent.change(edit, { target: { value: 'asked differently' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send in a new chat' }));
    await waitFor(() => expect(onBranch).toHaveBeenCalledWith('t1', 'asked differently'));
    expect(onRetry).not.toHaveBeenCalled();
  });
});
