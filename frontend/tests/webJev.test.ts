/* Jev inside a reply (web/backend.ts runTurn): what is sent, the one retry, the labels. */
import { describe, expect, it } from 'vitest';
import type { StreamEvent } from '../../web/client/src/model';
import { WEB_API, WebBackend } from '../src/web/backend';
import { memoryKV } from '../src/web/store';
import { TESTER_PROFILE_NAME } from '../../web/client/src/model/testerCredit';

const call = (b: WebBackend, method: string, path: string, body?: unknown) => b.handle(method, new URL(WEB_API + path), body);
const OK: StreamEvent[] = [{ type: 'model', model: 'meta-llama/llama-3.3-70b-instruct:free' }, { type: 'token', text: 'fine' }, { type: 'done', finishReason: 'stop' }];
const BUSY: StreamEvent[] = [{ type: 'error', code: 'provider_rate_limited', message: '429', retryable: true }];

/** A model that answers each request with the next script, and remembers what it was sent. */
function router(scripts: StreamEvent[][]) {
  const sent: { model: string; extraBody?: unknown }[] = [];
  return {
    sent,
    async *stream(req: { profile: { model: string; extraBody?: unknown } }) {
      sent.push({ model: req.profile.model, extraBody: req.profile.extraBody });
      for (const e of scripts.shift() ?? OK) yield e;
    },
  };
}

async function setup(scripts: StreamEvent[][], opts: { budget?: number; free?: { today: number; lastMinute: number }; model?: string } = {}) {
  const r = router(scripts);
  const stats: any[] = [];
  const used = opts.budget ?? 0;
  const b = new WebBackend({
    kv: memoryKV(),
    router: r as never,
    flushMs: 1,
    reportTurn: (x) => stats.push(x),
    testerUsage: async () => ({
      fiveHour: { usedUsd: used, limitUsd: 0.15 },
      week: { usedUsd: 0, limitUsd: 0.4 },
      month: { usedUsd: 0, limitUsd: 1, resetsAt: 0 },
      pausedUntil: null,
      pausedWindow: null,
    }),
    jevStatus: async () => (opts.free ? { ...opts.free, dayLimit: 50, minuteLimit: 20 } : { today: 0, lastMinute: 0, dayLimit: 50, minuteLimit: 20 }),
  });
  await call(b, 'POST', '/models', { name: TESTER_PROFILE_NAME, base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: opts.model ?? 'openrouter/auto', api_key: 'k' });
  const cid = ((await call(b, 'POST', '/conversations', { title: 'New Chat' })).json as any).id;
  return { b, r, stats, cid };
}

async function ask(b: WebBackend, cid: string, text: string) {
  await call(b, 'POST', `/conversations/${cid}/turns`, { text });
  for (let i = 0; i < 200; i++) {
    const turns = ((await call(b, 'GET', `/conversations/${cid}/history`)).json as any).turns;
    const last = turns[turns.length - 1];
    if (last && ['completed', 'failed', 'cancelled'].includes(last.status)) return last;
    await new Promise((res) => setTimeout(res, 5));
  }
  throw new Error('no answer');
}

