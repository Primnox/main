/* What is known as circles round you (Poured and Liquid): where they go at every size, and that everything a row can do
   is there. Flat keeps its list. */
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, expect, it, vi } from 'vitest';
import { showStyle } from '../src/app/appStyle';
import { around, coloursOf, inOrder, kindsOf, roomFor } from '../src/app/memory/around';
import { MemoryView } from '../src/app/views/MemoryView';
import { api } from '../src/lib/crs';

vi.mock('../src/app/liquid/engine', () => ({ SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => true, liquid: () => ({ ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }), polish: () => true, thinking: () => true }));
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;

const row = (id: string, text: string, about: { id: string; name: string; link?: string }[] = [], category = 'personal') => ({ id, text, category, about: about.map((a) => ({ type: 'person', link: '', ...a })), provenance: 'explicit', conversation_id: null, created_at: 1, updated_at: 1 });
const SHOP = { id: 'F2', name: 'The bakery', link: 'my business' };
const MEERA = { id: 'F3', name: 'Meera', link: 'my sister' };
const TWO = [row('m1', 'The user drinks filter coffee'), row('m2', 'Closed on Sundays', [SHOP]), row('m3', 'Meera helps on Tuesday', [SHOP, MEERA])];
let rows = TWO;
afterEach(() => { cleanup(); vi.restoreAllMocks(); act(() => showStyle('flat')); localStorage.clear(); rows = TWO; });
const open = async (style: 'flat' | 'poured' | 'liquid', some = TWO) => {
  rows = some;
  vi.spyOn(api, 'settings').mockResolvedValue({ stored: { 'look.style': style } } as never);
  vi.spyOn(api, 'memories').mockImplementation(async (q = '') => ({ memories: rows.filter((r) => r.text.toLowerCase().includes(q.toLowerCase())), stats: { total: rows.length, forgotten: 0 }, categories: [] }) as never);
  vi.spyOn(api, 'organisedMemory').mockResolvedValue({ actions: [] } as never);
  vi.spyOn(api, 'tunables').mockResolvedValue({ tunables: [] } as never);
  showStyle(style);
  render(<PrimnoxFluentProvider><MemoryView /></PrimnoxFluentProvider>);
  await screen.findByText('Closed on Sundays');
};
const balls = () => screen.queryAllByRole('tab').map((t) => t.getAttribute('aria-label')).filter((l) => l && /thing/.test(l));

it('never lays one on another, over the edge, or too small to press, from 320 to 2000 px', () => {
  const names = ['People', 'Work', 'Preference', 'Side project', 'परिवार', 'Uncategorisedthingsofallkinds', 'Food', 'Other'];
  for (const counts of [[400, 60, 20, 10, 5, 2, 1, 1], Array(8).fill(1)]) for (let w = 288; w <= 2000; w += w < 600 ? 12 : 200) for (let n = 1; n <= roomFor(w); n++) for (const scale of [1, 1.3]) {
    const a = around(names.slice(0, n).map((label, i) => ({ label, count: counts[i] })), w, scale);
    const all = [a.you, ...a.balls];
    const wrong = all.some((b, i) => b.x - b.r < 0 || b.x + b.r > w || b.y - b.r < 0 || b.y + b.r > a.h || b.r < 22 || all.some((o, j) => j > i && Math.hypot(b.x - o.x, b.y - o.y) < b.r + o.r + 4));
    expect(wrong, `${n} at ${w}, ${scale}`).toBe(false);
  }
});

it('goes by who and what it is about, with you in the middle', () => {
  const { you, rest } = kindsOf([...TWO, row('m4', 'Invoices go out on Friday', [], 'work'), row('m5', 'Nameless', [{ id: 'F9', name: ' ' }])]);
  expect(you.rows.map((m) => m.id)).toEqual(['m1', 'm5']);
  // One about both is with both. One never filed goes by the older sorting.
  expect(rest.map((k) => [k.label, k.count])).toEqual([['The bakery', 2], ['Meera', 1], ['Work', 1]]);
  // Two of one name are told apart by what they are to you, and are two.
  const sams = kindsOf([row('a', 'x', [{ id: 'F4', name: 'Sam', link: 'my boss' }]), row('b', 'y', [{ id: 'F5', name: 'Sam', link: 'my cousin' }])]).rest;
  expect(sams.map((k) => k.label)).toEqual(['Sam, boss', 'Sam, cousin']);
});

