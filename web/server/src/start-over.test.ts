import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* DELETE /vault: a person asked for everything of theirs to be deleted. It answered "ok" whatever happened. */

vi.mock('./config.js', () => ({ config: { rateLimitPerMin: 0, accountRoomMb: 0, accountFilesMb: 0, webUrl: 'https://web.test' } }));

let cleared: string[] = [];
let failing: Record<string, string> = {};

vi.mock('./db.js', () => ({
  tx: vi.fn(),
  pool: {
    query: async (sql: string) => {
      const table = /^DELETE FROM (\w+) WHERE user_id = \$1$/.exec(sql)?.[1];
      if (!table) return { rows: [] };
      if (failing[table]) throw Object.assign(new Error('no'), { code: failing[table] });
      cleared.push(table);
      return { rows: [] };
    },
  },
}));
vi.mock('./auth.js', () => ({
  requireAuth: async (req: { principal?: unknown }) => {
    req.principal = { userId: 'u1', email: 'a@b.co' };
  },
  watchSessions: () => undefined,
}));

let emptied: string[] = [];
let filesStay = false;
vi.mock('./r2.js', async (real) => ({
  ...(await real<typeof import('./r2.js')>()),
  r2FromEnv: () => ({ accountId: 'a', accessKeyId: 'k', secretAccessKey: 's', bucket: 'b' }),
  emptyR2Folder: async (_: unknown, userId: string) => {
    if (filesStay) throw new Error('R2 kept 1 of 1');
    emptied.push(userId);
  },
}));

const { registerRoutes } = await import('./routes.js');
let app: FastifyInstance;

beforeEach(() => {
  cleared = [];
  failing = {};
  emptied = [];
  filesStay = false;
  app = Fastify();
  registerRoutes(app, { sync: { schedule: () => undefined, flush: async () => undefined } } as never);
});
afterEach(() => app.close());

const startOver = () => app.inject({ method: 'DELETE', url: '/vault' });

describe('start over', () => {
  it('clears every table, the vault last', async () => {
    const r = await startOver();
    expect(r.statusCode).toBe(200);
    expect(cleared).toEqual(expect.arrayContaining(['events', 'messages', 'turns', 'records', 'record_heads']));
    expect(cleared.at(-1)).toBe('vault');
  });

  it('says so when something is left, clears the rest, and keeps the vault', async () => {
    failing = { messages: '57014' };
    const r = await startOver();
    expect(r.statusCode).toBe(500);
    expect(r.json().error).toMatch(/couldn’t be deleted.*Try again/);
    expect(cleared).toContain('records');
    expect(cleared).not.toContain('vault');
    failing = {};
    expect((await startOver()).statusCode).toBe(200);
    expect(cleared.at(-1)).toBe('vault');
  });

  it('deletes the attachments too, and keeps the vault while one is left', async () => {
    filesStay = true;
    expect((await startOver()).statusCode).toBe(500);
    expect(cleared).toContain('records');
    expect(cleared).not.toContain('vault');
    filesStay = false;
    expect((await startOver()).statusCode).toBe(200);
    expect(emptied).toEqual(['u1']);
    expect(cleared.at(-1)).toBe('vault');
  });

  it('a table this database never had is not something left', async () => {
    failing = { canvas_updates: '42P01', memories: '42703' };
    expect((await startOver()).statusCode).toBe(200);
  });
});
