import { connect, type AddressInfo, type Socket } from 'node:net';
import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* What may be on its way through the server at once. On 2026-12-28 thirty uploads of 15 MB with no sign-in ended a
   copy of it with 512 MB. Real sockets, because the point is what is answered while a body is still coming. */

vi.mock('./config.js', () => ({ config: { rateLimitPerMin: 0, accountRoomMb: 0, accountFilesMb: 0, webUrl: 'https://web.test' } }));

let slow: Promise<void> = Promise.resolve();
vi.mock('./db.js', () => {
  const query = async (sql: string) => {
    if (/WITH sized/.test(sql)) await slow;
    return { rows: [{ head: '1' }].filter(() => /head/.test(sql) && !/WITH sized/.test(sql)) };
  };
  return { pool: { query }, tx: async (f: (c: unknown) => unknown) => f({ query }) };
});
vi.mock('./auth.js', () => ({
  requireAuth: async (req: { headers: Record<string, string>; principal?: unknown }, reply: { code: (n: number) => { send: (b: unknown) => unknown } }) => {
    const who = req.headers.authorization?.slice(7);
    if (!who) return void (await reply.code(401).send({ error: 'missing bearer token' }));
    req.principal = { userId: who, email: `${who}@b.co` };
  },
  watchSessions: () => undefined,
}));

const { registerRoutes } = await import('./routes.js');
const { costOf, InFlight, inFlightHook, limits } = await import('./inflight.js');

const MB = 1024 * 1024;
let app: FastifyInstance;
let port: number;
const open: Socket[] = [];

async function listen(a: FastifyInstance) {
  app = a;
  await app.listen({ port: 0, host: '127.0.0.1' });
  port = (app.server.address() as AddressInfo).port;
}

beforeEach(async () => {
  slow = Promise.resolve();
  const a = Fastify({ bodyLimit: 2 * MB });
  registerRoutes(a, { sync: { schedule: () => undefined, flush: async () => undefined } } as never);
  await listen(a);
});
afterEach(async () => {
  for (const s of open) s.destroy();
  open.length = 0;
  await app.close();
});

/** A request whose body is announced and not sent. `status` is what came back, or 0 for nothing within `ms`. */
function begin(who: string | null, headers: string, path = 'PUT /records') {
  const s = connect(port, '127.0.0.1');
  open.push(s);
  let got = '';
  s.on('data', (d) => (got += d.toString()));
  s.on('error', () => undefined);
  s.write(`${path} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n${who ? `Authorization: Bearer ${who}\r\n` : ''}${headers}\r\n\r\n`);
  const status = async (ms: number) => {
    for (const end = Date.now() + ms; Date.now() < end && !got; ) await new Promise((r) => setTimeout(r, 10));
    return Number(/^HTTP\/1\.1 (\d+)/.exec(got)?.[1] ?? 0);
  };
  return { s, status, text: () => got };
}
const big = (who: string | null) => begin(who, `Content-Length: ${15 * MB}`);
const save = (who: string) =>
  app.inject({
    method: 'PUT', url: '/records', headers: { authorization: `Bearer ${who}` },
    payload: { records: [{ id: 'set_main', kind: 'set', conversation_id: null, ts: 1, deleted: false, body: `1.${'A'.repeat(16)}.QUJDRA==` }] },
  });

