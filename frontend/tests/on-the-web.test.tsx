/* The same chats on this PC and in Primnox Web (backend sync/): who is asked, what Settings says, what the window reads again. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render, renderHook, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { AccountGate } from '../src/app/account/AccountGate';
import { forgetDeskFirst } from '../src/app/desk/first';
import { useChat } from '../src/app/data/useChat';
import { describeSync, WebSyncSection } from '../src/app/settings/WebSyncSection';
import { api, CrsSocket, type WebSync } from '../src/lib/crs';
import { connected, makeAccount, renderWithAccount } from './account-helpers';

const view = (over: Partial<WebSync> = {}): WebSync => ({
  signed_in: true, asked: true, on: true, state: 'ok', left: 0, last: 1, going: 0, counts: { chats: 12, facts: 1, here: 0, large: 0 }, ...over,
});
const QUESTION = 'Your chats go where you go';

beforeEach(() => {
  localStorage.clear();
  forgetDeskFirst();
});
afterEach(() => vi.restoreAllMocks());

describe('the question', () => {
  const chats = { list: [{ id: 'c', turn_count: 3 }] };
  beforeEach(() => {
    vi.spyOn(api, 'account').mockImplementation(async () => ({ ...makeAccount({}, { state: 'ready' }, connected), sync_asked: false }));
    vi.spyOn(api, 'settings').mockResolvedValue({ stored: {} } as never);
    vi.spyOn(api, 'writeSettings').mockResolvedValue({ stored: {}, rejected: {} } as never);
    vi.spyOn(api, 'listConversations').mockImplementation(async () => ({ conversations: chats.list, folders: [] }));
    vi.spyOn(api, 'health').mockResolvedValue({ model: { model: 'gemma4:9b', base_url: 'http://127.0.0.1:11434/v1' } } as never);
    vi.spyOn(api, 'tunables').mockResolvedValue({ tunables: [] } as never);
    vi.spyOn(api, 'parts').mockResolvedValue({ mirror: { status: 'ready', bytes: 1 }, memory: { status: 'ready', bytes: 1 } } as never);
    chats.list = [{ id: 'c', turn_count: 3 }];
  });
  const open = () => render(<PrimnoxFluentProvider><AccountGate><div>the app</div></AccountGate></PrimnoxFluentProvider>);

  it.each([['Continue', true], ['Keep them only on this PC', false]])('is told once to who was here before, and nothing goes until they go on: %s', async (name, on) => {
    const set = vi.spyOn(api, 'setWebSync').mockResolvedValue(view());
    open();
    expect(await screen.findByRole('heading', { name: QUESTION })).toBeInTheDocument();
    expect(screen.queryByText('the app')).not.toBeInTheDocument();
    expect(screen.getByText(/Primnox could open it, unless you set your own passphrase/)).toBeInTheDocument();
    expect(screen.getByText('When you continue, the chats that are already on this PC are added to your account.')).toBeInTheDocument();
    expect(set).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name }));
    expect(set).toHaveBeenCalledWith(on);
    expect(await screen.findByText('the app')).toBeInTheDocument();
  });

  it('says so when the answer couldn’t be kept, and stays', async () => {
    vi.spyOn(api, 'setWebSync').mockRejectedValue(new Error('The disk is full.'));
    open();
    await userEvent.click(await screen.findByRole('button', { name: 'Continue' }));
    expect(await screen.findByText('The disk is full.')).toBeInTheDocument();
  });

  it('is one of the first screens for new people, and skipping them isn’t followed by it', async () => {
    chats.list = [];
    const set = vi.spyOn(api, 'setWebSync').mockResolvedValue(view());
    const once = open();
    for (let i = 0; i < 3; i++) await userEvent.click(await screen.findByRole('button', { name: 'Continue' }));
    expect(await screen.findByRole('heading', { name: QUESTION })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }));
    expect(set).toHaveBeenCalledWith(true);
    expect(await screen.findByText('the app')).toBeInTheDocument();
    once.unmount();
    localStorage.clear();
    open();
    await userEvent.click(await screen.findByRole('button', { name: 'Skip the rest' }));
    expect(await screen.findByText('the app')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: QUESTION })).not.toBeInTheDocument();
  });
});

describe('in Settings', () => {
  it('has a switch, and says what stays here', async () => {
    vi.spyOn(api, 'webSync').mockResolvedValue(view({ counts: { chats: 12, facts: 1, here: 1, large: 2 } }));
    const set = vi.spyOn(api, 'setWebSync').mockResolvedValue(view({ on: false, state: 'off' }));
    renderWithAccount(<WebSyncSection />, makeAccount());
    expect(await screen.findByText('The same in both places: 12 chats and 1 fact.')).toBeInTheDocument();
    expect(screen.getByText(/1 chat stays on this PC.*2 messages are too long/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('switch', { name: 'Chats on the web too' }));
    expect(set).toHaveBeenCalledWith(false);
    expect(await screen.findByText('Off. New chats and what Primnox learns stay on this PC.')).toBeInTheDocument();
  });

  it('asks for a passphrase of their own, and passes a refusal on', async () => {
    vi.spyOn(api, 'webSync').mockResolvedValue(view({ state: 'needs_passphrase' }));
    const unlock = vi.spyOn(api, 'unlockWebSync').mockRejectedValue(new Error('That isn’t the passphrase.'));
    renderWithAccount(<WebSyncSection />, makeAccount());
    await userEvent.type(await screen.findByLabelText('Your passphrase, or the 24 recovery words'), 'correct horse{Enter}');
    expect(unlock).toHaveBeenCalledWith('correct horse');
    expect(await screen.findByText('That isn’t the passphrase.')).toBeInTheDocument();
  });

  it('asks before it deletes many chats at once', async () => {
    vi.spyOn(api, 'webSync').mockResolvedValue(view({ state: 'many_gone', going: 41 }));
    const gone = vi.spyOn(api, 'webSyncGone').mockResolvedValue(view());
    renderWithAccount(<WebSyncSection />, makeAccount());
    expect(await screen.findByText(/41 chats were deleted in Primnox Web at once/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Keep them, in both places' }));
    expect(gone).toHaveBeenCalledWith(false);
  });

  it('has a sentence for every state', () => {
    for (const state of ['starting', 'ok', 'sending', 'needs_passphrase', 'signed_out', 'offline', 'full', 'locked', 'many_gone', 'resting'] as const)
      expect(describeSync(view({ state, left: 1 })).text).toMatch(/^[A-Z].*[.…]$/);
  });
});

describe('what arrives from the web', () => {
  it('is read again: the list, and the open chat once nothing runs in it', async () => {
    let send: (e: unknown) => void = () => undefined;
    vi.spyOn(CrsSocket.prototype, 'connect').mockImplementation(function (this: any) { send = this.h.onEvent; });
    vi.spyOn(CrsSocket.prototype, 'resubscribe').mockImplementation(() => undefined);
    const turn = (id: string, status = 'completed') => ({ turn_id: id, seq: 1, status, user_message: { text: id, blocks: [] }, assistant_message: null });
    let turns = [turn('t1')];
    let list = [{ id: 'a', turn_count: 1 }, { id: 'b', turn_count: 1 }];
    const lists = vi.spyOn(api, 'listConversations').mockImplementation(async () => ({ conversations: list, folders: [] }));
    const history = vi.spyOn(api, 'history').mockImplementation(async () => ({ turns, head: 0 }) as never);
    const { result } = renderHook(() => useChat());
    await act(async () => void (await result.current.openConversation('a')));
    const say = (payload: object) => act(async () => send({ kind: 'chats.synced', payload, ts: 1, sequence: null, conversation_id: null, turn_id: null }));

    lists.mockClear();
    history.mockClear();
    await say({ chats: ['b'], gone: [], list: true });
    expect(lists).toHaveBeenCalled();
    expect(history).not.toHaveBeenCalled();
    turns = [turn('t1'), turn('t2')];
    await say({ chats: ['a'], gone: [], list: true });
    await waitFor(() => expect(result.current.state.turns.map((t) => t.id)).toEqual(['t1', 't2']));

    turns = [turn('t1'), turn('t2'), turn('t3', 'streaming')];
    await act(async () => void (await result.current.openConversation('a')));
    history.mockClear();
    await say({ chats: ['a'], gone: [], list: true });
    expect(history).not.toHaveBeenCalled();

    list = [{ id: 'b', turn_count: 1 }];
    turns = [turn('t9')];
    const memories = vi.fn();
    window.addEventListener('pnx:memories', memories, { once: true });
    await say({ chats: [], gone: ['a'], list: true, memory: true });
    expect(memories).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(result.current.state.id).toBe('b'));
  });
});
