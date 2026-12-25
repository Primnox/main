/* A file dropped on Files is uploaded in Poured and Liquid. In Flat the page is as it was: it takes no drop. */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, expect, it, vi } from 'vitest';
import { showStyle } from '../src/app/appStyle';
import { LibraryView } from '../src/app/views/LibraryView';
import { api } from '../src/lib/crs';

vi.mock('../src/app/liquid/engine', () => ({ SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => true, polish: () => true, thinking: () => true, liquid: () => ({ ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }) }));
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
afterEach(() => { act(() => showStyle('flat')); vi.restoreAllMocks(); localStorage.clear(); });

const asset = { id: 'f1', original_name: 'lease.pdf', kind: 'pdf', bytes: 9, created_at: Date.now(), source: 'upload' };
const show = async (style: 'flat' | 'poured' | 'liquid') => {
  vi.spyOn(api, 'settings').mockResolvedValue({ stored: { 'look.style': style } } as never);
  vi.spyOn(api, 'assets').mockResolvedValue({ assets: [asset] } as never);
  vi.spyOn(api, 'artifacts').mockResolvedValue({ artifacts: [] } as never);
  const sent = vi.spyOn(api, 'upload').mockResolvedValue({ id: 'f2' } as never);
  act(() => showStyle(style));
  render(<PrimnoxFluentProvider><LibraryView /></PrimnoxFluentProvider>);
  return { sent, page: (await screen.findAllByText(/^lease(\.pdf)?$/))[0] };
};
const dataTransfer = { types: ['Files'], files: [new File(['a'], 'a.txt'), new File(['b'], 'b.txt')], dropEffect: '' };

it.each(['poured', 'liquid'] as const)('takes every file dropped, in %s', async (style) => {
  const { sent, page } = await show(style);
  fireEvent.dragOver(page, { dataTransfer });
  expect(screen.getByText('Drop to add to your files')).toBeTruthy();
  fireEvent.drop(page, { dataTransfer });
  expect(screen.queryByText('Drop to add to your files')).toBeNull();
  await waitFor(() => expect(sent.mock.calls.map(([f]) => f.name)).toEqual(['a.txt', 'b.txt']));
});
it('leaves words being dragged alone', async () => {
  const { page } = await show('poured');
  fireEvent.dragOver(page, { dataTransfer: { types: ['text/plain'], files: [] } });
  expect(screen.queryByText('Drop to add to your files')).toBeNull();
});
it('is as it was in flat', async () => {
  const { sent, page } = await show('flat');
  fireEvent.dragOver(page, { dataTransfer });
  fireEvent.drop(page, { dataTransfer });
  expect([screen.queryByText('Drop to add to your files'), sent.mock.calls.length]).toEqual([null, 0]);
});
