/* Files on a shelf (Poured and Liquid): where each stands, how it moves, and that all the list can do is there. */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { showStyle } from '../src/app/appStyle';
import { Flip, inPage, landing, spot } from '../src/app/files/flip';
import { shelfItems } from '../src/app/files/shelfItems';
import { LibraryView } from '../src/app/views/LibraryView';
import { api, type ArtifactRow, type AssetRow } from '../src/lib/crs';

vi.mock('../src/app/liquid/engine', () => ({ SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => true, polish: () => true, thinking: () => true, liquid: () => ({ ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }) }));
vi.mock('../src/lib/motionPrefs', () => ({ prefersReducedMotion: () => true, scrollBehavior: () => 'auto' }));
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;

const T = Date.now();
const file = (n: number, name: string, kind = 'archive'): AssetRow => ({ id: `f${n}`, original_name: name, kind, bytes: 2048, created_at: T - n * 1000, source: 'upload', status: 'ready' }) as never;
const made: ArtifactRow = { id: 'a1', conversation_id: 'c1', conversation_title: 'The menu', title: 'Price list', kind: 'mermaid', language: null, current_version: 2, bytes: 9, created_at: T, updated_at: T - 1500 };
let files: AssetRow[] = [];
beforeEach(() => {
  files = [file(1, 'One.zip'), file(2, 'Two.zip'), file(3, 'Three.zip')];
  vi.spyOn(api, 'settings').mockResolvedValue({ stored: { 'look.style': 'poured' } } as never);
  vi.spyOn(api, 'assets').mockImplementation(async () => ({ assets: files }));
  vi.spyOn(api, 'artifacts').mockResolvedValue({ artifacts: [made] } as never);
  showStyle('poured');
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); act(() => showStyle('flat')); localStorage.clear(); });
const onChat = vi.fn();
const open = async () => { render(<PrimnoxFluentProvider><LibraryView onOpenArtifact={onChat} /></PrimnoxFluentProvider>); return screen.findByRole('listbox', { name: 'Files' }); };
const middle = () => screen.getByRole('option', { selected: true }).getAttribute('aria-label');

it('has what was uploaded and what Primnox made as one row, newest first', async () => {
  await open();
  expect(screen.getAllByRole('option').map((o) => o.getAttribute('aria-label')!.split(',')[0])).toEqual(['One.zip', 'Price list', 'Two.zip', 'Three.zip']);
  expect(screen.getByRole('heading', { level: 2 })).toHaveTextContent('One');
  expect(screen.getByText(/Archive · 2 KB · Uploaded today/)).toBeInTheDocument();
});

it('is gone through with the keys, and Enter opens the middle one', async () => {
  const shelf = await open();
  fireEvent.keyDown(shelf, { key: 'ArrowLeft' });
  expect(middle()).toMatch(/^One/);
  fireEvent.keyDown(shelf, { key: 'End' });
  expect(middle()).toMatch(/^Three/);
  expect(shelf.getAttribute('aria-activedescendant')).toBe(screen.getByRole('option', { selected: true }).id);
  fireEvent.keyDown(shelf, { key: 'ArrowLeft' });
  fireEvent.keyDown(shelf, { key: 'Enter' });
  expect(within(await screen.findByRole('dialog')).getAllByText('Two.zip').length).toBeGreaterThan(0);
});

it('brings one at the side to the middle, and opens it at the second press', async () => {
  await open();
  fireEvent.click(screen.getByRole('option', { name: /^Two/ }));
  expect(middle()).toMatch(/^Two/);
  expect(screen.queryByRole('dialog')).toBeNull();
  fireEvent.click(screen.getByRole('option', { name: /^Two/ }));
  expect(await screen.findByRole('dialog')).toBeInTheDocument();
});

