/* Projects in Poured and Liquid: a wall of tiles, and the page a tile becomes. Flat is the list it was. */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { showStyle } from '../src/app/appStyle';
import { drawingFor, forgetProjectColours, plan, projectColours, projectsOf, TILES } from '../src/app/projects/project';
import { ProjectsView } from '../src/app/views/ProjectsView';

vi.mock('../src/app/liquid/engine', () => ({
  SIDE: 14, POUR: 1250, above: (d: number) => d * 2, canPour: () => true,
  liquid: () => ({ ok: true, resize() {}, touch() {}, rest() {}, again() {}, stop() {} }), thinking: () => true, polish: () => true,
}));
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.CSS ??= {} as never;
CSS.escape ??= (s: string) => s;

afterEach(() => { cleanup(); act(() => showStyle('flat')); localStorage.clear(); forgetProjectColours(); vi.unstubAllGlobals(); });
const chats = (folder: string, n: number, at = 1000) => Array.from({ length: n }, (_, i) => ({ id: `${folder}-${i}`, title: `Chat ${i}`, folder_id: folder, turn_count: 1, updated_at: at - i }));
const show = (over: Record<string, unknown> = {}, style: 'flat' | 'liquid' = 'liquid') => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ stored: { 'look.style': style } }))));
  act(() => showStyle(style));
  const chat = { folders: [], conversations: [], conversationsLoaded: true, listError: null, refreshList: vi.fn(async () => []), deleteFolder: vi.fn(async () => {}), renameFolder: vi.fn(async () => {}), setFolderInstructions: vi.fn(async () => {}), setFolderMemoryOff: vi.fn(async () => {}), moveToFolder: vi.fn(async () => {}), createFolder: vi.fn(), ...over };
  render(<PrimnoxFluentProvider><ProjectsView chat={chat as never} onOpenConversation={() => {}} onNewChat={() => {}} /></PrimnoxFluentProvider>);
  return chat;
};
const tiles = () => within(screen.getByRole('list', { name: 'Your projects' })).getAllByRole('button').filter((b) => b.dataset.thing);

describe('the wall of projects', () => {
  it('has the one used last first, says what is true of each, and opens it', async () => {
    show({ folders: [{ id: 'a', name: 'Old', conversation_count: 1, memory_off: 1 }, { id: 'b', name: 'Bakery', conversation_count: 900 }, { id: 'c', name: 'Bakery' }], conversations: [...chats('a', 1, 10), ...chats('b', 60, 5000)] });
    expect(tiles().map((t) => t.dataset.thing)).toEqual(['b', 'a', 'c']);
    expect(tiles()[0].getAttribute('aria-label')).toMatch(/^Bakery, 900 chats/);
    expect(tiles()[1].getAttribute('aria-label')).toMatch(/Memory off$/);
    expect(tiles()[2].getAttribute('aria-label')).toBe('Bakery, No chats yet');
    fireEvent.click(tiles()[0]);
    expect(await screen.findByRole('heading', { level: 1, name: 'Bakery' })).toBeTruthy();
    expect(within(screen.getByRole('list', { name: 'Chats in this project' })).getAllByRole('button')).toHaveLength(50);
    fireEvent.click(screen.getByRole('button', { name: /^Show older chats/ }));
    expect(within(screen.getByRole('list', { name: 'Chats in this project' })).getAllByRole('button')).toHaveLength(60);
    fireEvent.click(screen.getByRole('button', { name: 'All projects' }));
    expect(document.activeElement).toBe(tiles()[0]);
  });
  it('lists what is past the tiles, and all of them when asked', () => {
    show({ folders: Array.from({ length: 60 }, (_, i) => ({ id: `f${i}`, name: `Project ${i}`, created_at: i })) });
    expect(tiles()).toHaveLength(TILES);
    const rest = () => within(screen.getByRole('list', { name: 'Earlier' })).getAllByRole('button').filter((b) => b.dataset.thing);
    expect(rest()).toHaveLength(24);
    fireEvent.click(screen.getByRole('button', { name: 'Show 23 more projects' }));
    expect(rest()).toHaveLength(47);
  });
  it('deletes from its menu, after asking', async () => {
    const chat = show({ folders: [{ id: 'a', name: 'Old' }] });
    fireEvent.click(screen.getByRole('button', { name: 'Options for project Old' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Delete project' }));
    expect(chat.deleteFolder).not.toHaveBeenCalled();
    fireEvent.click(await screen.findByRole('button', { name: 'Delete project' }));
    await waitFor(() => expect(chat.deleteFolder).toHaveBeenCalledWith('a'));
  });
  it('says it is loading, that it failed, or that there are none', () => {
    show({ conversationsLoaded: false });
    expect(screen.getByRole('status', { name: 'Loading your projects' })).toBeTruthy();
    cleanup();
    const chat = show({ conversationsLoaded: false, listError: 'Primnox can’t be reached.' });
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(chat.refreshList).toHaveBeenCalled();
    cleanup();
    show();
    expect(screen.getByText('No projects yet')).toBeTruthy();
  });
  it('is the old list when flat', () => {
    show({ folders: [{ id: 'a', name: 'Old', conversation_count: 2 }] }, 'flat');
    expect(document.querySelector('.pnx-wall')).toBeNull();
    expect(screen.getByText('2 conversations')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Old options' })).toBeTruthy();
  });
});

describe('what a tile is made from', () => {
  it('leaves no hole in the wall, however many there are', () => {
    for (let n = 1; n <= TILES; n += 1) {
      const p = plan(n);
      expect(p).toHaveLength(n);
      expect(p.reduce((a, x) => a + x.span * x.rows, 0) % 12).toBe(0);
    }
  });
  it('keeps a colour for good, and shares them out', () => {
    const first = projectColours(['a', 'b', 'c', 'd', 'e']);
    expect(new Set(first.values()).size).toBe(5);
    forgetProjectColours();
    expect(projectColours(['z', 'c', 'a']).get('c')).toBe(first.get('c'));
  });
  it('draws what its name or its chats are about, and guesses nothing else', () => {
    const of = (name: string, tile?: string) => drawingFor({ name, chats: tile ? [{ id: 'x', title: '', tile: { headline: 'Some words', drawing: tile } }] : [] });
    expect([of('The bakery'), of('Goa trip'), of('Guitar'), of('Second semester')]).toEqual(['shopping', 'travel', 'music', 'study']);
    expect(of('Goa', 'travel')).toBe('travel');
    expect([of('🎂🎂'), of('गोवा'), of('مشروع'), of('x'.repeat(120)), of('')]).toEqual([null, null, null, null, null]);
  });
  it('does not count chats nobody has written in', () => {
    const [p] = projectsOf([{ id: 'a', name: 'A', conversation_count: 2 }], [{ id: '1', title: 'New Chat', folder_id: 'a', turn_count: 0 }, { id: '2', title: 'Real', folder_id: 'a', turn_count: 3, updated_at: 5 }]);
    expect([p.count, p.chats.length]).toEqual([1, 1]);
  });
});
