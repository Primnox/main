import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { WebSocket } from 'ws';
import { attachRelay } from './relay.js';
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
