/* Search in Poured and Liquid: a bead of the thing's own colour, one blob for the chosen row, and the keys keep the choice. */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { showStyle } from '../src/app/appStyle';
import { COLOURS, colourOf } from '../src/app/desk/colours';
import { FILE_COLOUR, GlobalSearch } from '../src/app/GlobalSearch';

beforeEach(() => { vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } }))); });
afterEach(() => { cleanup(); act(() => showStyle('flat')); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

const recent = Array.from({ length: 12 }, (_, i) => ({ id: `c${i}`, title: `Chat ${i}` }));
const show = () => render(<PrimnoxFluentProvider><GlobalSearch open onClose={() => undefined} conversations={recent} recent={recent} folders={[]} onOpenConversation={() => undefined} onOpenDocument={() => undefined} onNavigate={() => undefined} /></PrimnoxFluentProvider>);
const chosen = () => screen.getAllByRole('option').find((o) => o.getAttribute('aria-selected') === 'true')!.textContent;

it('flat has no blob; the other two have one, and say the same words', () => {
  show();
  const words = screen.getAllByRole('option').map((o) => o.textContent);
  expect(document.querySelector('.pnx-liquid')).toBeNull();
  act(() => showStyle('liquid'));
  expect(document.querySelectorAll('.pnx-find .pnx-liquid')).toHaveLength(1);
  expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual(words);
});

it('a chat wears the colour it was given, and one without is grey', () => {
  const given = colourOf('c1');
  act(() => showStyle('poured'));
  show();
  const beads = [...document.querySelectorAll<HTMLElement>('.pnx-find-bead')];
  expect(beads[1].style.getPropertyValue('--pnx-own')).toBe(given);
  expect(beads[0].dataset.own).toBeUndefined();
});

it('the keys bring the chosen row into view, and a resting pointer does not take it back', () => {
  const into = vi.spyOn(Element.prototype, 'scrollIntoView');
  show();
  const box = screen.getByRole('searchbox');
  for (let i = 0; i < 11; i++) fireEvent.keyDown(box, { key: 'ArrowDown' });
  expect(chosen()).toBe('Chat 11');
  expect(into).toHaveBeenCalled();
  fireEvent.mouseEnter(screen.getAllByRole('option')[4]);
  expect(chosen()).toBe('Chat 11');
});

it('a file has the colour of the paper its icon is drawn on', () => {
  for (const [key, colour] of Object.entries(FILE_COLOUR)) {
    expect(COLOURS).toContain(colour);
    expect(readFileSync(resolve(process.cwd(), `public/filetypes/${key}.svg`), 'utf8')).toContain(colour);
  }
});

it('has one pill for Library’s tabs, which comes across from the one before', async () => {
  const { LibraryTabs } = await import('../src/app/App');
  const { act: now } = await import('@testing-library/react');
  now(() => showStyle('liquid'));
  const pill = () => screen.getByRole('tablist', { name: 'Library' }).querySelectorAll('.pnx-liquid');
  const { unmount } = render(<PrimnoxFluentProvider><LibraryTabs active={'notes' as never} onSelect={() => undefined} /></PrimnoxFluentProvider>);
  expect(pill()).toHaveLength(1);
  unmount();
  now(() => showStyle('flat'));
  render(<PrimnoxFluentProvider><LibraryTabs active={'notes' as never} onSelect={() => undefined} /></PrimnoxFluentProvider>);
  expect(pill()).toHaveLength(0);
});

it('has a command first only when its name is being typed', () => {
  const run = vi.fn();
  render(<PrimnoxFluentProvider><GlobalSearch open onClose={() => undefined} conversations={[{ id: 'c1', title: 'Bread prices' }]} recent={[]} folders={[]} commands={[{ id: 'x', label: 'Export all chats', words: 'backup download' , run }, { id: 'n', label: 'New chat', run }]} onOpenConversation={() => undefined} onOpenDocument={() => undefined} onNavigate={() => undefined} /></PrimnoxFluentProvider>);
  const type = (value: string) => { fireEvent.change(screen.getByPlaceholderText(/^Search/), { target: { value } }); return screen.queryAllByRole('option').map((o) => o.textContent!.replace(/Command$/, '')); };
  // One letter is of a hundred things, and the hidden words of a command are looked in from three.
  expect(type('b')).toEqual(['Bread prices']);
  expect(type('e')).toEqual(['Bread prices', 'Export all chats', 'New chat']);
  expect(type('back')).toEqual(['Export all chats']);
  expect(type('exp')[0]).toBe('Export all chats');
  expect(type('ea')[0]).toBe('Bread prices');
});
