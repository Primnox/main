import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import type { CodeTurn, ToolItem } from '../src/app/code/codeFold';
import { LivePage } from '../src/app/code/LivePage';
import { nowDoing } from '../src/app/code/nowDoing';
import { pageDoing, stepSaid, workSaid } from '../src/app/code/plainWords';
import { CodeView, PermissionCard } from '../src/app/views/CodeView';
import { api, type BrowserHand, type SessionBrowser } from '../src/lib/crs';

/* The browser beside a session: Primnox drives it, and the person sees the same page and uses it too. */
let turns: CodeTurn[] = [];
vi.mock('../src/app/code/useCode', async (real) => ({
  ...(await real<typeof import('../src/app/code/useCode')>()),
  useCodeSession: () => ({ state: { turns, cursor: 0 }, loading: false, error: null, connected: true, send: vi.fn(), cancel: vi.fn(), retry: vi.fn(), answer: vi.fn() }),
}));

const PAGE: SessionBrowser = { can: true, open: true, tick: 1, n: 1, url: 'http://localhost:5173/', title: 'Shop', back: true, forward: false, width: 800, height: 600, frame: 'AAAA' };
/** The first answer is what is asked for; after it, nothing new comes. */
const shows = (now: SessionBrowser) => {
  let told = false;
  return vi.spyOn(api, 'codeBrowserLive').mockImplementation(async () => {
    if (told) return new Promise<never>(() => undefined);
    told = true;
    return now;
  });
};
const hands = () => {
  const sent: BrowserHand[] = [];
  const spy = vi.spyOn(api, 'codeBrowserHands').mockImplementation(async (_id, events) => { sent.push(...events); return {}; });
  return { sent, spy };
};
const live = (more: Partial<Parameters<typeof LivePage>[0]> = {}) =>
  render(<FluentProvider theme={webLightTheme}><LivePage id="s1" onState={vi.fn()} onClosed={vi.fn()} onError={vi.fn()} leave={vi.fn()} {...more} /></FluentProvider>);
const page = () => screen.findByRole('textbox', { name: /The page in the browser: Shop/ });
const settle = () => act(async () => { for (let i = 0; i < 6; i++) await Promise.resolve(); });

