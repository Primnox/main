/* Ctrl+K offers recent chats before anything is typed, and marks what matched. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { GlobalSearch, Marked } from '../src/app/GlobalSearch';

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
});
afterEach(() => vi.unstubAllGlobals());

const chats = [{ id: 'a', title: 'Fix the login bug' }, { id: 'b', title: 'Plan for today' }];

function show(onOpen = vi.fn()) {
  render(
    <PrimnoxFluentProvider>
      <GlobalSearch open onClose={() => {}} conversations={chats} recent={[chats[1], chats[0]]} folders={[]}
        onOpenConversation={onOpen} onOpenDocument={() => {}} onNavigate={() => {}} />
    </PrimnoxFluentProvider>,
  );
  return onOpen;
}

describe('search', () => {
  it('offers the newest chats before anything is typed, and Enter opens the first', () => {
    const onOpen = show();
    const options = screen.getAllByRole('option');
    expect(options.map((o) => o.textContent)).toEqual(['Plan for today', 'Fix the login bug']);
    fireEvent.keyDown(screen.getByRole('searchbox'), { key: 'Enter' });
    expect(onOpen).toHaveBeenCalledWith('b');
  });

  it('marks the typed words in a result', async () => {
    show();
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'LOGIN' } });
    await waitFor(() => expect(document.querySelector('[role=option] mark')?.textContent).toBe('login'));
  });

  it('marks every occurrence, and leaves text alone when nothing is typed', () => {
    const { container, rerender } = render(<Marked text="a cat and a CAT" query="cat" />);
    expect([...container.querySelectorAll('mark')].map((m) => m.textContent)).toEqual(['cat', 'CAT']);
    rerender(<Marked text="a cat" query="  " />);
    expect(container.querySelector('mark')).toBeNull();
  });
});
