import { createServer, type Server } from 'node:http';
import { connect, type AddressInfo } from 'node:net';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { WebSocket } from 'ws';
import { attachRelay, MAX_RECEIVING_ALL, MAX_RECEIVING_PER_USER, MAX_WAITING_BYTES, RelayHub, type RelayOptions } from './relay.js';
import { onSessionGone, registerDevices, sessionAlive, watchSessions } from './devices.js';
import Fastify from 'fastify';

/* Real sockets against a real server on a free port: what the relay decides
   (who sees which PC, who may send on a link) only matters on the wire. */

const USERS: Record<string, string> = { tokA: 'user-a', tokA2: 'user-a', tokB: 'user-b' };
const verify = async (t: string) => {
  const userId = USERS[t];
  if (!userId) throw new Error('bad token');
  return { userId };
};

let server: Server;
let relay: ReturnType<typeof attachRelay>;
let url: string;
const open: WebSocket[] = [];

beforeEach(async () => {
  server = createServer();
  relay = attachRelay(server, verify, { authTimeoutMs: 300, pingMs: 60_000 });
  await new Promise<void>((r) => server.listen(0, '127.0.0.1', r));
  url = `ws://127.0.0.1:${(server.address() as AddressInfo).port}/relay`;
});

afterEach(async () => {
  for (const ws of open) ws.terminate();
  open.length = 0;
  relay.close();
  await new Promise<void>((r) => server.close(() => r()));
});

type Msg = Record<string, unknown>;

/** A socket whose messages queue up, so a test can wait for the next one of a kind. */
function client(): Promise<{ ws: WebSocket; next: (t: string, ms?: number) => Promise<Msg>; closed: Promise<number> }> {
  const ws = new WebSocket(url);
  open.push(ws);
  const seen: Msg[] = [];
  const waiting: { t: string; resolve: (m: Msg) => void }[] = [];
  ws.on('message', (raw) => {
    const m = JSON.parse(raw.toString()) as Msg;
    const i = waiting.findIndex((w) => w.t === m.t);
    if (i >= 0) waiting.splice(i, 1)[0]!.resolve(m);
    else seen.push(m);
  });
  const closed = new Promise<number>((r) => ws.on('close', (code) => r(code)));
  const next = (t: string, ms = 1000) =>
    new Promise<Msg>((resolve, reject) => {
      const i = seen.findIndex((m) => m.t === t);
      if (i >= 0) return resolve(seen.splice(i, 1)[0]!);
      const timer = setTimeout(() => reject(new Error(`no ${t} within ${ms} ms`)), ms);
      waiting.push({ t, resolve: (m) => (clearTimeout(timer), resolve(m)) });
    });
  return new Promise((r) => ws.on('open', () => r({ ws, next, closed })));
}

const say = (ws: WebSocket, m: Msg) => ws.send(JSON.stringify(m));

async function desk(token = 'tokA', device = 'pc-000000001', name = 'Study PC') {
  const c = await client();
  say(c.ws, { t: 'auth', token, role: 'desk', device, name });
  await c.next('ready');
  return c;
}

async function web(token = 'tokA') {
  const c = await client();
  say(c.ws, { t: 'auth', token, role: 'web' });
  await c.next('ready');
  return c;
}

describe('which pages may use the relay', () => {
  it('only those named: another site’s is turned away before its token is looked at', async () => {
    relay.close();
    const looked: string[] = [];
    relay = attachRelay(server, (t) => (looked.push(t), verify(t)), { authTimeoutMs: 300, clientOrigins: ['https://app.test', 'https://second.test'] });
    const from = async (origin?: string) => {
      const ws = new WebSocket(url, origin ? { origin } : {});
      open.push(ws);
      const closed = new Promise<number>((r) => ws.on('close', (c) => r(c)));
      const ready = new Promise<string>((r) => ws.on('message', (m) => (JSON.parse(m.toString()) as Msg).t === 'ready' && r('ready')));
      await new Promise((r) => ws.on('open', r));
      say(ws, { t: 'auth', token: 'tokA', role: 'web' });
      return Promise.race([closed, ready]);
    };
    expect(await from('https://evil.test')).toBe(4003);
    expect(await from()).toBe(4003);
    expect(looked).toEqual([]);
    expect(await from('https://app.test')).toBe('ready');
    expect(await from('https://second.test')).toBe('ready');
  });

  it('a PC isn’t a page, and needs none of them', async () => {
    relay.close();
    relay = attachRelay(server, verify, { authTimeoutMs: 300, clientOrigins: ['https://app.test'] });
    await desk();
  });
});

