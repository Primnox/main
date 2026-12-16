/* Jev inside a reply (web/backend.ts runTurn): what is sent, the one retry, the labels. */
import { describe, expect, it } from 'vitest';
import type { StreamEvent } from '../../web/client/src/model';
import { WEB_API, WebBackend } from '../src/web/backend';
import { memoryKV } from '../src/web/store';
import { MODELS, type Decision } from '../../web/client/src/model/jev';
import { TESTER_PROFILE_NAME } from '../../web/client/src/model/testerCredit';

const call = (b: WebBackend, method: string, path: string, body?: unknown) => b.handle(method, new URL(WEB_API + path), body);
const OK: StreamEvent[] = [{ type: 'model', model: 'meta-llama/llama-3.3-70b-instruct:free' }, { type: 'token', text: 'fine' }, { type: 'done', finishReason: 'stop' }];
const BUSY: StreamEvent[] = [{ type: 'error', code: 'provider_rate_limited', message: '429', retryable: true }];

/** A model that answers each request with the next script, and remembers what it was sent. */
function router(scripts: StreamEvent[][]) {
  const sent: { model: string; extraBody?: unknown }[] = [];
  /** The web search tool, per request (kept apart so the routing checks stay about routing). */
  const tools: unknown[][] = [];
  const systems: string[] = [];
  return {
    sent,
    tools,
    systems,
    async *stream(req: { system?: string; profile: { model: string; extraBody?: Record<string, unknown> } }) {
      const { tools: t, ...rest } = req.profile.extraBody ?? {};
      tools.push((t as unknown[]) ?? []);
      systems.push(req.system ?? '');
      sent.push({ model: req.profile.model, extraBody: Object.keys(rest).length ? rest : undefined });
      for (const e of scripts.shift() ?? OK) yield e;
    },
  };
}

async function setup(scripts: StreamEvent[][], opts: { budget?: number; free?: { today: number; lastMinute: number }; model?: string; decisions?: (Decision | null)[] } = {}) {
  const r = router(scripts);
  const stats: any[] = [];
  const used = opts.budget ?? 0;
  const b = new WebBackend({
    kv: memoryKV(),
    router: r as never,
    flushMs: 1,
    reportTurn: (x) => stats.push(x),
    decide: async () => opts.decisions?.shift() ?? null,
    testerUsage: async () => ({
      fiveHour: { usedUsd: used, limitUsd: 0.15 },
      week: { usedUsd: 0, limitUsd: 0.4 },
      month: { usedUsd: 0, limitUsd: 1, resetsAt: 0 },
      pausedUntil: null,
      pausedWindow: null,
    }),
    jevStatus: async () => (opts.free ? { ...opts.free, dayLimit: 50, minuteLimit: 20 } : { today: 0, lastMinute: 0, dayLimit: 50, minuteLimit: 20 }),
  });
  await call(b, 'POST', '/models', { name: TESTER_PROFILE_NAME, base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: opts.model ?? 'typesafe/jev-router', api_key: 'k' });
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
  const LOW = { model: MODELS.low[0], extraBody: { models: MODELS.low, reasoning: { effort: 'low' } } };
  const simple = { level: 0.2, web: 0, artifact: 0 };
  const ordinary = { level: 1, web: 0, artifact: 0 };
  const hard = { level: 1.9, web: 0, artifact: 0.9 };

  it('Jev’s answer picks the model, and the label and the model that answered are kept', async () => {
    const { b, r, stats, cid } = await setup([OK], { decisions: [simple] });
    const turn = await ask(b, cid, 'hello there');
    expect(r.sent).toEqual([LOW]);
    expect(turn.model).toBe('Jev · low');
    expect(stats[0]).toMatchObject({ tier: 'low', served_model: 'meta-llama/llama-3.3-70b-instruct:free', reason: 'Jev: simple' });
  });

  it('a chat moved to the stronger model stays there for follow-ups, and through Jev being down', async () => {
    const { b, r, cid } = await setup([OK, OK, OK, OK], { decisions: [hard, ordinary, null, simple] });
    for (const t of ['design me a platform', 'add a login', 'and the colours?', 'thanks']) await ask(b, cid, t);
    expect(r.sent.map((x) => x.model)).toEqual([MODELS.medium[0], MODELS.medium[0], MODELS.medium[0], MODELS.low[0]]);
  });

  it('when something is to be made, the model is told to use an artifact for that message only', async () => {
    const { b, r, cid } = await setup([OK, OK], { decisions: [hard, simple] });
    await ask(b, cid, 'make a timer app');
    await ask(b, cid, 'thanks');
    expect(r.systems[0]).toContain('put it in an <artifact>');
    expect(r.systems[1]).not.toContain('put it in an <artifact>');
  });

  it('Jev busy before any word: one try on the free models, recorded as switched', async () => {
    const { b, r, stats, cid } = await setup([BUSY, OK]);
    const turn = await ask(b, cid, 'hello');
    expect(turn.status).toBe('completed');
    expect(r.sent.map((x) => x.model)).toEqual([MODELS.low[0], 'openrouter/free']);
    expect(turn.model).toBe('Jev · free');
    expect(stats[0]).toMatchObject({ tier: 'free', rerouted: true, reason: 'paid models busy' });
  });

  it('budget nearly spent: free models, and if they are busy too, a sentence saying why', async () => {
    const { b, r, cid } = await setup([BUSY], { budget: 0.13 });
    const turn = await ask(b, cid, 'hello');
    expect(r.sent.map((x) => x.model)).toEqual(['openrouter/free']);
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

  it('Jev busy and today’s free requests used up: no backup, the error is shown', async () => {
    const { b, r, cid } = await setup([BUSY], { free: { today: 50, lastMinute: 0 } });
    const turn = await ask(b, cid, 'hello');
    expect(r.sent).toHaveLength(1);
    expect(turn.status).toBe('failed');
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
        await call(b, 'POST', '/models', { name: TESTER_PROFILE_NAME, base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: 'typesafe/jev-router', api_key: 'k' });
        return null;
      },
    });
    const cid = ((await call(b, 'POST', '/conversations', { title: 'New Chat' })).json as any).id;
    const turn = await ask(b, cid, 'hello');
    expect(turn.status).toBe('completed');
    expect(r.sent).toHaveLength(1);
  });
});

