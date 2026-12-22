import { describe, expect, it, vi } from 'vitest';
import { addKey, socketProtocols, takeKey } from '../src/lib/localKey';
import { sameHost } from '../src/lib/sameHost';

/* The key that tells Primnox's window from any other program asking the backend for something. */
const KEY = 'ab'.repeat(32);
const API = 'http://127.0.0.1:4109';
type Holder = Parameters<typeof addKey>[2] & object;

function page() {
  const sent: { url: string; key: string | null; other: string | null; method?: string }[] = [];
  const on = {
    fetch: (async (input: RequestInfo | URL, init?: RequestInit) => {
      const h = new Headers(init?.headers);
      sent.push({ url: input instanceof Request ? input.url : String(input), key: h.get('x-primnox-key'), other: h.get('content-type'), method: init?.method });
      return new Response('{}');
    }) as typeof fetch,
  } as Holder;
  addKey(API, KEY, on);
  return { on, sent };
}

describe('the key of this launch', () => {
  it('is taken off the window, and is only ever what the shell writes', () => {
    const w = { __PRIMNOX_KEY__: KEY, fetch } as Holder;
    expect(takeKey(w)).toBe(KEY);
    expect('__PRIMNOX_KEY__' in w).toBe(false);
    for (const bad of [undefined, 42, 'x', `${KEY}\r\nX: 1`]) expect(takeKey({ __PRIMNOX_KEY__: bad, fetch } as Holder)).toBe('');
  });

  it('goes with every request to the backend, beside what the request already says', async () => {
    const { on, sent } = page();
    await on.fetch(`${API}/settings`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' } });
    await on.fetch(new URL(`${API}/models`));
    await on.fetch(new Request(`${API}/x`, { headers: { 'Content-Type': 'text/plain' } }));
    expect(sent.map((s) => s.key)).toEqual([KEY, KEY, KEY]);
    expect(sent.map((s) => s.other)).toEqual(['application/json', null, 'text/plain']);
    expect(sent[0]!.method).toBe('PATCH');
  });

  it('goes nowhere else', async () => {
    const { on, sent } = page();
    for (const url of ['https://example.com/', 'http://127.0.0.1:41090/x', 'http://127.0.0.1:4109.evil.test/x', 'http://127.0.0.1:4109@evil.test/', '/fonts/a.woff2']) {
      await on.fetch(url);
    }
    expect(sent.map((s) => s.key)).toEqual([null, null, null, null, null]);
  });

  it('is offered by a socket, and nothing changes without one', () => {
    expect(socketProtocols(KEY)).toEqual(['primnox', `primnox-key.${KEY}`]);
    expect(socketProtocols('')).toBeUndefined();
    const plain = vi.fn() as unknown as typeof fetch;
    const on = { fetch: plain } as Holder;
    addKey(API, '', on);
    expect(on.fetch).toBe(plain);
  });

  it('is in place in the client itself: its calls and its sockets', async () => {
    vi.resetModules();
    const urls: [string, unknown][] = [];
    const realFetch = globalThis.fetch;
    const seen: (string | null)[] = [];
    vi.stubGlobal('__PRIMNOX_KEY__', KEY);
    vi.stubGlobal('fetch', async (_u: string, init?: RequestInit) => {
      seen.push(new Headers(init?.headers).get('x-primnox-key'));
      return new Response('{"scopes":[]}', { headers: { 'content-type': 'application/json' } });
    });
    vi.stubGlobal('WebSocket', class { constructor(u: string, p: unknown) { urls.push([u, p]); } });
    const { api, openSocket } = await import('../src/lib/crs');
    await api.knowledgeScopes();
    openSocket('/ws');
    expect(seen).toEqual([KEY]);
    expect(urls).toEqual([['ws://127.0.0.1:4109/ws', ['primnox', `primnox-key.${KEY}`]]]);
    vi.unstubAllGlobals();
    globalThis.fetch = realFetch;
  });
});

describe('whether a saved key may go to an address', () => {
  it('only the host it was given for, and never from https to plain http', () => {
    const was = 'https://api.example.test/v1';
    expect(['https://api.example.test/v2', 'https://API.example.test/'].map((n) => sameHost(was, n))).toEqual([true, true]);
    expect(['http://api.example.test/v1', 'https://api.example.test.evil.test/v1', 'https://api.example.test@evil.test/', ''].map((n) => sameHost(was, n)))
      .toEqual([false, false, false, false]);
  });
});
