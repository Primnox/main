import Fastify, { type FastifyInstance } from 'fastify';
import { beforeEach, describe, expect, it } from 'vitest';
import { describe as name, registerDevices, sessionAlive, toDevices, watchSessions, type DevicesDb, type SessionRow } from './devices.js';

const ME = '11111111-1111-1111-1111-111111111111';
const PHONE = 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';
const PC = 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
const LAPTOP = 'cccccccc-cccc-cccc-cccc-cccccccccccc';
const STRANGER = 'dddddddd-dddd-dddd-dddd-dddddddddddd';

let sessions: Map<string, { user: string; row: SessionRow }>;
let app: FastifyInstance;

const db: DevicesDb = {
  async list(u) { return [...sessions.values()].filter((s) => s.user === u).map((s) => s.row); },
  async remove(u, id) { const s = sessions.get(id); if (!s || s.user !== u) return 0; sessions.delete(id); return 1; },
  async removeOthers(u, keep) { let n = 0; for (const [id, s] of sessions) if (s.user === u && id !== keep) { sessions.delete(id); n++; } return n; },
  async exists(id) { return sessions.has(id); },
};

const row = (id: string, ua: string, last: string): SessionRow => ({ id, created_at: '2026-12-01T10:00:00Z', last_used: last, user_agent: ua });

beforeEach(async () => {
  sessions = new Map([
    [PHONE, { user: ME, row: row(PHONE, 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Mobile Safari/537.36', '2026-12-19T09:00:00Z') }],
    [PC, { user: ME, row: row(PC, 'Primnox desktop (Windows; Cyanexani)', '2026-12-19T12:00:00Z') }],
    [LAPTOP, { user: ME, row: row(LAPTOP, 'python-httpx/0.29.0', '2026-12-10T12:00:00Z') }],
    [STRANGER, { user: 'someone-else', row: row(STRANGER, 'Mozilla/5.0 (Windows NT 10.0) Firefox/140.0', '2026-12-19T12:00:00Z') }],
  ]);
  app = Fastify();
  app.register(async (r) => {
    // Stands in for requireAuth: signed in as ME, on the phone.
    r.addHook('preHandler', async (req) => { req.principal = { userId: ME, sessionId: req.headers['x-session'] as string ?? PHONE }; });
    registerDevices(r, db);
  });
  await app.ready();
});

describe('signed-in devices', () => {
  it('lists this account’s devices only, this one first, in words', async () => {
    const r = await app.inject({ method: 'GET', url: '/account/devices' });
    const list = r.json().devices;
    expect(list.map((d: any) => [d.name, d.kind, d.this_device])).toEqual([
      ['Chrome on Android', 'browser', true],
      ['Primnox on Cyanexani', 'desktop', false],
      ['Primnox desktop app', 'desktop', false],
    ]);
    expect(JSON.stringify(list)).not.toContain(STRANGER);
  });

  it('signs out another device, but not the one in use, nor someone else’s', async () => {
    expect((await app.inject({ method: 'DELETE', url: `/account/devices/${PC}` })).json()).toEqual({ ok: true });
    expect(sessions.has(PC)).toBe(false);
    const mine = await app.inject({ method: 'DELETE', url: `/account/devices/${PHONE}` });
    expect(mine.statusCode).toBe(409);
    expect(mine.json().error).toMatch(/Use Sign out/);
    const theirs = await app.inject({ method: 'DELETE', url: `/account/devices/${STRANGER}` });
    expect(theirs.statusCode).toBe(404);
    expect(sessions.has(STRANGER)).toBe(true);
    expect((await app.inject({ method: 'DELETE', url: '/account/devices/not-an-id' })).statusCode).toBe(400);
  });

  it('signs out every other device at once', async () => {
    const r = await app.inject({ method: 'POST', url: '/account/devices/sign-out-others' });
    expect(r.json()).toEqual({ signed_out: 2 });
    expect([...sessions.keys()].sort()).toEqual([PHONE, STRANGER].sort());
  });

  it('a signed-out device is turned away within a minute, and at once when it was signed out here', async () => {
    let t = 0;
    watchSessions((id) => db.exists(id), () => t);
    expect(await sessionAlive(LAPTOP)).toBe(true);
    sessions.delete(LAPTOP);                 // signed out somewhere else
    expect(await sessionAlive(LAPTOP)).toBe(true);   // still remembered as alive…
    t += 61_000;
    expect(await sessionAlive(LAPTOP)).toBe(false);  // …for a minute at most
    await app.inject({ method: 'DELETE', url: `/account/devices/${PC}` });
    expect(await sessionAlive(PC)).toBe(false);      // signed out here: at once
    expect(await sessionAlive(undefined)).toBe(true);
  });

  it('stays signed out when the database was being asked about it at that moment', async () => {
    let answer = (_: boolean) => undefined as void;
    watchSessions(() => new Promise((r) => (answer = r)));
    const asked = sessionAlive(PC);
    await app.inject({ method: 'DELETE', url: `/account/devices/${PC}` });
    answer(true); // what it saw before the row went
    expect(await asked).toBe(false);
    expect(await sessionAlive(PC)).toBe(false);
  });

  it('a failed lookup doesn’t sign anyone out', async () => {
    watchSessions(async () => { throw new Error('db down'); });
    expect(await sessionAlive(PHONE)).toBe(true);
  });

  it('names browsers and apps in words', () => {
    expect(name('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140 Safari/537.36 Edg/140').name).toBe('Edge on Windows');
    expect(name('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605 Version/18 Mobile Safari/604').name).toBe('Safari on iPhone or iPad');
    expect(name('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Firefox/140').name).toBe('Firefox on Mac');
    expect(name(null).name).toBe('Unknown device');
    expect(toDevices([], undefined)).toEqual([]);
  });
});