describe('what is on its way', () => {
  it('answers somebody not signed in before any of their body is read', async () => {
    expect(await big(null).status(1000)).toBe(401);
  });

  it('takes one big upload of an account at a time, and its ordinary saves meanwhile', async () => {
    const first = big('ann');
    expect(await first.status(100)).toBe(0); // let in: the server waits for the body
    const second = big('ann');
    expect(await second.status(1000)).toBe(429);
    expect(second.text()).toMatch(/retry-after: 2/i);
    expect(second.text()).toContain('Primnox is busy with other requests. Wait a few seconds and try again.');
    expect((await save('ann')).statusCode).toBe(200);
    // Given back when the first one goes, however it goes.
    first.s.destroy();
    await vi.waitFor(async () => expect(await big('ann').status(100)).toBe(0));
  });

  it('many accounts’ big uploads together have a limit too, which leaves ordinary saves alone', async () => {
    for (const who of ['a', 'b']) expect(await big(who).status(60)).toBe(0);
    expect(await big('d').status(1000)).toBe(429);
    expect((await save('d')).statusCode).toBe(200);
  });

  it('counts a body that doesn’t say its size as the most the route takes', async () => {
    const chunked = () => begin('ann', 'Transfer-Encoding: chunked');
    expect(await chunked().status(60)).toBe(0);
    expect(await chunked().status(1000)).toBe(429);
  });

  it('reads four pages of sync for an account at a time', async () => {
    let go = () => undefined as void;
    slow = new Promise((r) => (go = r));
    const sync = () => app.inject({ url: '/sync?after=0', headers: { authorization: 'Bearer ann' } });
    const waiting = [sync(), sync(), sync(), sync()];
    await new Promise((r) => setTimeout(r, 30));
    expect((await sync()).statusCode).toBe(429);
    go();
    expect((await Promise.all(waiting)).map((r) => r.statusCode)).toEqual([200, 200, 200, 200]);
    expect((await sync()).statusCode).toBe(200);
  });

  it('with memory nearly out, takes one large request at a time and ordinary saves as ever', async () => {
    await app.close();
    const l = limits();
    const a = Fastify({ bodyLimit: 16 * MB });
    a.addHook('onRequest', async (req) => { req.principal = { userId: String(req.headers.authorization).slice(7) }; });
    a.addHook('onRequest', inFlightHook(l, 60_000, () => true));
    a.put('/records', async () => ({ ok: true }));
    await listen(a);
    const one = big('ann');
    expect(await one.status(60)).toBe(0);
    expect(await big('bob').status(1000)).toBe(429);
    expect((await save('bob')).statusCode).toBe(200);
    one.s.destroy();
    await vi.waitFor(() => expect(l.big.size).toBe(0));
    expect(await big('bob').status(60)).toBe(0);
  });

  it('ends a request that is held open, and gives its place back', async () => {
    await app.close();
    const l = limits();
    const a = Fastify();
    a.addHook('onRequest', async (req) => { req.principal = { userId: 'ann' }; });
    a.addHook('onRequest', inFlightHook(l, 80));
    a.post('/x', async () => ({ ok: true }));
    await listen(a);
    const held = begin('ann', `Content-Length: ${MB / 2}`, 'POST /x');
    const closed = new Promise((r) => held.s.on('close', r));
    await vi.waitFor(() => expect(l.big.size).toBe(MB / 2));
    await closed;
    await vi.waitFor(() => expect(l.big.size).toBe(0));
  });

  it('counts each account and all of them, and gives back once however often it is told', () => {
    const f = new InFlight(10, 15, 1000, () => 0);
    const a = f.take('a', 10)!;
    expect([f.take('a', 1), f.take('b', 6)]).toEqual([null, null]);
    const b = f.take('b', 5)!;
    a();
    a();
    expect(f.size).toBe(5);
    b();
    expect([f.size, !!f.take('b', 10)]).toEqual([0, true]);
  });

  /* A limit is something to fill: six accounts that announced saves and never sent them kept everybody else's out. */
  it('makes room out of what has been here longest, and never out of what just came', () => {
    let t = 0;
    const f = new InFlight(10, 20, 1000, () => t);
    const ended: string[] = [];
    const take = (who: string, n: number) => !!f.take(who, n, () => ended.push(`${who}${n}`));
    expect([take('a', 10), take('b', 10)]).toEqual([true, true]);
    t = 900;
    expect([take('c', 5), ended]).toEqual([false, []]);
    t = 1100;
    expect([take('c', 5), ended, f.size]).toEqual([true, ['a10'], 15]);
    // An account that is full makes room out of its own first.
    expect([take('b', 4), ended]).toEqual([true, ['a10', 'b10']]);
    expect(take('b', 11)).toBe(false); // more than would ever fit ends nobody
    expect(f.size).toBe(9);
  });

  it('one that isn’t moving gives way after two seconds, before an older one that is', () => {
    let t = 0;
    const f = new InFlight(10, 20, 15_000, () => t);
    const ended: string[] = [];
    f.take('slow', 10, () => ended.push('slow'), () => false);
    f.take('stuck', 10, () => ended.push('stuck'), () => true);
    t = 1900;
    expect(f.take('me', 5)).toBeNull();
    t = 2100;
    expect([!!f.take('me', 5), ended]).toEqual([true, ['stuck']]);
  });

  it('big uploads that stand still make room for somebody else’s', async () => {
    for (const who of ['a', 'b']) expect(await big(who).status(60)).toBe(0);
    expect(await big('d').status(1000)).toBe(429);
    await new Promise((r) => setTimeout(r, 2000));
    expect(await big('d').status(100)).toBe(0);
  });

  it('counts a big upload for as many requests as it is long', () => {
    const cost = (length: number) => costOf({ url: '/records', headers: { 'content-length': String(length) }, routeOptions: {} } as never);
    expect([cost(0), cost(3000), cost(MB), cost(15 * MB)]).toEqual([1, 1, 5, 61]);
    expect(costOf({ url: '/sync?after=0', headers: {}, routeOptions: {} } as never)).toBe(1);
  });
});