describe('relay', () => {
  it('shows a PC only to browsers on the same account', async () => {
    const mine = await web('tokA');
    const theirs = await web('tokB');
    expect((await mine.next('desks')).desks).toEqual([]);
    await theirs.next('desks');
    await desk('tokA');
    const listed = (await mine.next('desks')).desks as { device: string; name: string }[];
    expect(listed.map((d) => [d.device, d.name])).toEqual([['pc-000000001', 'Study PC']]);
    say(theirs.ws, { t: 'list' });
    expect((await theirs.next('desks')).desks).toEqual([]);
  });

  it('carries sealed frames both ways on a link, unchanged', async () => {
    const pc = await desk();
    const browser = await web();
    say(browser.ws, { t: 'open', device: 'pc-000000001' });
    const { link } = (await browser.next('opened')) as { link: string };
    expect((await pc.next('open')).link).toBe(link);
    say(browser.ws, { t: 'to', link, data: 'sealed-1' });
    expect(await pc.next('from')).toMatchObject({ link, data: 'sealed-1' });
    say(pc.ws, { t: 'to', link, data: 'sealed-2' });
    expect(await browser.next('from')).toMatchObject({ link, data: 'sealed-2' });
  });

  it("won't let another account send on a link, even with its id", async () => {
    const pc = await desk();
    const browser = await web();
    say(browser.ws, { t: 'open', device: 'pc-000000001' });
    const { link } = (await browser.next('opened')) as { link: string };
    await pc.next('open');
    const stranger = await web('tokB');
    say(stranger.ws, { t: 'to', link, data: 'forged' });
    // A second tab on the right account isn't the link's tab either.
    const otherTab = await web('tokA2');
    say(otherTab.ws, { t: 'to', link, data: 'forged-too' });
    say(browser.ws, { t: 'to', link, data: 'real' });
    expect((await pc.next('from')).data).toBe('real');
    await expect(pc.next('from', 200)).rejects.toThrow();
  });

  it("can't open a link to another account's PC", async () => {
    await desk('tokB', 'pc-their00001');
    const browser = await web('tokA');
    say(browser.ws, { t: 'open', device: 'pc-their00001' });
    expect(String((await browser.next('error')).message)).toMatch(/isn’t online/);
  });

  it('tells the browser when its PC goes offline', async () => {
    const pc = await desk();
    const browser = await web();
    say(browser.ws, { t: 'open', device: 'pc-000000001' });
    const { link } = (await browser.next('opened')) as { link: string };
    await browser.next('desks'); // the PC appearing
    pc.ws.close();
    expect(await browser.next('closed')).toMatchObject({ link, why: 'offline' });
    expect((await browser.next('desks')).desks).toEqual([]);
  });

  it('tells the PC when the browser closes its link', async () => {
    const pc = await desk();
    const browser = await web();
    say(browser.ws, { t: 'open', device: 'pc-000000001' });
    const { link } = (await browser.next('opened')) as { link: string };
    await pc.next('open');
    browser.ws.close();
    expect((await pc.next('closed')).link).toBe(link);
  });

  it('replaces a PC that reconnects instead of listing it twice', async () => {
    const first = await desk();
    const browser = await web();
    await desk();
    expect(await first.closed).toBe(4000);
    say(browser.ws, { t: 'list' });
    let listed = (await browser.next('desks')).desks as unknown[];
    while (listed.length !== 1) listed = (await browser.next('desks')).desks as unknown[];
    expect(listed).toHaveLength(1);
  });

  it('closes a socket that never signs in, or signs in wrongly', async () => {
    const silent = await client();
    expect(await silent.closed).toBe(4001);
    const wrong = await client();
    say(wrong.ws, { t: 'auth', token: 'nope', role: 'web' });
    expect(String((await wrong.next('error')).message)).toMatch(/sign-in has expired/);
    expect(await wrong.closed).toBe(4004);
    const badDevice = await client();
    say(badDevice.ws, { t: 'auth', token: 'tokA', role: 'desk', device: '../x' });
    expect(await badDevice.closed).toBe(4002);
  });

  it('answers an address it can’t read, or that isn’t its own, and goes on running', async () => {
    const ask = (path: string) =>
      new Promise<string>((done, fail) => {
        const c = connect((server.address() as AddressInfo).port, '127.0.0.1', () =>
          c.write(`GET ${path} HTTP/1.1\r\nHost: x\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n`));
        let got = '';
        c.on('data', (d) => (got += d));
        c.on('close', () => done(got.split('\r\n')[0]!));
        c.on('error', fail);
      });
    for (const path of ['//', 'http://[', '//relay', '/other', '/relay/x', '*']) expect(await ask(path)).toBe('HTTP/1.1 404 Not Found');
    await desk();
    expect(relay.hub.counts().desks).toBe(1);
  });

  it('reads no more than a sign-in from somebody it doesn’t know yet', async () => {
    const c = await client();
    say(c.ws, { t: 'auth', token: 'tokA', role: 'web', more: 'x'.repeat(40_000) });
    expect(await c.closed).toBe(4002);
  });

  it('lets go of an end that stops reading, rather than keep what it is sent', () => {
    const said: string[] = [];
    const ws = { OPEN: 1, readyState: 1, bufferedAmount: 0, send: (m: string) => said.push(m), terminate: () => said.push('ended') };
    const hub = new RelayHub();
    hub.addDesk({ ws, role: 'desk', userId: 'u', alive: true, device: 'pc-000000001', name: 'PC', since: 0 } as never);
    const web = { ws: { ...ws, send: () => undefined }, role: 'web', userId: 'u', alive: true, links: new Set<string>() } as never;
    hub.open(web, 'pc-000000001');
    const link = JSON.parse(said.pop()!).link as string;
    hub.forward(web, link, 'one');
    expect(JSON.parse(said.pop()!).data).toBe('one');
    ws.bufferedAmount = MAX_WAITING_BYTES + 1;
    hub.forward(web, link, 'two');
    expect(said).toEqual(['ended']);
  });

  it('ignores everything before sign-in', async () => {
    await desk();
    const c = await client();
    say(c.ws, { t: 'open', device: 'pc-000000001' });
    say(c.ws, { t: 'list' });
    await expect(c.next('desks', 150)).rejects.toThrow();
    await expect(c.next('opened', 50)).rejects.toThrow();
  });

  it('keeps a PC name to plain text of a sensible length', async () => {
    const browser = await web();
    await browser.next('desks');
    await desk('tokA', 'pc-000000002', `Long\u0000name ${'x'.repeat(200)}`);
    const [d] = (await browser.next('desks')).desks as { name: string }[];
    expect(d!.name.length).toBeLessThanOrEqual(60);
    expect(d!.name).not.toMatch(/\u0000/);
  });
});

