/* Ctrl+K offers recent chats before anything is typed, and marks what matched. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { GlobalSearch, Marked } from '../src/app/GlobalSearch';
import { api } from '../src/lib/crs';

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
    fireEvent.keyDown(screen.getByRole('combobox'), { key: 'Enter' });
    expect(onOpen).toHaveBeenCalledWith('b');
  });

  it('marks the typed words in a result', async () => {
    show();
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'LOGIN' } });
    await waitFor(() => expect(document.querySelector('[role=option] mark')?.textContent).toBe('login'));
  });

  it('marks every occurrence, and leaves text alone when nothing is typed', () => {
    const { container, rerender } = render(<Marked text="a cat and a CAT" query="cat" />);
    expect([...container.querySelectorAll('mark')].map((m) => m.textContent)).toEqual(['cat', 'CAT']);
    rerender(<Marked text="a cat" query="  " />);
    expect(container.querySelector('mark')).toBeNull();
  });

  describe('Code sessions', () => {
    const work = [
      { id: 's1', title: 'Add a size guide', folder: 'C:\\work\\shop-website', turn_count: 2 },
      { id: 's2', title: 'Export to Excel', folder: 'C:\\work\\budget-app', turn_count: 1 },
      { id: 's3', title: 'New Chat', folder: 'C:\\work\\empty', turn_count: 0 },
    ];
    const ask = (inCode: boolean, onOpenCode?: (id: string) => void) => {
      vi.spyOn(api, 'codeSessions').mockResolvedValue({ sessions: work } as never);
      vi.spyOn(api, 'searchCodeSessions').mockResolvedValue({ results: [{ id: 's2', title: 'Export to Excel', folder: 'C:\\work\\budget-app', updated_at: 1, archived: false, snippet: 'the totals row was wrong', role: 'user' }] });
      render(
        <PrimnoxFluentProvider>
          <GlobalSearch open onClose={() => {}} conversations={chats} recent={chats} folders={[]} inCode={inCode} onOpenCode={onOpenCode}
            onOpenConversation={() => {}} onOpenDocument={() => {}} onNavigate={() => {}} />
        </PrimnoxFluentProvider>,
      );
    };
    afterEach(() => vi.restoreAllMocks());

    it('come first when asked from Code, and one opens', async () => {
      const opened = vi.fn();
      ask(true, opened);
      await waitFor(() => expect(screen.getAllByRole('option')[0]).toHaveTextContent('Add a size guide'));
      expect(screen.queryByText('empty')).toBeNull();
      fireEvent.keyDown(screen.getByRole('combobox'), { key: 'Enter' });
      expect(opened).toHaveBeenCalledWith('s1');
    });

    it('are found by title, by folder and by what was said in them', async () => {
      ask(false, () => {});
      const box = screen.getByRole('combobox');
      fireEvent.change(box, { target: { value: 'shop' } });
      expect(await screen.findByRole('option', { name: /Add a size guide/ })).toBeInTheDocument();
      fireEvent.change(box, { target: { value: 'totals row' } });
      expect(await screen.findByRole('option', { name: /Export to Excel.*totals row was wrong/ })).toBeInTheDocument();
    });

    it('are left alone where there is no Code', () => {
      ask(true);
      expect(api.codeSessions).not.toHaveBeenCalled();
      expect(screen.getAllByRole('option')).toHaveLength(2);
    });
  });
});
