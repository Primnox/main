/* The daily limit on the person's own key, and the one more try after a blank reply (web/backend.ts). */
import { describe, expect, it } from 'vitest';
import type { StreamEvent } from '../../web/client/src/model';
import { TESTER_PROFILE_NAME } from '../../web/client/src/model/testerCredit';
import { WEB_API, WebBackend } from '../src/web/backend';
import { memoryKV } from '../src/web/store';

const says = (text: string, costUsd?: number): StreamEvent[] => [
  ...(text ? [{ type: 'token', text } as const] : []),
  { type: 'usage', inputTokens: 100, outputTokens: 10, costUsd },
  { type: 'done', finishReason: 'stop' },
];

async function setup(scripts: StreamEvent[][], profile: Record<string, string> = {}) {
  let asked = 0;
  const stats: any[] = [];
  const b = new WebBackend({
    kv: memoryKV(),
    router: { async *stream() { asked++; for (const e of scripts.shift() ?? says('fine', 0.1)) yield e; } } as never,
    flushMs: 1,
    reportTurn: (x) => void stats.push(x),
  });
  const call = async (method: string, path: string, body?: unknown) => b.handle(method, new URL(WEB_API + path), body) as Promise<{ status: number; json: any }>;
  await call('POST', '/models', { name: 'Mine', base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: 'deepseek/deepseek-v4.1-flash', api_key: 'k', ...profile });
  const cid = (await call('POST', '/conversations', { title: 'New Chat' })).json.id;
  const ask = async (text: string) => {
    await call('POST', `/conversations/${cid}/turns`, { text });
    for (let i = 0; i < 300; i++) {
      const { turns } = (await call('GET', `/conversations/${cid}/history`)).json;
      const last = turns[turns.length - 1];
      if (last && ['completed', 'failed', 'cancelled'].includes(last.status)) return last;
      await new Promise((r) => setTimeout(r, 5));
    }
    throw new Error('no answer');
  };
  return { call, ask, stats, asked: () => asked };
}

describe('the daily limit on the web', () => {
  it('counts what replies cost, stops at the limit without asking a model, and goes on when allowed', async () => {
    const { call, ask, asked } = await setup([says('a', 0.2), says('b', 0.2), says('c', 0.1)]);
    expect((await ask('one')).status).toBe('completed');
    expect((await call('GET', '/spend')).json).toMatchObject({ limit: 0.25, spent: 0.2, requests: 1, reached: false });
    await ask('two');
    const stopped = await ask('three');
    expect(stopped.error).toMatchObject({ code: 'spend_limit', retryable: false });
    expect(stopped.error.message).toContain('Today’s limit of $0.25');
    expect(asked()).toBe(2);
    expect((await call('POST', '/spend/allow')).json.allowed).toBeCloseTo(0.65);
    expect((await ask('three')).status).toBe('completed');
  });

  it('can be changed or taken off, and a wrong one is refused in words', async () => {
    const { call, ask } = await setup([says('a', 5)]);
    expect((await call('PUT', '/spend', { limit: 0 })).json).toMatchObject({ limit: 0, allowed: 0 });
    await ask('one');
    expect((await ask('two')).status).toBe('completed');
    for (const limit of [-1, 'lots', 99_999]) expect(await call('PUT', '/spend', { limit })).toMatchObject({ status: 400, json: { detail: { message: expect.stringContaining('Give the limit as dollars') } } });
  });

  it('a reply with no price is said to have none', async () => {
    const { call, ask } = await setup([says('a')]);
    await ask('one');
    expect((await call('GET', '/spend')).json).toMatchObject({ spent: 0, requests: 1, unpriced: 1 });
  });

  it.each([{ name: TESTER_PROFILE_NAME }, { model: 'maker/thing:free' }, { base_url: 'http://localhost:11434/v1' }])('beta credit, free and local models are not counted: %o', async (p) => {
    const { call, ask } = await setup([says('a', 9), says('b', 9)], p);
    await ask('one');
    expect((await ask('two')).status).toBe('completed');
    expect((await call('GET', '/spend')).json.requests).toBe(0);
  });
});

describe('a blank reply on the web', () => {
  it('is asked for once more by itself, and both are counted', async () => {
    const { call, ask, asked } = await setup([says('', 0.01), says('Here.', 0.01)]);
    const t = await ask('one');
    expect(t.assistant_message.text).toBe('Here.');
    expect(asked()).toBe(2);
    expect((await call('GET', '/spend')).json.requests).toBe(2);
  });

  it('is an error after the second, not a third request', async () => {
    const { ask, asked } = await setup([says(''), says(' ')]);
    expect((await ask('one')).error.code).toBe('empty_reply');
    expect(asked()).toBe(2);
  });
});
