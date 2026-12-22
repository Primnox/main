import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, expect, it, vi } from 'vitest';
import { GlobalSearch } from '../src/app/GlobalSearch';
import { api } from '../src/lib/crs';
import { marksIn, matcher, searchTerms } from '../src/lib/searchWords';

afterEach(() => vi.restoreAllMocks());

it('looks for every word, and for a quoted phrase exactly, as the backend does', () => {
  expect(searchTerms('Zebra  “big invoice” zebra')).toEqual(['zebra', 'big invoice']);
  const has = matcher('invoice zebra');
  expect([has('The zebra invoice'), has('A zebra'), has(undefined)]).toEqual([true, false, false]);
  expect(matcher('"zebra invoice"')('invoice zebra')).toBe(false);
  expect(matcher(' ')('anything')).toBe(false);
});

it('marks the line as typed where it is there, else each word', () => {
  const marked = (t: string, q: string) => marksIn(t, q).map(([a, b]) => t.slice(a, b));
  expect(marked('A Zebra Invoice, zebra', 'zebra invoice')).toEqual(['Zebra Invoice']);
  expect(marked('Invoice for the zebra', 'zebra invoice')).toEqual(['Invoice', 'zebra']);
  expect(marked('banana', 'an ana')).toEqual(['ana']);
  expect(marked('İ zebra', 'zebra')).toEqual([]);
});

it('finds a file by what is in it, and shows the words', async () => {
  vi.spyOn(api, 'assets').mockResolvedValue({ assets: [] });
  vi.spyOn(api, 'workspaces').mockResolvedValue({ workspaces: [] });
  vi.spyOn(api, 'memories').mockResolvedValue({ memories: [], stats: { total: 0, forgotten: 0, by_category: {} }, categories: [] });
  vi.spyOn(api, 'search').mockResolvedValue({
    conversations: [], documents: [],
    files: [{ id: 'asset_1', name: 'report.pdf', kind: 'pdf', created_at: 1, snippet: 'forty numbat counted' }],
  });
  render(
    <PrimnoxFluentProvider>
      <GlobalSearch open onClose={() => {}} conversations={[]} folders={[]} onOpenConversation={() => {}} onOpenDocument={() => {}} onNavigate={() => {}} />
    </PrimnoxFluentProvider>,
  );
  await userEvent.type(screen.getByRole('searchbox', { name: /Search chats/ }), 'numbat forty');
  const row = await screen.findByRole('option', { name: /report\.pdf/ });
  expect([...row.querySelectorAll('mark')].map((m) => m.textContent)).toEqual(['forty', 'numbat']);
});