/* A socket was checked once, when it opened, so a browser signed out from Signed-in devices kept
   using the PC for as long as its tab stayed open. */
describe('a sign-in that ends while its socket is open', () => {
  const PHONE = 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';
  const PC = 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
  const live = new Set<string>();
  const TOK: Record<string, { sessionId?: string; expiresAt?: number }> = {
    pc: { sessionId: PC },
    // Its token has run out already; its sign-in hasn't ended.
    phone: { sessionId: PHONE, expiresAt: Date.now() - 1000 },
    nosession: { expiresAt: Date.now() - 1000 },
  };
  let clock = 0;

  beforeEach(async () => {
    relay.close();
    live.clear();
    live.add(PC).add(PHONE);
    clock = 0;
    watchSessions(async (id) => live.has(id), () => clock);
    relay = attachRelay(server, async (t) => ({ userId: 'user-a', ...TOK[t] }), { recheckMs: 40, sessionAlive, onSessionGone });
  });

  async function linked() {
    const pc = await desk('pc');
    const phone = await web('phone');
    say(phone.ws, { t: 'open', device: 'pc-000000001' });
    const link = (await phone.next('opened')).link;
    return { pc, phone, link };
  }

  it('is cut off at once when it is signed out here, and its frames reach nobody', async () => {
    const { pc, phone, link } = await linked();
    const app = Fastify();
    app.addHook('onRequest', async (req) => {
      req.principal = { userId: 'user-a', sessionId: PC };
    });
    registerDevices(app, { list: async () => [], remove: async () => 1, removeOthers: async () => 0, exists: async () => true });
    expect((await app.inject({ method: 'DELETE', url: `/account/devices/${PHONE}` })).statusCode).toBe(200);
    say(phone.ws, { t: 'to', link, data: 'SEALED' });
    expect(String((await phone.next('error')).message)).toMatch(/signed out/);
    expect(await phone.closed).toBe(4004);
    expect((await pc.next('closed')).link).toBe(link);
    await expect(pc.next('from', 100)).rejects.toThrow();
    expect(relay.hub.counts()).toEqual({ desks: 1, webs: 0, links: 0 });
    await app.close();
  });

  it('is cut off when it was signed out somewhere else, once the check notices', async () => {
    const { pc, phone } = await linked();
    live.delete(PHONE);
    clock = 61_000; // past devices.ts's minute of memory
    expect(await phone.closed).toBe(4004);
    await pc.next('closed');
    expect(relay.hub.counts()).toEqual({ desks: 1, webs: 0, links: 0 });
  });

  it('stays while the sign-in lives, though the token it opened with ran out', async () => {
    const { pc, phone, link } = await linked();
    await new Promise((r) => setTimeout(r, 150));
    say(phone.ws, { t: 'to', link, data: 'SEALED' });
    expect((await pc.next('from')).data).toBe('SEALED');
  });

  it('goes by the token when it names no session', async () => {
    const c = await web('nosession');
    expect(await c.closed).toBe(4004);
  });

  it('takes one sign-in per socket, however many are sent at once', async () => {
    const c = await client();
    for (let i = 0; i < 3; i++) say(c.ws, { t: 'auth', token: 'phone', role: 'web' });
    await c.next('ready');
    await new Promise((r) => setTimeout(r, 60));
    expect(relay.hub.counts().webs).toBe(1);
    c.ws.close();
    await c.closed;
    await new Promise((r) => setTimeout(r, 60));
    expect(relay.hub.counts().webs).toBe(0);
  });
});

