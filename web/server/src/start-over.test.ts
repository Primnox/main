import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* DELETE /vault: a person asked for everything of theirs to be deleted. It answered "ok" whatever happened. */

vi.mock('./config.js', () => ({ config: { rateLimitPerMin: 0, accountRoomMb: 0, accountFilesMb: 0, webUrl: 'https://web.test' } }));

let cleared: string[] = [];
let failing: Record<string, string> = {};
let noteGone = false;

vi.mock('./db.js', () => ({
  tx: async (f: (c: unknown) => unknown) => f({ query: async () => ({ rows: [{ head: '1' }] }) }),
  pool: {
    query: async (sql: string) => {
      if (/^UPDATE credit_requests SET note = NULL WHERE user_id = \$1$/.test(sql)) {
        if (failing.credit_requests) throw Object.assign(new Error('no'), { code: failing.credit_requests });
        noteGone = true;
      }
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
const { Saves } = await import('./records.js');
let app: FastifyInstance;

beforeEach(() => {
  cleared = [];
  failing = {};
  noteGone = false;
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
    expect(cleared).toEqual(expect.arrayContaining(['events', 'messages', 'turns', 'records', 'record_heads', 'beta_passphrase_escrow']));
    expect(cleared.at(-1)).toBe('vault');
  });

  it('takes the passphrase kept for the beta team with it', async () => {
    expect((await startOver()).statusCode).toBe(200);
    expect(cleared).toContain('beta_passphrase_escrow');
    failing = { beta_passphrase_escrow: '42P01' }; // a server that never had migration 0002
    expect((await startOver()).statusCode).toBe(200);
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

  it('what they wrote when they asked for AI credits goes too, before the vault', async () => {
    failing = { credit_requests: '57014' };
    expect((await startOver()).statusCode).toBe(500);
    expect(cleared).not.toContain('vault');
    failing = {};
    expect((await startOver()).statusCode).toBe(200);
    expect(noteGone).toBe(true);
  });

  it('a table this database never had is not something left', async () => {
    failing = { canvas_updates: '42P01', memories: '42703', credit_requests: '42P01' };
    expect((await startOver()).statusCode).toBe(200);
  });
});

describe('start over while a save is on its way', () => {
  it('waits for the save, then deletes, and takes no other until it is done', async () => {
    const saves = new Saves();
    const order: string[] = [];
    let finish = () => undefined as void;
    const save = saves.run('u1', () => new Promise<void>((r) => (finish = () => (order.push('saved'), r()))))!;
    const stopped = saves.stop('u1').then(() => order.push('deleting'));
    expect(saves.run('u1', async () => 1)).toBeNull();
    expect(await saves.run('u2', async () => 1)).toBe(1); // somebody else's go on
    finish();
    await Promise.all([save, stopped]);
    expect(order).toEqual(['saved', 'deleting']);
    saves.start('u1');
    expect(await saves.run('u1', async () => 2)).toBe(2);
  });

  it('a save that fails holds nothing up, and two deletions at once both have to end', async () => {
    const saves = new Saves();
    await expect(saves.run('u1', async () => { throw new Error('no'); })).rejects.toThrow('no');
    await Promise.all([saves.stop('u1'), saves.stop('u1')]);
    saves.start('u1');
    expect(saves.run('u1', async () => 1)).toBeNull();
    saves.start('u1');
    expect(await saves.run('u1', async () => 1)).toBe(1);
  });

  it('refuses what was sent before the answer was read, and saves again two seconds later', async () => {
    const save = () => app.inject({ method: 'PUT', url: '/records', payload: { records: [{ id: 'set_main', kind: 'set', conversation_id: null, ts: 1, deleted: false, body: `1.${'A'.repeat(16)}.QUJD` }] } });
    expect((await startOver()).statusCode).toBe(200);
    const late = await save();
    expect([late.statusCode, late.json().error]).toEqual([409, 'Your data is being deleted, so nothing is saved right now. Try again in a minute.']);
    await vi.waitFor(async () => expect((await save()).statusCode).toBe(200), { timeout: 4000, interval: 100 });
  });
});
