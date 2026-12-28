import Fastify from 'fastify';
import { describe, expect, it } from 'vitest';
import { Room, measureIn, roomHook } from './room.js';

const KB = 1024;

describe('room for each account', () => {
  it('measures once, adds what arrives, and measures again only when that says full', async () => {
    let stored = 0, asked = 0;
    const room = new Room(100, async () => { asked++; return stored; });
    for (let i = 0; i < 9; i++) expect(await room.take('a', 10)).toBe(true);
    for (let i = 0; i < 9; i++) room.done('a', 10);
    expect(asked).toBe(1);
    // The same chat saved over itself nine times takes the room of one.
    stored = 10;
    expect(await room.take('a', 20)).toBe(true);
    expect(asked).toBe(2);
    stored = 95;
    expect(await room.take('a', 90)).toBe(false);
    expect(await room.take('b', 5)).toBe(true); // somebody else's room is their own
  });

  it('many requests at once don’t each find the account empty', async () => {
    const room = new Room(100, () => new Promise((r) => setTimeout(() => r(0), 5)));
    const let_in = await Promise.all(Array.from({ length: 20 }, () => room.take('a', 30)));
    expect(let_in.filter(Boolean)).toHaveLength(3);
  });

  it('is measured once for many that ask together', async () => {
    let asked = 0;
    const room = new Room(1000, () => new Promise((r) => (asked++, setTimeout(() => r(1000), 5))));
    await Promise.all(Array.from({ length: 16 }, () => room.take('a', 10, true)));
    expect(asked).toBe(1);
    await room.take('a', 100, true); // and again for the next, who may have made room
    expect(asked).toBe(2);
  });

  it('a full account can still delete, but not for ever', async () => {
    const room = new Room(1000, async () => 1000);
    expect(await room.take('a', 10)).toBe(false);
    expect(await room.take('a', 10, true)).toBe(true);
    expect(await room.take('a', 200, true)).toBe(false);
  });

  it('a full account isn’t measured over and over, and is let in soon after it makes room', async () => {
    let t = 0, asked = 0, stored = 100;
    const room = new Room(100, async () => { asked++; return stored; }, () => t);
    for (let i = 0; i < 50; i++) expect(await room.take('a', 10)).toBe(false);
    expect(asked).toBe(1);
    expect(await room.take('a', 1, true)).toBe(true); // a deletion, after which it is worth asking again
    stored = 50;
    expect(await room.take('a', 10)).toBe(true);
    stored = 100;
    expect(await room.take('a', 90)).toBe(false);
    stored = 0;
    room.done('a', 11);
    t = 3000;
    expect(await room.take('a', 90)).toBe(true);
  });

  it('0 turns it off', async () => {
    const room = new Room(0, async () => { throw new Error('not asked'); });
    expect(await room.take('a', 1e12)).toBe(true);
  });

  it('answers 507 in a sentence, for what is kept only, and gives back what a request held', async () => {
    let stored = 0;
    const room = new Room(20 * KB, async () => stored);
    const app = Fastify();
    app.addHook('preHandler', async (req) => { req.principal = { userId: 'me' }; });
    app.addHook('preHandler', roomHook(room));
    app.put('/records', async () => ({ ok: true }));
    app.post('/telemetry/turn', async () => ({ ok: true }));
    const save = (n: number, deleted = false) =>
      app.inject({ method: 'PUT', url: '/records?x=1', payload: { records: [{ id: 'turn_1', deleted, body: deleted ? null : 'A'.repeat(n) }] } });
    // Nothing is ever stored here, so only a hold that is given back lets the tenth in.
    for (let i = 0; i < 10; i++) expect((await save(15 * KB)).statusCode).toBe(200);
    stored = 20 * KB;
    const full = await save(15 * KB);
    expect([full.statusCode, full.json().message]).toEqual([507, 'Your account’s storage is full. Delete some chats to make room.']);
    expect((await save(0, true)).statusCode).toBe(200);
    expect((await app.inject({ method: 'POST', url: '/telemetry/turn', payload: { a: 'x'.repeat(30 * KB) } })).statusCode).toBe(200);
  });

  it('counts every table that keeps what a person sends', async () => {
    let sql = '';
    const used = await measureIn({ query: async (q: string) => { sql = q; return { rows: [{ used: '42' }] }; } } as never)('u');
    expect(used).toBe(42);
    for (const t of ['records', 'events', 'messages', 'turns']) expect(sql).toContain(`FROM ${t} WHERE user_id = $1`);
  });
});
