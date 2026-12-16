/* Several chats can be ticked and deleted together, after one confirmation. */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { RecentsPanel } from '../src/app/RecentsPanel';
import type { ChatApi } from '../src/app/data/useChat';

const now = new Date().toISOString();

describe('deleting several chats', () => {
  it('deletes exactly the ticked ones, and only after confirming', async () => {
    const chat = {
      conversations: [
        { id: 'a', title: 'Trip plan', updated_at: now },
        { id: 'b', title: 'Budget', updated_at: now },
        { id: 'c', title: 'Recipes', updated_at: now },
      ],
      folders: [],
      conversationsLoaded: true,
      listError: null,
      refreshList: vi.fn(),
      deleteConversation: vi.fn(async () => {}),
    } as unknown as ChatApi;
    const onOpen = vi.fn();
    render(
      <PrimnoxFluentProvider>
        <RecentsPanel chat={chat} activeConversationId="a" onOpen={onOpen} onIncognito={() => {}} />
      </PrimnoxFluentProvider>,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Chat list options' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Select chats' }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Select Budget' }));
    fireEvent.click(screen.getByText('Recipes'));
    expect(onOpen).not.toHaveBeenCalled();
    expect(screen.getByText('2 selected')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(chat.deleteConversation).not.toHaveBeenCalled();
    // hidden: in jsdom, which has no layout, Fluent can leave the dialog aria-hidden when a menu
    // closed just before it. Chromium does not (12 of 12 opens, with no pause between clicks).
    const dialog = (await screen.findByText('Delete 2 chats?')).closest<HTMLElement>('[role="dialog"],[role="alertdialog"]')!;
    fireEvent.click(within(dialog).getByRole('button', { name: 'Delete', hidden: true }));
    await waitFor(() => expect(chat.deleteConversation).toHaveBeenCalledTimes(2));
    expect(vi.mocked(chat.deleteConversation).mock.calls.map((c) => c[0]).sort()).toEqual(['b', 'c']);
    expect(screen.queryByRole('checkbox')).toBeNull();
  });
});

describe('a long chat list', () => {
  it('is drawn a page at a time, with the rest one click away', () => {
    const chat = {
      conversations: Array.from({ length: 130 }, (_, i) => ({ id: `c${i}`, title: `Chat ${i}`, updated_at: now })),
      folders: [],
      conversationsLoaded: true,
      listError: null,
      refreshList: vi.fn(),
    } as unknown as ChatApi;
    render(
      <PrimnoxFluentProvider>
        <RecentsPanel chat={chat} activeConversationId="c0" onOpen={() => {}} onIncognito={() => {}} />
      </PrimnoxFluentProvider>,
    );
    expect(screen.queryByText('Chat 120')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Show older chats (30)' }));
    expect(screen.getByText('Chat 120')).toBeTruthy();
  });
});