it('puts the smallest of many together and loses none', () => {
  const many = Array.from({ length: 14 }, (_, i) => Array.from({ length: 14 - i }, (_, k) => row(`${i}.${k}`, 'x', [{ id: `F${i + 2}`, name: `Name ${i}` }]))).flat();
  const shown = inOrder(kindsOf(many).rest, 8);
  expect(shown).toHaveLength(8);
  expect(shown[0].label).toBe('Name 0');
  expect(shown[7].label).toBe('Others');
  expect(shown.reduce((n, k) => n + k.rows.length, 0)).toBe(many.length);
  // One about two of the small ones is one thing there.
  const both = [...many, row('two', 'x', [{ id: 'F14', name: 'Name 12' }, { id: 'F15', name: 'Name 13' }])];
  expect(inOrder(kindsOf(both).rest, 8)[7].count).toBe(shown[7].count + 1);
  expect(new Set(coloursOf(['a', 'b', 'c', 'd', 'e'])).size).toBe(5);
});

it('is the list, as it was, where things are flat', async () => {
  await open('flat');
  expect(balls()).toEqual([]);
  expect(screen.queryByRole('group', { name: 'Show as' })).toBeNull();
  expect(screen.getByRole('button', { name: 'Forget: You drink filter coffee' })).toBeInTheDocument();
});

it('shows one at a time, picked with a press or an arrow, and the list on asking', async () => {
  await open('poured');
  expect(balls()).toEqual(['You, 1 thing', 'The bakery, 2 things', 'Meera, 1 thing']);
  // The one most is known about is open at first. What it is to you is said as you would say it.
  expect(screen.getByText('Your business · 2 things I know')).toBeInTheDocument();
  expect(screen.queryByText('You drink filter coffee')).toBeNull();
  fireEvent.keyDown(screen.getByRole('tab', { name: 'The bakery, 2 things' }), { key: 'ArrowLeft' });
  expect(screen.getByRole('tab', { name: 'You, 1 thing' })).toHaveFocus();
  expect(screen.getByRole('button', { name: 'Change: You drink filter coffee' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'List' }));
  expect(balls()).toEqual([]);
  expect(screen.getByText('Closed on Sundays')).toBeInTheDocument();
  expect(localStorage.getItem('primnox.memoryAs')).toBe('list');
});

it('is dark words on the colour, whatever the app is in', async () => {
  await open('liquid');
  const panel = screen.getByRole('tabpanel', { name: 'The bakery' });
  expect(panel.style.color).toBe('rgb(12, 12, 20)');
});

it('is one drop, and what is about you, where nobody else is known', async () => {
  await open('liquid', [row('m1', 'The user drinks filter coffee'), row('m2', 'Closed on Sundays')]);
  expect(balls()).toEqual(['You, 2 things']);
  expect(screen.getByText('2 things I know about you')).toBeInTheDocument();
});

it('stays where it was when the last about somebody is forgotten, with a way back and the keyboard on it', async () => {
  await open('liquid');
  vi.spyOn(api, 'forgetMemory').mockImplementation(async () => { rows = rows.filter((r) => r.id !== 'm3'); return {} as never; });
  fireEvent.click(screen.getByRole('tab', { name: 'Meera, 1 thing' }));
  const forget = screen.getByRole('button', { name: 'Forget: Meera helps on Tuesday' });
  forget.focus();
  fireEvent.click(forget);
  expect(await screen.findByText(/Nothing is kept here now/)).toBeInTheDocument();
  await waitFor(() => expect(balls()).toEqual(['You, 1 thing', 'The bakery, 1 thing']));
  await waitFor(() => expect(screen.getByRole('button', { name: 'Undo' })).toHaveFocus());
});
