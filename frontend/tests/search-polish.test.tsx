/* Ctrl+K offers recent chats before anything is typed, and marks what matched. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { GlobalSearch, Marked } from '../src/app/GlobalSearch';
import { api, type FoundMessage } from '../src/lib/crs';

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

  describe('messages, as Discord lists them', () => {
    const hit = (n: number, over: Partial<FoundMessage> = {}): FoundMessage => ({
      turn_id: `t${n}`, role: 'user', text: `Which train number ${n}`, created_at: 1_790_000_000_000 + n, files: [], conversation_id: 'b', title: 'Trip to Hampi', archived: false, folder: null, ...over,
    });
    const all = [hit(1), hit(2, { role: 'assistant', text: 'The night train' }), hit(3, { conversation_id: 's1', title: 'Fix login', folder: 'C:\\work\\shop' }), hit(4)];
    const ask = (total = 60) => {
      const find = vi.spyOn(api, 'searchMessages').mockResolvedValue({ total, offset: 0, results: all });
      vi.spyOn(api, 'codeSessions').mockResolvedValue({ sessions: [{ id: 's1', title: 'Fix login', folder: 'C:\\work\\shop', turn_count: 1 }] } as never);
      vi.spyOn(api, 'memories').mockResolvedValue({ memories: [{ id: 'm', text: 'Riya is a pilot', category: 'people', about: [{ id: 'p1', name: 'Riya', type: 'person', link: 'sister' }, { id: 'x', name: 'Pune', type: 'place', link: '' }] }] } as never);
      const go = vi.fn();
      render(
        <PrimnoxFluentProvider>
          <GlobalSearch open onClose={() => {}} conversations={[{ id: 'b', title: 'Trip to Hampi' }]} recent={[]} folders={[{ id: 'f', name: 'Train sets' }]} onOpenCode={() => {}} onOpenMessage={go}
            onOpenConversation={() => {}} onOpenDocument={() => {}} onNavigate={() => {}} />
        </PrimnoxFluentProvider>,
      );
      return { find, go, box: screen.getByRole('combobox') as HTMLInputElement };
    };
    const type = (box: HTMLElement, value: string) => fireEvent.change(box, { target: { value } });
    const tab = (name: RegExp) => screen.findByRole('button', { name });
    afterEach(() => vi.restoreAllMocks());

    it('a word gives each kind a tab with its number, and one kind is looked at by itself', async () => {
      const { box } = ask();
      type(box, 'train');
      expect(await tab(/^Messages 60$/)).toBeInTheDocument();
      expect(await tab(/^Projects 1$/)).toBeInTheDocument();
      fireEvent.click(await tab(/^Projects 1$/));
      expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual(['Train sets']);
      fireEvent.click(await tab(/^All$/));
      fireEvent.click(await screen.findByRole('option', { name: 'See all 60 messages' }));
      expect(await screen.findByRole('group', { name: 'shop · Fix login' })).toBeInTheDocument();
      expect(screen.getAllByRole('option')).toHaveLength(4);
      expect(await tab(/^Projects 1$/)).toBeInTheDocument();
    });

    it('goes to the message itself', async () => {
      const { box, go } = ask(4);
      type(box, 'from:primnox train');
      fireEvent.click(await screen.findByRole('option', { name: /Primnox.*The night train/ }));
      expect(go).toHaveBeenCalledWith(all[1]);
    });

    it('asks with the filters, in the order wanted, a page at a time', async () => {
      const { find, box } = ask();
      type(box, 'in:"Trip to Hampi" from:me has:link train');
      await waitFor(() => expect(find).toHaveBeenLastCalledWith(expect.objectContaining({ q: 'train', who: 'me', places: ['b'], has: ['link'], sort: 'new', offset: 0 })));
      fireEvent.click(await screen.findByRole('button', { name: 'Oldest' }));
      await waitFor(() => expect(find).toHaveBeenLastCalledWith(expect.objectContaining({ sort: 'old' })));
      expect(await screen.findByText('Page 1 of 3')).toBeInTheDocument();
      fireEvent.click(screen.getByRole('button', { name: 'Next' }));
      await waitFor(() => expect(find).toHaveBeenLastCalledWith(expect.objectContaining({ offset: 25 })));
    });

    it('offers what can follow a filter, and Enter puts it in', async () => {
      const { box } = ask();
      fireEvent.click(screen.getByRole('button', { name: 'In' }));
      expect(box.value).toBe('in:');
      await waitFor(() => expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual(['Chatsin:chats', 'Codein:code', 'shopProject', 'Trip to HampiChat', 'Fix loginSession']));
      type(box, 'in:hamp');
      fireEvent.keyDown(box, { key: 'Enter' });
      expect(box.value).toBe('in:"Trip to Hampi" ');
      type(box, 'cake during:last');
      expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual(['Last weekduring:', 'Last monthduring:']);
    });

    it('says which filter it can’t read', async () => {
      const { box } = ask(0);
      type(box, 'before:soon cake');
      expect(await screen.findByText(/“soon” isn’t a day Primnox can read/)).toBeInTheDocument();
      type(box, 'in:nowhere cake');
      expect(await screen.findByText(/No chat, session or project here has that name/)).toBeInTheDocument();
    });

    it('somebody Memory knows is found, and leads to what was said about them', async () => {
      const { box, find } = ask();
      type(box, 'riya');
      const row = await screen.findByRole('option', { name: /Riya.*Your sister/ });
      expect(screen.queryByRole('option', { name: /Pune/ })).toBeNull();
      fireEvent.click(row);
      expect(box.value).toBe('Riya');
      await waitFor(() => expect(find).toHaveBeenLastCalledWith(expect.objectContaining({ q: 'Riya' })));
      expect((await screen.findAllByRole('group', { name: 'Trip to Hampi' })).length).toBeGreaterThan(0);
    });
  });
});
