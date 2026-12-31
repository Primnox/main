import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Session, httpVaultApi } from '../src/web/engine/session';
import { vaultError } from '../src/web/Gate';
import type { SessionStore } from '../../web/client/src/auth/session';

/* The vault holds the key of all an account's chats. In a browser with nothing kept, an error from the server counted as "this account
   has none yet": the page made a new one, the server wrote it over the old one, and no chat could be opened again (2026-12-31). */
const kept = vi.hoisted(() => new Map<string, unknown>());
vi.mock('../../web/client/src/storage/idb', () => ({
  LocalStore: class {
    async get(k: string) { return kept.get(k); }
    async set(k: string, v: unknown) { kept.set(k, v); }
    async del(k: string) { kept.delete(k); }
  },
}));

const THEIRS = { kdf: { name: 'argon2id' }, wrapped_dek: { iv: 'a', ct: 'the key of all their chats' }, key_version: 1, keys_ct: null };
let row: unknown;
let get: () => Response | Promise<Response>;
let posts: { create?: boolean }[];
const auth = { getSnapshot: () => ({ status: 'authenticated', session: { userId: 'u1' } }), accessToken: async () => 't', subscribe: () => () => {} } as unknown as SessionStore;
const session = () => new Session(auth, httpVaultApi('https://server.test', auth), { renderApiBase: 'https://server.test', betaEscrow: false });

beforeEach(() => {
  kept.clear();
  row = THEIRS;
  posts = [];
  get = () => new Response(JSON.stringify(row));
  // The server (web/server/src/routes.ts): a first vault is never written over one that is there.
  vi.stubGlobal('fetch', async (_url: string, init: RequestInit = {}) => {
    if (init.method !== 'POST') return get();
    const body = JSON.parse(String(init.body)) as { create?: boolean };
    posts.push(body);
    if (body.create && row) return new Response('{"error":"This account is set up already. Reload the page to open it."}', { status: 409 });
    row = body;
    return new Response('{"ok":true}');
  });
});

describe('a vault that is there', () => {
  it.each([
    ['is starting', () => new Response('{"error":"Try again in a minute."}', { status: 503 })],
    ['broke', () => new Response('{"error":"internal"}', { status: 500 })],
    ['has too many requests', () => new Response('{}', { status: 429 })],
    ['does not know the sign-in', () => new Response('{}', { status: 401 })],
    ['cannot be reached', () => Promise.reject(new TypeError('Failed to fetch'))],
    ['took too long', () => Promise.reject(new DOMException('signal timed out', 'TimeoutError'))],
    ['is a hotel’s sign-in page', () => new Response('<html>Welcome to our Wi-Fi</html>')],
    ['answers with something else', () => new Response('{"ok":true}')],
  ])('is not taken for none when the server %s', async (_why, answer) => {
    get = answer;
    const s = session();
    const failed = await s.refreshVault().then(() => null, (e: unknown) => e);
    expect(vaultError(failed)).toBe('Primnox’s server didn’t answer. Your chats are safe there. Wait a minute, then try again.');
    expect(posts).toEqual([]);
    // A minute later, the same browser opens the same vault.
    get = () => new Response(JSON.stringify(row));
    await s.refreshVault();
    expect(s.getSnapshot().vault).toBe('locked');
    expect(row).toBe(THEIRS);
  });

  it('is opened from what this browser kept while the server is away', async () => {
    await session().refreshVault();
    get = () => new Response('{}', { status: 503 });
    const s = session();
    await s.refreshVault();
    expect(s.getSnapshot().vault).toBe('locked');
  });

  it('is not written over by a new one, whatever the page thinks', async () => {
    const failed = await session().createStandard().then(() => null, (e: unknown) => e);
    expect(vaultError(failed)).toBe('This account is set up already. Reload the page to open it.');
    expect(posts).toHaveLength(1);
    expect(posts[0]!.create).toBe(true);
    expect(row).toBe(THEIRS);
  });
});

it('a new account still gets its first vault', async () => {
  row = null;
  const s = session();
  await s.refreshVault();
  expect(s.getSnapshot().vault).toBe('no-vault');
  await s.createStandard();
  expect(s.getSnapshot().vault).toBe('unlocked');
  // Changing it afterwards is no first one, and goes through.
  await s.saveKeys([], null);
  expect(posts.map((p) => p.create)).toEqual([true, undefined]);
});
