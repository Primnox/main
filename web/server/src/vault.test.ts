import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* POST /vault: the key of all an account's chats. A browser that took an error for "no vault yet" sent a new one, and it was written over
   the old (2026-12-31). A first vault says that it is one, and is refused when there is one already. */

vi.mock('./config.js', () => ({ config: { rateLimitPerMin: 0, accountRoomMb: 0, accountFilesMb: 0, webUrl: 'https://web.test' } }));

let there: string | null = null;
vi.mock('./db.js', () => ({
  tx: async (f: (c: unknown) => unknown) => f({ query: async () => ({ rows: [] }) }),
  pool: {
    query: async (sql: string, args: unknown[]) => {
      if (!/^\s*INSERT INTO vault/.test(sql)) return { rows: [], rowCount: 0 };
      const quiet = /ON CONFLICT \(user_id\) DO NOTHING\s*$/.test(sql);
      if (!quiet && !/ON CONFLICT \(user_id\) DO UPDATE\s+SET kdf = EXCLUDED\.kdf/.test(sql)) throw new Error('what is this: ' + sql);
      if (there && quiet) return { rows: [], rowCount: 0 };
      there = String(args[2]);
      return { rows: [], rowCount: 1 };
    },
  },
}));
vi.mock('./auth.js', () => ({
  requireAuth: async (req: { principal?: unknown }) => {
    req.principal = { userId: 'u1', email: 'a@b.co' };
  },
  watchSessions: () => undefined,
}));

const { registerRoutes } = await import('./routes.js');
let app: FastifyInstance;
beforeEach(() => {
  there = null;
  app = Fastify();
  registerRoutes(app);
});
afterEach(() => app.close());

const save = (key: string, more: object = {}) => app.inject({ method: 'POST', url: '/vault', payload: { kdf: { n: 1 }, wrapped_dek: key, key_version: 1, ...more } });

describe('saving a vault', () => {
  it('takes an account’s first, and never a second first', async () => {
    expect((await save('old', { create: true })).statusCode).toBe(200);
    const second = await save('new', { create: true });
    expect(second.statusCode).toBe(409);
    expect(second.json().error).toBe('This account is set up already. Reload the page to open it.');
    expect(there).toBe('"old"');
  });

  it('still takes a change to the one that is there, such as a passphrase of their own', async () => {
    await save('old', { create: true });
    expect((await save('old, wrapped again')).statusCode).toBe(200);
    expect(there).toBe('"old, wrapped again"');
  });
});