/* On 2026-12-28 a copy of the server with 512 MB was ended through the relay in two ways: 60 sockets that never signed
   in, each with most of a 16 MB message sent, and one account's eight tabs that stopped reading. */
describe('what the relay will hold', () => {
  const MB = 1024 * 1024;
  const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

  function again(opts: RelayOptions) {
    relay.close();
    relay = attachRelay(server, verify, { pingMs: 60_000, ...opts });
  }

  /** The start of a message `size` long, of which `sent` bytes come: `ws` itself can't send half of one. */
  function half(ws: WebSocket, size: number, sent: number) {
    const head = Buffer.alloc(14);
    head[0] = 0x81;
    head[1] = 0x80 | 127;
    head.writeBigUInt64BE(BigInt(size), 2);
    const raw = (ws as unknown as { _socket: import('node:net').Socket })._socket;
    raw.on('error', () => undefined);
    raw.write(Buffer.concat([head, Buffer.alloc(sent)]));
  }

  async function link(browser: Awaited<ReturnType<typeof web>>, pc: Awaited<ReturnType<typeof desk>>) {
    say(browser.ws, { t: 'open', device: 'pc-000000001' });
    const { link: id } = (await browser.next('opened')) as { link: string };
    await pc.next('open');
    return id;
  }

  it('hangs up on somebody not signed in who sends more than a sign-in, before the message is whole', async () => {
    again({ authTimeoutMs: 60_000 });
    const c = await client();
    half(c.ws, 15 * MB, MB);
    expect(await c.closed).toBe(1006);
  });

  it('with too many that haven’t said who they are, the oldest makes room and signing in still works', async () => {
    again({ authTimeoutMs: 60_000, maxStrangers: 2 });
    const [first, second] = [await client(), await client()];
    const me = await web(); // the third
    expect(await first.closed).toBe(1006);
    // Somebody signed in is no longer one of them, so two more fit beside the one that is left… and then it goes.
    await client();
    expect(second.ws.readyState).toBe(WebSocket.OPEN);
    await client();
    expect(await second.closed).toBe(1006);
    say(me.ws, { t: 'list' });
    await me.next('desks');
  });

  it('lets an account begin so much and no more, and leaves the others alone', async () => {
    const theirs = await web('tokB');
    const tabs = [await web(), await web(), await web()];
    for (const t of tabs) half(t.ws, 15 * MB, 14 * MB);
    expect(14 * MB * 3).toBeGreaterThan(MAX_RECEIVING_PER_USER);
    expect(await Promise.race(tabs.map((t) => t.closed))).toBe(1006);
    say(theirs.ws, { t: 'list' });
    await theirs.next('desks');
  });

  it('with everybody’s room for half messages out, the oldest goes, not whoever sends next', async () => {
    const sitting = [];
    for (const [t, id] of [['tokC', 'c'], ['tokD', 'd'], ['tokE', 'e']] as const) {
      USERS[t] = `user-${id}`;
      const w = await web(t);
      half(w.ws, 16 * MB - 1, 15 * MB);
      sitting.push(w);
    }
    const pc = await desk();
    const browser = await web();
    const id = await link(browser, pc);
    for (let i = 0; i < 4; i++) {
      say(browser.ws, { t: 'to', link: id, data: `${i}:${'A'.repeat(4 * MB)}` });
      expect(((await pc.next('from', 5000)).data as string).slice(0, 2)).toBe(`${i}:`);
    }
    expect(await sitting[0]!.closed).toBe(1006);
    expect(sitting.at(-1)!.ws.readyState).toBe(WebSocket.OPEN);
  }, 20_000);

  it('slows an account that sends more than its share, loses none of it, and leaves others at full speed', async () => {
    again({ authTimeoutMs: 60_000, perSecond: 400 });
    const pc = await desk();
    const browser = await web();
    const id = await link(browser, pc);
    let got = 0;
    pc.ws.on('message', (m) => { if (m.toString().includes('"from"')) got++; });
    const t0 = Date.now();
    // Long enough for several reads of the socket: it is paused between two of them.
    const many = Array.from({ length: 1200 }, (_, i) => `${i}:${'x'.repeat(250)}`);
    for (const data of many) say(browser.ws, { t: 'to', link: id, data });
    const theirs = await web('tokB');
    const t1 = Date.now();
    say(theirs.ws, { t: 'list' });
    await theirs.next('desks');
    expect(Date.now() - t1).toBeLessThan(500);
    await vi.waitFor(() => expect(got).toBe(1200), { timeout: 8000, interval: 20 });
    expect(Date.now() - t0).toBeGreaterThan(1000); // 400 at once and 400 a second, but for the last read
    for (const data of many) expect((await pc.next('from')).data).toBe(data);
  }, 15_000);

  it('counts only what isn’t whole yet: long use of a link never adds up to the limit', async () => {
    const pc = await desk();
    const browser = await web();
    const id = await link(browser, pc);
    const data = 'A'.repeat(12 * MB);
    const rounds = Math.ceil(MAX_RECEIVING_ALL / data.length) + 2;
    for (let i = 0; i < rounds; i++) {
      say(browser.ws, { t: 'to', link: id, data: `${i}:${data}` });
      const got = (await pc.next('from', 10_000)).data as string;
      expect([got.length, got.slice(0, got.indexOf(':'))]).toEqual([data.length + `${i}:`.length, String(i)]);
    }
  }, 30_000);

  it('keeps big and small frames whole and in order when they are sent at once', async () => {
    const pc = await desk();
    const browser = await web();
    const id = await link(browser, pc);
    const sizes = Array.from({ length: 30 }, (_, i) => (i % 3 ? 10 : 3 * MB));
    sizes.forEach((n, i) => say(browser.ws, { t: 'to', link: id, data: `${i}:${'A'.repeat(n)}` }));
    for (const [i, n] of sizes.entries()) {
      const got = (await pc.next('from', 10_000)).data as string;
      expect([got.slice(0, got.indexOf(':')), got.length]).toEqual([String(i), n + `${i}:`.length]);
    }
  }, 30_000);

  it('closes an end that has stopped reading, and the other one goes on', async () => {
    again({ authTimeoutMs: 60_000, stuckMs: 300 });
    const pc = await desk();
    const browser = await web();
    const id = await link(browser, pc);
    pc.ws.pause();
    // Past what the two sockets themselves hold, so that some of it has to wait here.
    for (let i = 0; i < 3; i++) say(browser.ws, { t: 'to', link: id, data: 'A'.repeat(12 * MB) });
    expect((await browser.next('closed', 5000)).link).toBe(id);
    expect(relay.hub.counts()).toMatchObject({ desks: 0, webs: 1 });
    say(browser.ws, { t: 'list' });
    await browser.next('desks', 5000);
  }, 15_000);

  it('doesn’t wait for an answer from one that never signed in', async () => {
    again({ authTimeoutMs: 50 });
    const c = await client();
    c.ws.pause(); // so it never answers the goodbye
    await wait(1400);
    expect(await new Promise((r) => server.getConnections((_e, n) => r(n)))).toBe(0);
  });
});
