/* What is left to do as beads on a thread (Poured and Liquid): the same list and the same things to do as where things
   are flat, shown at once and put right when it is refused. */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { LibraryTabs } from '../src/app/App';
import { showStyle } from '../src/app/appStyle';
import { doneThisWeek, lean, short, sideOf, weekSaid, whereIs, FILL } from '../src/app/todo/thread';
import { TodoView } from '../src/app/views/TodoView';
import { api, type Todo } from '../src/lib/crs';

vi.mock('../src/app/liquid/engine', () => ({ SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => true, liquid: () => ({ ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }), polish: () => true, thinking: () => true }));
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;

const make = (id: number, text: string, state: Todo['state'] = 'open'): Todo => ({ id, text, state, why: null, conversation_id: null, created_at: Date.now(), changed_at: Date.now() }) as Todo;
let kept: Todo[] = [];
const list = () => ({ open: kept.filter((t) => t.state === 'open'), settled: kept.filter((t) => t.state !== 'open') });
beforeEach(() => {
  kept = [make(1, 'Book the van'), make(2, 'Buy boxes'), make(3, 'Return the keys')];
  vi.spyOn(api, 'settings').mockResolvedValue({ stored: { 'look.style': 'liquid' } } as never);
  vi.spyOn(api, 'todos').mockImplementation(async () => list());
  vi.spyOn(api, 'changeTodo').mockImplementation((async (id: number, change: { state: Todo['state'] }) => { kept = kept.map((t) => (t.id === id ? { ...t, state: change.state, changed_at: Date.now() } : t)); return list(); }) as never);
  showStyle('liquid');
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); act(() => showStyle('flat')); localStorage.clear(); });
const open = async () => { render(<PrimnoxFluentProvider><TodoView /></PrimnoxFluentProvider>); await screen.findByRole('checkbox', { name: 'Book the van' }); };
const box = (name: string) => screen.getByRole('checkbox', { name });

it('is ticked at once, says so, and comes back with Undo', async () => {
  await open();
  // The count comes a moment after the rows: on a busy machine it wasn't there yet (2026-12-29).
  expect(await screen.findByText('3 left')).toBeInTheDocument();
  fireEvent.click(box('Book the van'));
  expect(box('Book the van')).toBeChecked();
  expect(screen.getByText('2 left')).toBeInTheDocument();
  expect(screen.getByText('1 done this week')).toBeInTheDocument();
  await waitFor(() => expect(api.changeTodo).toHaveBeenCalledWith(1, { state: 'done' }));
  // Its row closes up once nothing has been ticked for a moment, and it is below with what was done.
  await waitFor(() => expect(screen.queryByRole('checkbox', { name: 'Book the van' })).toBeNull(), { timeout: 3000 });
  expect(within(screen.getByRole('list', { name: 'Done or not needed' })).getByText('Book the van')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Undo: put back Book the van' }));
  expect(box('Book the van')).not.toBeChecked();
  expect(screen.getByText('3 left')).toBeInTheDocument();
  await waitFor(() => expect(kept[0].state).toBe('open'));
});

it('puts it back, and says why, where it is refused', async () => {
  await open();
  vi.mocked(api.changeTodo).mockRejectedValueOnce(new Error('Primnox could not write to the disk.'));
  fireEvent.click(box('Buy boxes'));
  expect(box('Buy boxes')).toBeChecked();
  await waitFor(() => expect(box('Buy boxes')).not.toBeChecked());
  expect(screen.getByRole('alert')).toHaveTextContent('“Buy boxes” is still on your list.');
  expect(screen.getByText('3 left')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^Undo/ })).toBeNull();
});

it('sends them one at a time, however quickly they are ticked, and the last word on each one counts', async () => {
  await open();
  let answer: (() => void)[] = [];
  const real = vi.mocked(api.changeTodo).getMockImplementation()!;
  vi.mocked(api.changeTodo).mockImplementation(((id: number, c: never) => new Promise((done) => { answer.push(() => done(real(id, c) as never)); })) as never);
  fireEvent.click(box('Book the van'));
  fireEvent.click(box('Buy boxes'));
  fireEvent.click(box('Book the van')); // no, it isn't
  await waitFor(() => expect(answer).toHaveLength(1));
  for (let i = 0; i < 3; i++) { await waitFor(() => expect(answer).toHaveLength(1)); const go = answer[0]; answer = []; await act(async () => go()); }
  expect(kept.map((t) => t.state)).toEqual(['open', 'done', 'open']);
  expect(box('Book the van')).not.toBeChecked();
});

it('says so when there is nothing left, and when there never was anything', async () => {
  kept = [make(1, 'Book the van')];
  await open();
  fireEvent.click(box('Book the van'));
  expect(await screen.findByText('All done', undefined, { timeout: 3000 })).toBeInTheDocument();
  cleanup();
  kept = [];
  render(<PrimnoxFluentProvider><TodoView /></PrimnoxFluentProvider>);
  expect(await screen.findByText('Nothing to do')).toBeInTheDocument();
});

it('hangs straight where it is wide, and falls from the bead to the pool', () => {
  const beads = [{ id: 1, y: 20, r: 12 }, { id: 2, y: 70, r: 12 }, { id: 3, y: 320, r: 12 }];
  // Close ones: straight. Where it leaves a bead: straight. Half way down a long stretch it leans.
  for (let y = 20; y <= 90; y++) expect(lean(y, beads)).toBe(0);
  expect(Math.max(...Array.from({ length: 200 }, (_, i) => Math.abs(lean(100 + i, beads))))).toBeGreaterThan(3);
  const run = { id: 1, way: 'down' as const, born: 0, time: 500 };
  expect(whereIs(run, 20, 400, FILL / 2)).toMatchObject({ y: 20, on: false, fill: 0.5 });
  expect(whereIs(run, 20, 400, FILL + 500)).toMatchObject({ y: 400, on: false });
});

it('counts the week from Sunday, never more than it was told of, and names a long one shortly', () => {
  const now = new Date(2026, 11, 24, 12); // a Thursday
  const at = (d: number, state: Todo['state'] = 'done') => ({ ...make(d, 'x', state), changed_at: new Date(2026, 11, d, 9).getTime() });
  expect(doneThisWeek([at(24), at(20), at(19), at(23, 'dropped')], now)).toEqual({ n: 2, more: false });
  expect(weekSaid(doneThisWeek(Array.from({ length: 50 }, () => at(23)), now))).toBe('At least 50 done this week');
  expect(short('x'.repeat(300)).length).toBe(61);
  expect(sideOf(['שלום עולם', 'اتصل بالبنك', 'Bank'])).toBe('rtl');
});

it('lets every part of the Library be got to in a narrow window', () => {
  const seen = vi.fn();
  HTMLElement.prototype.scrollIntoView = seen;
  render(<PrimnoxFluentProvider><LibraryTabs active={'todo' as never} onSelect={() => undefined} /></PrimnoxFluentProvider>);
  expect(screen.getByRole('tablist', { name: 'Library' }).style.overflowX).toBe('auto');
  expect(seen.mock.contexts[0]).toBe(screen.getByRole('tab', { name: 'To do' }));
});
