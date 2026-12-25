import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest';
import type { CodeTurn, Item } from '../src/app/code/codeFold';
import { CodeView } from '../src/app/views/CodeView';
import { api } from '../src/lib/crs';

/* The page a session made opens beside it when the request ends, and shows each later change by itself. */
let turns: CodeTurn[] = [];
vi.mock('../src/app/code/useCode', async (real) => ({
  ...(await real<typeof import('../src/app/code/useCode')>()),
  useCodeSession: () => ({ state: { turns, cursor: 0 }, loading: false, error: null, connected: true, send: vi.fn(), cancel: vi.fn(), retry: vi.fn(), answer: vi.fn() }),
}));

const wrote = (path: string, summary: string): Item => ({ k: 'tool', name: 'code_write', args: { path }, status: 'success', output: [], summary });
const turn = (id: string, status: string, ...items: Item[]): CodeTurn => ({ id, userText: 'A page for my shop', status, items, error: null, startedAt: 1 });
const ui = () => <FluentProvider theme={webLightTheme}><CodeView /></FluentProvider>;
const frame = () => screen.queryByTitle<HTMLIFrameElement>('Browser');
const settle = () => act(async () => { await Promise.resolve(); await Promise.resolve(); });

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as unknown as typeof ResizeObserver;
});
beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch'); }));
  vi.spyOn(api, 'codeSessions').mockResolvedValue({ sessions: [{ id: 's1', title: 'Shop', folder: '/w/shop', created_at: 1, updated_at: 1, turn_count: 1 }], projects: [], recent_folders: [], editors: { vscode: false } } as never);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it('opens by itself when a request made it, and is loaded again after the next change', async () => {
  const at = vi.spyOn(api, 'codePage').mockResolvedValue({ url: 'http://127.0.0.1:5999/index.html' });
  turns = [turn('t1', 'running', wrote('index.html', 'Created index.html'))];
  const r = render(ui());
  await screen.findByRole('button', { name: 'More' }).catch(() => undefined);
  expect(at).not.toHaveBeenCalled();
  turns = [turn('t1', 'completed', wrote('index.html', 'Created index.html'))];
  r.rerender(ui()); await settle();
  expect(at).toHaveBeenCalledWith('s1', 'index.html');
  const first = frame();
  expect(first?.src).toBe('http://127.0.0.1:5999/index.html');

  const styled = (status: string) => [turns[0], turn('t2', status, wrote('style.css', '+1 −1'))];
  turns = styled('running'); r.rerender(ui()); await settle();
  expect(frame()).toBe(first);
  turns = [turns[0], turn('t2', 'completed', wrote('style.css', '+1 −1'))]; r.rerender(ui()); await settle();
  expect(frame()).not.toBe(first);
  expect(frame()?.src).toBe('http://127.0.0.1:5999/index.html');
  expect(at).toHaveBeenCalledTimes(1);
});

it('does not open for a session looked at again, and the button says why when it cannot', async () => {
  const at = vi.spyOn(api, 'codePage').mockRejectedValue(new Error('This page needs its project running. Ask Primnox to start the project, and it opens here.'));
  turns = [turn('t1', 'completed', wrote('index.html', 'Created index.html'))];
  render(ui()); 
  const see = await screen.findByRole('button', { name: 'See the page' });
  expect(at).not.toHaveBeenCalled();
  fireEvent.click(see); await settle();
  expect(screen.getByText(/needs its project running/)).toBeInTheDocument();
  expect(frame()).toBeNull();
});