beforeAll(() => {
  globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as unknown as typeof ResizeObserver;
});
beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch'); }));
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe('the page itself', () => {
  // Shown at half its size: a spot on the picture is another one on the page.
  beforeEach(() => void vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ left: 0, top: 0, width: 400, height: 300 } as DOMRect));

  it('passes on clicks, keys, words from an input method and a paste, in order', async () => {
    shows(PAGE);
    const { sent } = hands();
    live();
    const el = await page();
    fireEvent.mouseDown(el, { button: 0, buttons: 1, detail: 1, clientX: 10, clientY: 20 });
    fireEvent.mouseUp(window, { button: 0, clientX: 10, clientY: 20 });
    fireEvent.keyDown(el, { key: 'a', code: 'KeyA', keyCode: 65 });
    fireEvent.keyDown(el, { key: 'Enter', code: 'Enter', keyCode: 13 });
    fireEvent.input(el, { target: { value: '日本' } });
    fireEvent.paste(el, { clipboardData: { getData: () => 'pasted' } });
    await waitFor(() => expect(sent.map((e) => [e.t, e.key ?? e.text ?? e.x])).toEqual([['down', 20], ['up', 20], ['key', 'a'], ['key', 'Enter'], ['text', '日本'], ['text', 'pasted']]));
    expect(sent[3].text).toBe('\r');
    expect((el as HTMLTextAreaElement).value).toBe('');
  });

  it('leaves Primnox its own shortcuts, and F6 leaves the page', async () => {
    shows(PAGE);
    const { sent } = hands();
    const leave = vi.fn();
    live({ leave });
    const el = await page();
    fireEvent.keyDown(el, { key: 'k', ctrlKey: true });
    fireEvent.keyDown(el, { key: 'B', ctrlKey: true, shiftKey: true });
    fireEvent.keyDown(el, { key: 'v', ctrlKey: true });
    fireEvent.keyDown(el, { key: 'F6' });
    await settle();
    expect(sent).toEqual([]);
    expect(leave).toHaveBeenCalledTimes(1);
  });

  it('moves that pile up while one is on its way become one', async () => {
    shows(PAGE);
    let free = () => undefined as void;
    const batches: BrowserHand[][] = [];
    vi.spyOn(api, 'codeBrowserHands').mockImplementation((_id, events) => { batches.push(events); return new Promise((r) => { free = () => r({}); }); });
    live();
    const el = await page();
    for (let x = 1; x <= 9; x++) fireEvent.mouseMove(el, { clientX: x, clientY: 1 });
    for (let i = 0; i < 3; i++) fireEvent.wheel(el, { deltaY: 100 });
    free(); await settle();
    expect(batches.map((b) => b.length)).toEqual([1, 2]);
    expect(batches[1][0]).toMatchObject({ t: 'move', x: 18 });
    expect(batches[1][1]).toMatchObject({ t: 'wheel', dy: 300 });
  });

  it('shows a list of the page’s to choose from', async () => {
    shows(PAGE);
    const sent: BrowserHand[] = [];
    vi.spyOn(api, 'codeBrowserHands').mockImplementation(async (_id, events) => {
      sent.push(...events);
      return events.some((e) => e.t === 'up') ? { menu: { on: 4, x: 5, y: 5, width: 100, options: [{ label: 'Small', value: 0, chosen: true, off: false }, { label: 'Large', value: 1, chosen: false, off: false }] } } : {};
    });
    live();
    const el = await page();
    fireEvent.mouseDown(el, { button: 0 }); fireEvent.mouseUp(window, { button: 0 });
    fireEvent.click(await screen.findByRole('option', { name: 'Large' }));
    await waitFor(() => expect(sent.at(-1)).toEqual({ t: 'pick', on: 4, value: 1 }));
    expect(screen.queryByRole('listbox')).toBeNull();
  });

  it('says what Primnox is doing, and lets the person answer what the page asks', async () => {
    shows({ ...PAGE, acting: 'Click “Empty it”', dialog: { kind: 'confirm', text: 'Empty the basket?', value: '' } });
    const did = vi.spyOn(api, 'codeBrowserDo').mockResolvedValue(PAGE);
    live();
    expect(await screen.findByText('Primnox: Click “Empty it”')).toBeInTheDocument();
    expect(screen.getByText('Empty the basket?')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(did).toHaveBeenCalledWith('s1', { do: 'answer', yes: false, text: '' });
  });

  it('says that it has closed', async () => {
    shows({ can: true, open: false });
    const onClosed = vi.fn();
    live({ onClosed });
    await waitFor(() => expect(onClosed).toHaveBeenCalledTimes(1));
  });
});

