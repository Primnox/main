import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest';
import type { CodeTurn } from '../src/app/code/codeFold';
import { CodeView } from '../src/app/views/CodeView';
import { api } from '../src/lib/crs';

/* A session where Antigravity does the work offers what it has, and goes on with Antigravity. */
let turns: CodeTurn[] = [];
vi.mock('../src/app/code/useCode', async (real) => ({
  ...(await real<typeof import('../src/app/code/useCode')>()),
  useCodeSession: () => ({ state: { turns, cursor: 0 }, loading: false, error: null, connected: true, send: vi.fn(), cancel: vi.fn(), retry: vi.fn(), answer: vi.fn() }),
}));

const show = (engine: 'primnox' | 'antigravity') => {
  vi.spyOn(api, 'codeSessions').mockResolvedValue({ sessions: [{ id: 's1', title: 'Shop', folder: '/w/shop', created_at: 1, updated_at: 1, turn_count: 1, mode: 'edits', engine }], projects: [], recent_folders: [], editors: { vscode: false } } as never);
  render(<FluentProvider theme={webLightTheme}><CodeView /></FluentProvider>);
};
const settle = () => act(async () => { await Promise.resolve(); await Promise.resolve(); });

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as unknown as typeof ResizeObserver;
});
beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch'); }));
  turns = [{ id: 't1', userText: 'Fix it', status: 'completed', items: [{ k: 'text', text: 'Done.' }], error: null, startedAt: 1 }];
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it('a new session made from it is Antigravity’s too, and not quietly another model’s', async () => {
  const made = vi.spyOn(api, 'createCodeSession').mockResolvedValue({ id: 's2' } as never);
  show('antigravity');
  fireEvent.click(await screen.findByRole('button', { name: 'More' }));
  await settle();
  fireEvent.click(await screen.findByRole('menuitem', { name: 'New session in this folder' }));
  await waitFor(() => expect(made).toHaveBeenCalledWith('/w/shop', { mode: 'edits', engine: 'antigravity' }));
});

it.each([['primnox', true], ['antigravity', false]] as const)('offers the check after changes and Primnox’s thinking where Primnox works: %s', async (engine, there) => {
  show(engine);
  fireEvent.click(await screen.findByRole('button', { name: 'Folder: shop' }));
  await screen.findByRole('menuitem', { name: 'Copy path' });
  expect(!!screen.queryByRole('menuitem', { name: /Check after changes/ })).toBe(there);
  fireEvent.keyDown(screen.getByRole('menuitem', { name: 'Copy path' }), { key: 'Escape' });
  fireEvent.click(screen.getByRole('button', { name: 'More' }));
  await screen.findByRole('menuitem', { name: 'New session in this folder' });
  expect(!!screen.queryByRole('menuitem', { name: /How hard it thinks/ })).toBe(there);
});

it.each([[true, true], [false, false]])('offers to open Claude Code only where it is installed: %s', async (claude, there) => {
  vi.spyOn(api, 'codeTerminalSupport').mockResolvedValue({ pty: true, claude });
  show('primnox');
  await settle();
  fireEvent.click(await screen.findByRole('button', { name: 'More' }));
  await screen.findByRole('menuitem', { name: 'New session in this folder' });
  expect(!!screen.queryByRole('menuitem', { name: 'Open Claude Code' })).toBe(there);
});
