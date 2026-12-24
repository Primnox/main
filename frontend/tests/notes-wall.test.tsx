/* Notes with none open: a wall of tiles in Poured and Liquid, the list in Flat. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { useState } from 'react';
import { afterEach, expect, it, vi } from 'vitest';
import { showStyle } from '../src/app/appStyle';
import { glimpse } from '../src/app/notes/glimpse';
import { NotesView } from '../src/app/views/NotesView';
import { api } from '../src/lib/crs';

vi.mock('../src/app/liquid/engine', () => ({ SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => true, liquid: () => ({ ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }), thinking: () => true, polish: () => true }));
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
afterEach(() => { cleanup(); act(() => showStyle('flat')); vi.restoreAllMocks(); localStorage.clear(); });
function Host() { const [id, setId] = useState<string | null>(null); return <NotesView selectedId={id} onSelect={setId} />; }
const show = async (n: number, start = '- [x] Fix the door\n- [ ] **Rent**') => {
  vi.spyOn(api, 'settings').mockReturnValue(new Promise(() => {}) as never);
  vi.spyOn(api, 'workspace').mockResolvedValue({ id: 'n0', title: 'Note 0', kind: 'markdown', files: { 'note.md': start }, versions: [], current_version: 1, version: 1 } as never);
  vi.spyOn(api, 'workspaces').mockResolvedValue({ workspaces: Array.from({ length: n }, (_, i) => ({ id: `n${i}`, title: `Note ${i}`, kind: 'markdown', path: 'note.md', files: 1, start, current_version: 1, created_at: 1, updated_at: 1000 - i })) });
  render(<PrimnoxFluentProvider><Host /></PrimnoxFluentProvider>);
  await act(async () => { await new Promise((r) => setTimeout(r, 20)); });
};
it('opens the newest in Flat, with no wall', async () => {
  await show(3);
  expect(document.querySelector('.pnx-jots')).toBeNull();
  expect(document.querySelector('[aria-current="true"]')?.textContent).toContain('Note 0');
});
it('has every one of three hundred, opens one, and comes back to it', async () => {
  act(() => showStyle('liquid'));
  await show(300);
  expect(document.querySelectorAll('[data-note]')).toHaveLength(300);
  expect(document.querySelectorAll('.pnx-jot')).toHaveLength(14);
  expect(document.querySelector('.pnx-jot')!.textContent).not.toMatch(/[*#[\]]/);
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Note 0' })); });
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'All notes' })); });
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Note 0' }));
});
it('says when nothing matches', async () => {
  act(() => showStyle('poured'));
  await show(2);
  await act(async () => { fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'zebra' } }); });
  expect(screen.getByText('No notes match "zebra".')).toBeTruthy();
});
it('reads a beginning without its marks', () => {
  const said = (md: string, cut = false) => glimpse(md, 'T', cut).lines.map((l) => l.text);
  expect(said('# T\n\nSome **bold** and _soft_ words')).toEqual(['Some bold and soft words']);
  expect(said('| A | B |\n|--|--|\n| 1 | 2 |')).toEqual(['A table: A, B']);
  expect(said('```mermaid\ngraph TD\n```')).toEqual(['A diagram']);
  expect(said('```python\nx=1\n```')).toEqual(['Code in Python']);
  expect(said('![Dusk](data:image/png;base64,AAAA', true)).toEqual(['A picture: Dusk']);
  expect(said('')).toEqual([]);
});
