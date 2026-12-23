import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* GET /replay?after=: anything but a whole number went to the database as it was, and came back as a server error. */

vi.mock('./config.js', () => ({ config: { rateLimitPerMin: 0, accountRoomMb: 0, accountFilesMb: 0, webUrl: 'https://web.test' } }));

const asked: unknown[][] = [];
vi.mock('./db.js', () => ({
  tx: vi.fn(),
  pool: {
    query: async (_sql: string, params: unknown[]) => {
      asked.push(params);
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

const { registerRoutes } = await import('./routes.js');
let app: FastifyInstance;

beforeEach(() => {
  asked.length = 0;
  app = Fastify();
  registerRoutes(app, { sync: { schedule: () => undefined, flush: async () => undefined } } as never);
});
afterEach(() => app.close());

const replay = (after: string) => app.inject({ url: `/replay${after}` });

describe('replay', () => {
  it.each(['1.5', '-1', '1e300', 'Infinity', 'x', '9007199254740993', "1;select 1"])('refuses ?after=%s in words', async (after) => {
    const r = await replay(`?after=${encodeURIComponent(after)}`);
    expect(r.statusCode).toBe(400);
    expect(r.json()).toEqual({ error: 'after must be a whole number.' });
    expect(asked.filter((p) => p.length === 3)).toEqual([]);
  });
  it.each([['', 0], ['?after=0', 0], ['?after=42', 42]])('answers %s', async (q, head) => {
    const r = await replay(q);
    expect(r.statusCode).toBe(200);
    expect(r.json()).toEqual({ events: [], sync: { head } });
  });
});
