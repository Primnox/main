/* The composer says when the engine has gone, after a short grace so a launch
 * or a quick reconnect doesn't flash it, and the key hint comes back after. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { emptyState, emptyTurn, type ConversationState } from '../src/lib/crs';
import { ChatView, OFFLINE_GRACE_MS } from '../src/app/views/ChatView';

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
});
afterEach(() => vi.unstubAllGlobals());

const noop = () => {};
const props = {
  conversationTitle: 'Chat', onSend: vi.fn(async () => {}), onCancel: vi.fn(async () => {}), onRetry: vi.fn(async () => {}),
  onOpenSearch: noop, onOpenMemory: noop, contextOpen: false, onToggleContext: noop, onResume: noop, onEndIncognito: noop,
  onManageModels: noop, onRenameConversation: async () => {}, onStartIncognito: noop, onDeleteConversation: noop,
  railCollapsed: false, onExpandRail: noop, onOpenToolSettings: noop,
};
const at = (connected: boolean): ConversationState => ({
  ...emptyState(), id: 'c1', turns: [{ ...emptyTurn('t1', 'hi', Date.now()), status: 'completed' } as never], connected, synced: connected,
});
const view = (s: ConversationState) => <PrimnoxFluentProvider><ChatView state={s} {...props} /></PrimnoxFluentProvider>;

describe('offline notice', () => {
  it('appears after the grace, and the key hint returns on reconnect', async () => {
    const { rerender } = render(view(at(true)));
    expect(screen.getByText(/Enter to send/)).toBeTruthy();
    rerender(view(at(false)));
    expect(screen.queryByText(/Reconnecting/)).toBeNull();
    expect(await screen.findByText(/Reconnecting to Primnox/, {}, { timeout: OFFLINE_GRACE_MS + 1500 })).toBeTruthy();
    expect(screen.queryByText(/Enter to send/)).toBeNull();
    rerender(view(at(true)));
    await waitFor(() => expect(screen.queryByText(/Reconnecting/)).toBeNull());
    expect(screen.getByText(/Enter to send/)).toBeTruthy();
  });
});
