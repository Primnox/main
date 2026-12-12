/* Ctrl+K also runs commands: type what you want and Enter does it. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { GlobalSearch } from '../src/app/GlobalSearch';

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
});
afterEach(() => vi.unstubAllGlobals());

function show(run = vi.fn(), onClose = vi.fn()) {
  render(
    <PrimnoxFluentProvider>
      <GlobalSearch open onClose={onClose} conversations={[]} folders={[]} onOpenConversation={() => {}}
        onOpenDocument={() => {}} onNavigate={() => {}}
        commands={[{ id: 'export-chats', label: 'Export all chats', words: 'download save markdown', run }]} />
    </PrimnoxFluentProvider>,
  );
  return { run, onClose };
}

describe('palette commands', () => {
  it('matches a command by its label or its words, and Enter runs it', async () => {
    const { run, onClose } = show();
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'markdown' } });
    await waitFor(() => expect(screen.getByRole('option', { name: /Export all chats/ })).toBeTruthy());
    fireEvent.keyDown(screen.getByRole('searchbox'), { key: 'Enter' });
    expect(run).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalled();
  });
  it('shows nothing for a command that does not match', async () => {
    show();
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'zzzz' } });
    await waitFor(() => expect(screen.queryByRole('option', { name: /Export all chats/ })).toBeNull());
  });
});
