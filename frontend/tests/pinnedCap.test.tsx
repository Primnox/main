/* Twenty pinned chats show; the rest sit behind "Show more". */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { RecentsPanel } from '../src/app/RecentsPanel';
import type { ChatApi } from '../src/app/data/useChat';

const now = new Date().toISOString();
const chat = {
  conversations: Array.from({ length: 23 }, (_, i) => ({ id: `p${i}`, title: `Pin ${i}`, updated_at: now, pinned_at: now })),
  folders: [],
  conversationsLoaded: true,
  listError: null,
  refreshList: vi.fn(),
  setPinned: vi.fn(async () => {}),
} as unknown as ChatApi;

describe('pinned chats', () => {
  it('caps at 20 with Show more, and folds back with Show fewer', () => {
    render(
      <PrimnoxFluentProvider>
        <RecentsPanel chat={chat} activeConversationId={null} onOpen={() => {}} onIncognito={() => {}} />
      </PrimnoxFluentProvider>,
    );
    expect(screen.getAllByText(/^Pin \d+$/)).toHaveLength(20);
    fireEvent.click(screen.getByRole('button', { name: 'Show more (3)' }));
    expect(screen.getAllByText(/^Pin \d+$/)).toHaveLength(23);
    fireEvent.click(screen.getByRole('button', { name: 'Show fewer' }));
    expect(screen.getAllByText(/^Pin \d+$/)).toHaveLength(20);
  });
});