describe('beside the session', () => {
  const ui = () => <FluentProvider theme={webLightTheme}><CodeView /></FluentProvider>;
  const opened = (status: string): CodeTurn[] => [{ id: 't1', userText: 'Try the shop', status, items: [{ k: 'tool', name: 'code_browser', args: { url: 'localhost:5173' }, status: 'running', output: [] }], error: null, startedAt: 1 }];
  beforeEach(() => {
    vi.spyOn(api, 'codeSessions').mockResolvedValue({ sessions: [{ id: 's1', title: 'Shop', folder: '/w/shop', created_at: 1, updated_at: 1, turn_count: 1 }], projects: [], recent_folders: [], editors: { vscode: false } } as never);
  });

  it('opens by itself on the very page Primnox opened, not on a copy of it', async () => {
    let open = false;
    vi.spyOn(api, 'codeBrowser').mockImplementation(async () => ({ can: true, open }));
    shows(PAGE);
    turns = [];
    const r = render(ui()); await settle();
    expect(screen.queryByRole('textbox', { name: /The page in the browser/ })).toBeNull();
    open = true;
    turns = opened('running');
    r.rerender(ui()); await settle();
    expect(await page()).toBeInTheDocument();
    expect(screen.queryByTitle('Browser')).toBeNull();
    expect(screen.getByText(/You and Primnox share this page/)).toBeInTheDocument();
    const did = vi.spyOn(api, 'codeBrowserDo').mockResolvedValue(PAGE);
    fireEvent.click(screen.getByRole('button', { name: 'Back' }));
    expect(did).toHaveBeenCalledWith('s1', { do: 'back' });
  });

  it('says nothing is opening in a session where nothing is', async () => {
    vi.spyOn(api, 'codeBrowser').mockResolvedValue({ can: true, open: false });
    turns = opened('completed');
    render(ui()); await settle();
    fireEvent.keyDown(window, { key: 'B', code: 'KeyB', ctrlKey: true, shiftKey: true }); await settle();
    expect(screen.queryByText(/is opening the page/)).toBeNull();
  });

  it('is a frame of its own where that computer has no browser to share', async () => {
    vi.spyOn(api, 'codeBrowser').mockResolvedValue({ can: false, open: false });
    turns = [];
    const r = render(ui()); await settle();
    turns = opened('running'); r.rerender(ui()); await settle();
    expect(screen.getByTitle<HTMLIFrameElement>('Browser').src).toBe('http://localhost:5173/');
  });
});

describe('asking about somebody’s site', () => {
  it('asks its own question, and a yes can be for the site', async () => {
    const onAnswer = vi.fn(async () => undefined);
    const detail = 'Click “Buy” on example.com, in the browser beside this session?';
    render(
      <FluentProvider theme={webLightTheme}>
        <PermissionCard onAnswer={onAnswer} item={{ k: 'permission', id: 'j1', action: 'code_page', detail, resolved: null,
          options: [{ id: 'allow_once', label: 'Allow once' }, { id: 'allow_site', label: 'Allow on example.com in this session' }, { id: 'deny', label: 'Deny' }] } as never} />
      </FluentProvider>,
    );
    expect(screen.getAllByText(detail)).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: 'Allow on example.com in this session' }));
    await waitFor(() => expect(onAnswer).toHaveBeenCalledWith('j1', 'allow_site'));
  });
});

describe('what it did there, in words', () => {
  const used = (args: Record<string, unknown>, summary: string, status: ToolItem['status'] = 'success') => ({ k: 'tool', name: 'code_page', args, summary, status, output: [] }) as ToolItem;
  it('names the thing, not its number', () => {
    expect(stepSaid(used({ do: 'click', on: '5' }, 'Click “Save”'))).toBe('Clicked “Save”');
    expect(stepSaid(used({ do: 'type', on: 2, text: 'Ada' }, 'Type “Ada” into “Name”'))).toBe('Typed “Ada” into “Name”');
    expect(stepSaid(used({ do: 'click', on: '5' }, 'There is no 5 on the page.', 'error'))).toBe('Used the page');
    expect(stepSaid(used({ do: 'watch' }, 'Watched Talk, 0:00 to 1:00 of 2:24'))).toBe('Watched Talk, 0:00 to 1:00 of 2:24');
    expect(pageDoing({ do: 'watch', text: 'all' })).toBe('Watching the video');
    expect(nowDoing([used({ do: 'type', on: 2 }, '', 'running')])).toBe('Typing on the page');
  });
  it('is one thing in the line about the whole request', () => {
    const open = { ...used({}, ''), name: 'code_browser' } as ToolItem;
    expect(workSaid([open, used({ do: 'click' }, 'Click “A”'), used({ do: 'type' }, 'Type “b”'), used({ do: 'click' }, 'Click “C”')])).toBe('Used the page');
  });
});
