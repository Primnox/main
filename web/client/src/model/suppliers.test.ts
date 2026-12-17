import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { makeOpenAICompatProvider } from './providers/openai-compat';
import { streamOf } from './sse';
import { blankReply, suppliersToSkip } from './suppliers';

const MIN = 60_000;
const DAY = 24 * 60 * MIN;
const T = Date.parse('2026-12-17T10:00:00Z');
// A model of its own for each test: what was seen is kept for the page.
let n = 0;
let model = '';
beforeEach(() => void (model = `maker/model-${n++}`));
afterEach(() => vi.restoreAllMocks());

const reply = (content: string, provider = 'Blank Co', out = 30, finish = 'stop') => [
  `data: ${JSON.stringify({ provider, choices: [{ delta: { content }, finish_reason: finish }] })}\n\n`,
  `data: ${JSON.stringify({ provider, choices: [], usage: { prompt_tokens: 5, completion_tokens: out, cost: 0.002 } })}\n\n`,
  'data: [DONE]\n\n',
];

/** Answers each request with the next reply (or status), and keeps what was asked. */
async function ask(base: string, ...answers: (string[] | number)[]) {
  const sent: any[] = [];
  globalThis.fetch = vi.fn(async (_u: unknown, init: RequestInit) => {
    sent.push(JSON.parse(String(init.body)));
    const a = answers.shift()!;
    return typeof a === 'number' ? new Response('{}', { status: a }) : new Response(streamOf(a), { status: 200 });
  }) as unknown as typeof fetch;
  const p = makeOpenAICompatProvider({ id: 'openrouter', defaultBaseUrl: base });
  const events: any[] = [];
  for await (const e of p.stream({ system: '', messages: [{ role: 'user', content: 'hi' }], profile: { provider: 'openrouter', model, apiKey: 'k' } })) events.push(e);
  return { sent, events };
}
const OR = 'https://openrouter.ai/api/v1';

describe('suppliers whose replies arrive blank', () => {
  it('one blank is ten minutes, two in a week is that week', () => {
    blankReply(model, 'Blank Co', T);
    expect(suppliersToSkip(model, T + 5 * MIN)).toEqual(['blank-co']);
    expect(suppliersToSkip(model, T + 11 * MIN)).toEqual([]);
    blankReply(model, 'Blank Co', T + DAY);
    expect(suppliersToSkip(model, T + 3 * DAY)).toEqual(['blank-co']);
    expect(suppliersToSkip(model, T + 9 * DAY)).toEqual([]);
    expect(suppliersToSkip('maker/other', T)).toEqual([]);
  });

  it('DeepSeek starts without the three that did it, and the latest to fail is never left out', () => {
    model = 'deepseek/deepseek-v4.1-flash-1214';
    expect(suppliersToSkip(model)).toEqual(['relace', 'pearl-research', 'sail-research']);
    for (let i = 0; i < 9; i++) blankReply(model, `Company ${i}`, T + i);
    expect(suppliersToSkip(model, T + 10)).toHaveLength(6);
    expect(suppliersToSkip(model, T + 10)[0]).toBe('company-8');
  });

  it('a blank reply is learned from, and the next request asks someone else', async () => {
    expect((await ask(OR, reply(''))).sent[0].provider).toBeUndefined();
    const next = await ask(OR, reply('Hello.', 'Good Co'));
    expect(next.sent[0].provider).toEqual({ ignore: ['blank-co'] });
    expect(next.events).toContainEqual(expect.objectContaining({ type: 'usage', costUsd: 0.002 }));
  });

  it('words, nothing written, or a reply cut at its length are nobody’s fault', async () => {
    for (const r of [reply('Hi'), reply('', 'Blank Co', 0), reply('', 'Blank Co', 30, 'length')]) await ask(OR, r);
    expect(suppliersToSkip(model)).toEqual([]);
  });

  it('asks without passing anyone over when that leaves nobody, and tells only OpenRouter', async () => {
    model = 'deepseek/deepseek-v4.1-flash';
    const { sent } = await ask(OR, 404, reply('Hi'));
    expect(sent.map((s) => !!s.provider)).toEqual([true, false]);
    expect((await ask('https://api.example.com/v1', reply('Hi'))).sent[0].provider).toBeUndefined();
  });
});
