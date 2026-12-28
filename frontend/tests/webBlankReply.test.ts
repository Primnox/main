/* The one more try after a blank reply (web/backend.ts). */
import { describe, expect, it } from 'vitest';
import type { StreamEvent } from '../../web/client/src/model';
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

describe('a blank reply on the web', () => {
  it('is asked for once more by itself, and both are counted', async () => {
    const { ask, asked } = await setup([says('', 0.01), says('Here.', 0.01)]);
    const t = await ask('one');
    expect(t.assistant_message.text).toBe('Here.');
    expect(asked()).toBe(2);
  });

  it('is an error after the second, not a third request', async () => {
    const { ask, asked } = await setup([says(''), says(' ')]);
    expect((await ask('one')).error.code).toBe('empty_reply');
    expect(asked()).toBe(2);
  });
});