it('asks once more before it deletes, and the next one comes into its place', async () => {
  const gone = vi.spyOn(api, 'deleteAsset').mockImplementation(async (id: string) => { files = files.filter((f) => f.id !== id); return { deleted: true } as never; });
  await open();
  fireEvent.click(screen.getByRole('option', { name: /^Two/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
  expect(gone).not.toHaveBeenCalled();
  // Looked away: it is not half pressed any more.
  fireEvent.blur(screen.getByRole('button', { name: 'Delete it for good?' }));
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
  fireEvent.click(screen.getByRole('button', { name: 'Delete it for good?' }));
  await waitFor(() => expect(middle()).toMatch(/^Three/));
  expect(gone).toHaveBeenCalledWith('f2');
});

it('goes to the chat an artifact came from, and stays on the same one when the row changes', async () => {
  await open();
  fireEvent.click(screen.getByRole('option', { name: /^Price list/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Open chat' }));
  expect(onChat).toHaveBeenCalledWith(made);
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search files' }), { target: { value: 'i' } });
  await waitFor(() => expect(screen.getAllByRole('option')).toHaveLength(4));
  fireEvent.change(screen.getByRole('searchbox', { name: 'Search files' }), { target: { value: 'price' } });
  await waitFor(() => expect(screen.getAllByRole('option')).toHaveLength(1));
  expect(middle()).toMatch(/^Price list/);
});

it('is the list on asking, kept, and the first two hundred of many', async () => {
  files = Array.from({ length: 450 }, (_, i) => file(i, `File ${i}.zip`));
  await open();
  // However many there are, only those that can be seen are in the page. A slider goes far.
  expect(screen.getAllByRole('option').length).toBeLessThan(16);
  fireEvent.change(screen.getByRole('slider', { name: 'Go through your files' }), { target: { value: '300' } });
  expect(screen.getByText('301 of 451')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'List' }));
  expect(localStorage.getItem('primnox.filesAs')).toBe('list');
  expect(screen.getAllByRole('row')).toHaveLength(201);
  fireEvent.click(screen.getByRole('button', { name: 'Show 200 more of 450' }));
  expect(screen.getAllByRole('row')).toHaveLength(401);
}, 20_000);

it('stands one in the middle facing you, and the rest closer the further they are', () => {
  expect(spot(0, 300, 2)).toMatchObject({ x: 0, z: -0, turn: -0, seen: 1, shade: 0 });
  expect(spot(1, 300, 2).x).toBeGreaterThan(200);
  expect(spot(2, 300, 2).x - spot(1, 300, 2).x).toBeLessThan(100);
  expect(spot(4, 300, 2).seen).toBe(0);
  expect(inPage(0, 0, 2, 100)).toEqual([0, 3]);
  expect(inPage(50, 54, 2, 100)).toEqual([47, 57]);
});

it('comes to rest where it was thrown to, never past either end, and with no swing', () => {
  expect(landing(3.2, 8, 3, 100)).toBe(4);
  expect(landing(3.1, 1.5, 3, 100)).toBe(4);
  expect(landing(0.3, -40, 1, 100)).toBe(0);
  expect(landing(98, 400, 98, 100)).toBe(99);
  const f = new Flip(() => undefined, () => undefined);
  [f.count, f.to] = [10, 1];
  let far = 0;
  for (let i = 0; i < 200 && f.step(1 / 60); i++) far = Math.max(far, f.pos);
  expect(f.pos).toBe(1);
  expect(far).toBeLessThanOrEqual(1);
});

it('names a file without its ending, but for one that would be left with none', () => {
  const [a, b] = shelfItems([file(1, 'Shop lease.docx', 'docx'), file(2, '.env', 'code')], []);
  expect([a.title, a.kind, b.title]).toEqual(['Shop lease', 'Word', '.env']);
  // Too large to make a picture of: its colour, its drawing and its name.
  expect(shelfItems([{ ...file(1, 'Year.xlsx', 'xlsx'), bytes: 40 * 1024 * 1024 }], [])[0].shows).toBeNull();
});
