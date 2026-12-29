/* A chat is paid for once and then read back (promptCache.ts). Until 2026-12-29 the web asked for none of it. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { anthropicProvider, makeOpenAICompatProvider } from './providers';
import { markForCache, needsCacheMarkers, sessionKey } from './promptCache';
import type { ModelRequest, StreamEvent } from './types';

const LONG = 'The rules of this app, the same with every message. '.repeat(120);
const talk = [
  { role: 'user' as const, content: 'one' },
  { role: 'assistant' as const, content: 'two' },
  { role: 'user' as const, content: 'three' },
];
const MARK = { type: 'ephemeral' };
const openrouter = makeOpenAICompatProvider({ id: 'openrouter', defaultBaseUrl: 'https://openrouter.ai/api/v1' });

/** What was sent, and what came back, with `lines` as the service's answer. */
async function ask(provider: { stream: (r: ModelRequest) => AsyncGenerator<StreamEvent> }, model: string, over: Partial<ModelRequest> = {}, lines: unknown[] = [], baseUrl?: string) {
  let body: any = null;
  vi.stubGlobal('fetch', vi.fn(async (_: unknown, init: RequestInit) => {
    body = JSON.parse(String(init.body));
    return new Response([...lines, '[DONE]'].map((l) => `data: ${typeof l === 'string' ? l : JSON.stringify(l)}\n\n`).join(''), { headers: { 'content-type': 'text/event-stream' } });
  }));
  const said: StreamEvent[] = [];
  for await (const e of provider.stream({ system: LONG, messages: talk, conversationId: 'conv_abc', profile: { provider: 'openrouter', model, apiKey: 'k', baseUrl }, ...over })) said.push(e);
  return { body, said };
}

describe('paying for a chat once', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('marks the rules and the end of the chat for a family that keeps only what is marked', async () => {
    const { body } = await ask(openrouter, 'anthropic/claude-sonnet-5.6');
    expect(body.messages[0]).toEqual({ role: 'system', content: [{ type: 'text', text: LONG, cache_control: MARK }] });
    expect(body.messages.slice(1, 3)).toEqual(talk.slice(0, 2));
    expect(body.messages[3]).toEqual({ role: 'user', content: [{ type: 'text', text: 'three', cache_control: MARK }] });
  });

  it('sends the others the words as they were: they keep them by themselves', async () => {
    const { body } = await ask(openrouter, 'deepseek/deepseek-v4.1-flash');
    expect(body.messages).toEqual([{ role: 'system', content: LONG }, ...talk]);
    for (const m of ['openai/gpt-5.5', 'x-ai/grok-4', 'moonshotai/kimi-k3', 'qwen/qwen3-8b']) expect(needsCacheMarkers(m), m).toBe(false);
    for (const m of ['anthropic/claude-opus-5.6:beta', '~anthropic/claude', 'google/gemini-3-pro', 'qwen/qwen-max']) expect(needsCacheMarkers(m), m).toBe(true);
  });

  it('keeps what is said for one message out of what is kept', async () => {
    const forNow = '\n\nHow to do slides well.';
    const { body } = await ask(openrouter, 'anthropic/claude-sonnet-5.6', { systemForNow: forNow });
    expect(body.messages[0].content).toEqual([{ type: 'text', text: LONG, cache_control: MARK }, { type: 'text', text: forNow }]);
    // It stands before the chat, so the next message could read none of that back.
    expect(body.messages[3]).toEqual(talk[2]);
    const other = await ask(openrouter, 'openai/gpt-5.5', { systemForNow: forNow });
    expect(other.body.messages[0]).toEqual({ role: 'system', content: LONG + forNow });
  });

  it('marks nothing too short to be kept, nor a first message that has nothing before it', () => {
    expect(markForCache('Short.', '', talk)).toEqual({ system: 'Short.', conversation: talk });
    expect(markForCache(LONG, '', talk.slice(0, 1)).conversation).toEqual(talk.slice(0, 1));
  });

  it('puts the mark on the words beside a picture, not on the picture', () => {
    const picture = { type: 'image_url', image_url: { url: 'data:image/png;base64,AA' } };
    const { conversation } = markForCache(LONG, '', [...talk.slice(0, 2), { role: 'user', content: [{ type: 'text', text: 'what is this' }, picture] }]);
    expect(conversation[2].content).toEqual([{ type: 'text', text: 'what is this', cache_control: MARK }, picture]);
  });

  it('keeps a chat on one supplier of OpenRouter, without giving away which chat it is', async () => {
    const ids = [];
    for (const conversationId of ['conv_abc', 'conv_abc', 'conv_other']) ids.push((await ask(openrouter, 'deepseek/deepseek-v4.1-flash', { conversationId })).body.session_id);
    expect(ids[0]).toMatch(/^[0-9a-f]{32}$/);
    expect(ids[0]).toBe(ids[1]);
    expect(ids[2]).not.toBe(ids[0]);
    // The desktop makes the same one of the same chat (gateway.py `_session_key`).
    expect(await sessionKey('conv_abc')).toBe(ids[0]);
    const elsewhere = await ask(openrouter, 'llama', {}, [], 'https://api.groq.com/openai/v1');
    expect(elsewhere.body).not.toHaveProperty('session_id');
  });

  it('counts what was read back, on both routes', async () => {
    const or = await ask(openrouter, 'openai/gpt-5.5', {}, [{ choices: [{ delta: { content: 'hi' }, finish_reason: 'stop' }], usage: { prompt_tokens: 1000, completion_tokens: 5, prompt_tokens_details: { cached_tokens: 800 } } }]);
    expect(or.said.find((e) => e.type === 'usage')).toMatchObject({ inputTokens: 1000, outputTokens: 5, cachedTokens: 800 });
    const own = await ask(anthropicProvider, 'claude-sonnet-5-6', { systemForNow: 'Now.' }, [
      { type: 'message_start', message: { usage: { input_tokens: 2, cache_read_input_tokens: 900, cache_creation_input_tokens: 98 } } },
      { type: 'message_delta', delta: { stop_reason: 'end_turn' }, usage: { output_tokens: 5 } },
    ]);
    expect(own.body.system).toEqual([{ type: 'text', text: LONG, cache_control: MARK }, { type: 'text', text: 'Now.' }]);
    expect(own.said.find((e) => e.type === 'usage')).toEqual({ type: 'usage', inputTokens: 1000, outputTokens: 5, cachedTokens: 900 });
  });
});