describe('web search', () => {
  it('every OpenRouter request carries the search tool, and the model is told the date', async () => {
    const { b, r, cid } = await setup([OK]);
    await ask(b, cid, 'hello');
    expect(r.tools[0]).toEqual([expect.objectContaining({ type: 'openrouter:web_search' })]);
    expect(r.systems[0]).toMatch(/Today is \d{4}-\d{2}-\d{2}\. You can search the web/);
  });

  it('another provider gets no search tool and no search instructions', async () => {
    const r = router([OK]);
    const b = new WebBackend({ kv: memoryKV(), router: r as never, flushMs: 1 });
    await call(b, 'POST', '/models', { name: 'Mine', base_url: 'https://api.openai.com/v1', api_type: 'openai', model: 'gpt-x', api_key: 'k' });
    const cid = ((await call(b, 'POST', '/conversations', { title: 'New Chat' })).json as any).id;
    await ask(b, cid, 'hello');
    expect(r.tools[0]).toEqual([]);
    expect(r.systems[0]).not.toContain('search the web');
  });

  it('a reply that searched shows it as a step', async () => {
    const searched: StreamEvent[] = [{ type: 'token', text: 'It rained.' }, { type: 'usage', inputTokens: 900, outputTokens: 5, webSearches: 2 }, { type: 'done', finishReason: 'stop' }];
    const { b, cid } = await setup([searched]);
    const events: any[] = [];
    b.bus.attach({ deliver: (e: any) => events.push(e) } as any);
    await ask(b, cid, 'did it rain in Hyderabad today?');
    const steps = events.filter((e) => e.kind === 'tool.call' || e.kind === 'tool.result').map((e) => [e.kind, e.payload.name ?? e.payload.summary]);
    expect(steps).toEqual([['tool.call', 'web_search'], ['tool.result', 'searched the web 2 times']]);
  });
});