describe('Jev in a reply', () => {
  it('an easy message is sent to the free router and labelled; the model that answered is kept', async () => {
    const { b, r, stats, cid } = await setup([OK]);
    const turn = await ask(b, cid, 'hello there');
    expect(r.sent).toEqual([{ model: 'openrouter/free', extraBody: undefined }]);
    expect(turn.model).toBe('Jev · free');
    expect(stats[0]).toMatchObject({ tier: 'free', served_model: 'meta-llama/llama-3.3-70b-instruct:free', reason: 'easy message' });
  });

  it('a hard message goes to the Auto Router with a cost tier, and its follow-up keeps it', async () => {
    const { b, r, cid } = await setup([OK, OK]);
    await ask(b, cid, 'Refactor this TypeScript to remove the any types');
    expect(r.sent[0]).toEqual({ model: 'openrouter/auto', extraBody: { plugins: [{ id: 'auto-router', cost_tier: 'medium' }] } });
    await ask(b, cid, 'continue');
    expect(r.sent[1]!.model).toBe('openrouter/auto');
  });

  it('free models busy before any word: one cheap paid retry, recorded as switched', async () => {
    const { b, r, stats, cid } = await setup([BUSY, OK]);
    const turn = await ask(b, cid, 'hello');
    expect(turn.status).toBe('completed');
    expect(r.sent.map((x) => x.model)).toEqual(['openrouter/free', 'openrouter/auto']);
    expect(r.sent[1]!.extraBody).toEqual({ plugins: [{ id: 'auto-router', cost_tier: 'low' }] });
    expect(turn.model).toBe('Jev · low');
    expect(stats[0]).toMatchObject({ tier: 'low', rerouted: true, reason: 'free models busy' });
  });

  it('busy and the budget nearly spent: no paid retry, and a sentence saying why', async () => {
    const { b, r, cid } = await setup([BUSY], { budget: 0.13 });
    const turn = await ask(b, cid, 'hello');
    expect(r.sent).toHaveLength(1);
    expect(turn.status).toBe('failed');
    expect(turn.error.message).toContain('free models are busy');
  });

  it('a failure after words were shown is not retried', async () => {
    const midway: StreamEvent[] = [{ type: 'token', text: 'Hal' }, { type: 'error', code: 'provider_rate_limited', message: '429', retryable: true }];
    const { b, r, cid } = await setup([midway]);
    const turn = await ask(b, cid, 'hello');
    expect(r.sent).toHaveLength(1);
    expect(turn.status).toBe('failed');
  });

  it('today’s free requests used up: even easy messages go to the cheap paid tier', async () => {
    const { b, r, cid } = await setup([OK], { free: { today: 50, lastMinute: 0 } });
    await ask(b, cid, 'hello');
    expect(r.sent[0]).toEqual({ model: 'openrouter/auto', extraBody: { plugins: [{ id: 'auto-router', cost_tier: 'low' }] } });
  });

  it('a model the person picked on beta credit is left alone', async () => {
    const { b, r, cid } = await setup([OK], { model: 'anthropic/claude-haiku' });
    const turn = await ask(b, cid, 'Refactor this TypeScript');
    expect(r.sent).toEqual([{ model: 'anthropic/claude-haiku', extraBody: undefined }]);
    expect(turn.model).toBe('anthropic/claude-haiku');
  });
});

describe('no model when a message is sent', () => {
  it('tries the beta credit again, and says why it failed instead of "No model"', async () => {
    let tries = 0;
    const b = new WebBackend({
      kv: memoryKV(),
      router: router([]) as never,
      flushMs: 1,
      claimCredit: async () => {
        tries++;
        return 'Your beta credit couldn’t be set up: OpenRouter turned down the request.';
      },
    });
    const cid = ((await call(b, 'POST', '/conversations', { title: 'New Chat' })).json as any).id;
    const turn = await ask(b, cid, 'hello');
    expect(tries).toBe(1);
    expect(turn.status).toBe('failed');
    expect(turn.error.message).toContain('OpenRouter turned down');
  });

  it('a credit that arrives on that try answers the message', async () => {
    const r = router([OK]);
    const b: WebBackend = new WebBackend({
      kv: memoryKV(),
      router: r as never,
      flushMs: 1,
      claimCredit: async () => {
        await call(b, 'POST', '/models', { name: TESTER_PROFILE_NAME, base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: 'openrouter/auto', api_key: 'k' });
        return null;
      },
    });
    const cid = ((await call(b, 'POST', '/conversations', { title: 'New Chat' })).json as any).id;
    const turn = await ask(b, cid, 'hello');
    expect(turn.status).toBe('completed');
    expect(r.sent).toHaveLength(1);
  });
});
