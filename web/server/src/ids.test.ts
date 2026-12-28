import Fastify, { type FastifyInstance } from 'fastify';
import { beforeEach, describe, expect, it, vi } from 'vitest';

/* What a row is called is not counted in an account's room (room.ts), so no id may be long enough to keep anything in.
   2,600 letters in an event's conversation_id made 50 MB of room hold about 540 (2026-12-28). */

vi.mock('./config.js', () => ({ config: { rateLimitPerMin: 0, accountRoomMb: 0, accountFilesMb: 0, webUrl: 'https://web.test' } }));
let kept = 0;
vi.mock('./db.js', () => ({ tx: async () => (kept++, { sequence: '1' }), pool: { query: async () => ({ rows: [] }) } }));
vi.mock('./events.js', async (real) => ({ ...(await real<typeof import('./events.js')>()), appendEvent: async () => (kept++, { sequence: '1' }) }));
vi.mock('./auth.js', () => ({
  requireAuth: async (req: { principal?: unknown }) => {
    req.principal = { userId: 'u1', email: 'a@b.co' };
  },
  watchSessions: () => undefined,
}));
const { registerRoutes } = await import('./routes.js');

const id = (kind: string, n = 32) => `${kind}_${'a'.repeat(n)}`;
const chat = `conv_${'0f'.repeat(16)}`;
const long = 'Q7x'.repeat(870);
let app: FastifyInstance;
beforeEach(() => {
  kept = 0;
  app = Fastify({ routerOptions: { maxParamLength: 5000 } });
  registerRoutes(app, { sync: { schedule: () => undefined } } as never);
});
const post = async (url: string, payload: object) => (await app.inject({ method: 'POST', url, payload })).statusCode;

describe('ids are only ids', () => {
  const start = { turn_id: id('turn'), user_message_id: id('msg'), turn_created_event_id: id('evt'), user_message: {}, turn_created: {} };
  const event = { event_id: id('evt'), turn_id: id('turn'), conversation_id: chat, kind: 'token', payload: {} };
  const done = { conversation_id: chat, assistant_message_id: id('msg'), completion_event_id: id('evt'), assistant_message: {}, completion: {} };

  it('takes what the app sends', async () => {
    expect(await post(`/conversations/${chat}/turns`, start)).toBe(202);
    expect(await post(`/turns/${id('turn')}/events`, event)).toBe(200);
    expect(await post(`/turns/${id('turn')}/complete`, done)).toBe(200);
    expect(kept).toBe(3);
  });

  it('refuses text in place of a chat id, and an id without end', async () => {
    expect(await post(`/conversations/${long}/turns`, start)).toBe(400);
    expect(await post(`/conversations/${chat}/turns`, { ...start, turn_id: id('turn', 2600) })).toBe(400);
    for (const conversation_id of [long, '', 'a b', undefined, 7]) expect(await post(`/turns/${id('turn')}/events`, { ...event, conversation_id })).toBe(400);
    expect(await post(`/turns/${id('turn')}/events`, { ...event, event_id: id('evt', 2600) })).toBe(400);
    expect(await post(`/turns/${id('turn')}/complete`, { ...done, conversation_id: long })).toBe(400);
    expect(kept).toBe(0);
  });
});
