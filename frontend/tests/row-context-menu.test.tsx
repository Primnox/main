/* A right-click on a chat in the rail opens that chat's menu — the same one
 * as its "…" button — without opening the chat, and Escape shuts it the
 * first time. (In the browser a title tooltip left open under the pointer
 * took that first Escape; jsdom measures no overflow, so it never opens
 * here and that half was checked in Chromium.) */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { RecentsPanel } from '../src/app/RecentsPanel';
import type { ChatApi } from '../src/app/data/useChat';

const now = new Date().toISOString();
const chat = {
  conversations: [
    { id: 'a', title: 'Trip plan', updated_at: now },
    { id: 'b', title: 'Budget', updated_at: now },
  ],
  folders: [],
  conversationsLoaded: true,
  listError: null,
  refreshList: vi.fn(),
  setPinned: vi.fn(async () => {}),
  renameConversation: vi.fn(async () => {}),
  moveToFolder: vi.fn(async () => {}),
  archiveConversation: vi.fn(async () => {}),
  deleteConversation: vi.fn(async () => {}),
  createFolder: vi.fn(async () => {}),
} as unknown as ChatApi;

describe('chat row context menu', () => {
  it('opens the row menu on right-click, not the chat, and Escape closes it', async () => {
    const onOpen = vi.fn();
    render(
      <PrimnoxFluentProvider>
        <RecentsPanel chat={chat} activeConversationId="a" onOpen={onOpen} onIncognito={() => {}} />
      </PrimnoxFluentProvider>,
    );
    fireEvent.contextMenu(screen.getByText('Budget'), { clientX: 40, clientY: 80 });
    expect(await screen.findByRole('menuitem', { name: 'Rename' })).toBeTruthy();
    expect(onOpen).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('menuitem', { name: 'Pin' }));
    expect(chat.setPinned).toHaveBeenCalledWith('b', true);
    await waitFor(() => expect(screen.queryByRole('menuitem')).toBeNull());

    fireEvent.contextMenu(screen.getByText('Trip plan'), { clientX: 40, clientY: 50 });
    const rename = await screen.findByRole('menuitem', { name: 'Rename' });
    fireEvent.keyDown(rename, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('menuitem')).toBeNull());
  });
});
