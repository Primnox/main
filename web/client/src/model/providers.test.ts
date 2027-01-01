import { afterEach, describe, expect, it, vi } from 'vitest';
import { streamOf } from './sse';
import { openrouterProvider } from './providers';
import { makeOpenAICompatProvider } from './providers/openai-compat';
import { anthropicProvider } from './providers/anthropic';
import { geminiProvider } from './providers/gemini';
import { ModelRequest, StreamEvent } from './types';

const req = (over: Partial<ModelRequest> = {}): ModelRequest => ({
  system: 'be brief',
  messages: [{ role: 'user', content: 'hi' }],
  profile: { provider: 'openrouter', model: 'x', apiKey: 'k' },
  ...over,
});

function mockFetch(chunks: string[], init: ResponseInit = { status: 200 }) {
  globalThis.fetch = vi.fn(async () => new Response(streamOf(chunks), init)) as typeof fetch;
}

async function drain(gen: AsyncGenerator<StreamEvent>) {
  const events: StreamEvent[] = [];
  for await (const e of gen) events.push(e);
  return events;
}
const text = (events: StreamEvent[]) =>
  events.filter((e) => e.type === 'token').map((e) => (e as { text: string }).text).join('');

afterEach(() => vi.restoreAllMocks());

describe('openai-compat provider', () => {
  const p = makeOpenAICompatProvider({ id: 'openrouter', defaultBaseUrl: 'https://x/v1' });

  it('streams tokens, usage and a finish reason', async () => {
    mockFetch([
      'data: {"choices":[{"delta":{"content":"Hel"}}]}\n\n',
      'data: {"choices":[{"delta":{"content":"lo"},"finish_reason":"stop"}]}\n\n',
      'data: {"choices":[],"usage":{"prompt_tokens":10,"completion_tokens":2}}\n\n',
      'data: [DONE]\n\n',
    ]);
    const events = await drain(p.stream(req()));
    expect(text(events)).toBe('Hello');
    expect(events).toContainEqual({ type: 'usage', inputTokens: 10, outputTokens: 2 });
    expect(events.at(-1)).toEqual({ type: 'done', finishReason: 'stop' });
  });

  it('reads how many web searches OpenRouter ran', async () => {
    mockFetch([
      'data: {"choices":[{"delta":{"content":"Found it"},"finish_reason":"stop"}]}\n\n',
      'data: {"choices":[],"usage":{"prompt_tokens":900,"completion_tokens":40,"server_tool_use_details":{"tool_calls_requested":2,"tool_calls_executed":2,"web_search_requests":2}}}\n\n',
      'data: [DONE]\n\n',
    ]);
    const events = await drain(p.stream(req()));
    expect(events).toContainEqual({ type: 'usage', inputTokens: 900, outputTokens: 40, webSearches: 2 });
  });

  describe('a model that reads words only', () => {
    const picture = { type: 'image' as const, mime: 'image/png', data: 'AAAA' };
    const refusal = '{"error":{"message":"No endpoints found that support image input","code":404}}';
    const bodies = () => vi.mocked(globalThis.fetch).mock.calls.map((c) => JSON.parse(String(c[1]!.body)));

    it('is said as that when the picture came just now, not as a model that is gone', async () => {
      mockFetch([refusal], { status: 404 });
      const events = await drain(p.stream(req({ messages: [{ role: 'user', content: 'what is this?', attachments: [picture] }] })));
      expect(events).toEqual([expect.objectContaining({ type: 'error', code: 'no_pictures', retryable: false })]);
      expect(bodies()).toHaveLength(1);
    });

    it('goes on without one from earlier, and is told that it was there', async () => {
      const answers = [new Response(refusal, { status: 404 }), new Response(streamOf(['data: {"choices":[{"delta":{"content":"Yes"},"finish_reason":"stop"}]}\n\n', 'data: [DONE]\n\n']))];
      globalThis.fetch = vi.fn(async () => answers.shift()!) as typeof fetch;
      const events = await drain(p.stream(req({ messages: [{ role: 'user', content: 'what is this?', attachments: [picture] }, { role: 'assistant', content: 'A cat.' }, { role: 'user', content: 'sure?' }] })));
      expect(text(events)).toBe('Yes');
      const again = bodies()[1].messages;
      expect(JSON.stringify(again)).not.toContain('image_url');
      expect(JSON.stringify(again)).toContain('reads words only');
      expect(again.at(-1)).toEqual({ role: 'user', content: 'sure?' });
    });

    it('is not what every other refusal is taken for', async () => {
      mockFetch(['{"error":{"message":"No such model"}}'], { status: 404 });
      const events = await drain(p.stream(req({ messages: [{ role: 'user', content: 'hi', attachments: [picture] }] })));
      expect(events).toEqual([expect.objectContaining({ code: 'model_unavailable' })]);
    });
  });

  it('maps a 401 to provider_auth, not retryable', async () => {
    mockFetch(['nope'], { status: 401 });
    const events = await drain(p.stream(req()));
    expect(events).toHaveLength(1);
    expect(events[0]).toMatchObject({ type: 'error', code: 'provider_auth', retryable: false });
  });

  it('maps a 429 to provider_rate_limited, retryable', async () => {
    mockFetch(['slow down'], { status: 429 });
    const [e] = await drain(p.stream(req()));
    expect(e).toMatchObject({ type: 'error', code: 'provider_rate_limited', retryable: true });
  });
});

describe('anthropic provider', () => {
  it('translates the typed event stream', async () => {
    mockFetch([
      'event: message_start\ndata: {"type":"message_start","message":{"usage":{"input_tokens":7}}}\n\n',
      'event: content_block_delta\ndata: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Hi"}}\n\n',
      'event: message_delta\ndata: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":3}}\n\n',
      'event: message_stop\ndata: {"type":"message_stop"}\n\n',
    ]);
    const events = await drain(anthropicProvider.stream(req({ profile: { provider: 'anthropic', model: 'claude', apiKey: 'k' } })));
    expect(text(events)).toBe('Hi');
    expect(events).toContainEqual({ type: 'usage', inputTokens: 7, outputTokens: 3, cachedTokens: 0 });
    expect(events.at(-1)).toEqual({ type: 'done', finishReason: 'end_turn' });
  });

  it('sends the direct-browser-access header', async () => {
    const spy = vi.fn(
      (_url: string, _init: RequestInit): Promise<Response> =>
        Promise.resolve(
          new Response(streamOf(['event: message_stop\ndata: {"type":"message_stop"}\n\n']), {
            status: 200,
          }),
        ),
    );
    globalThis.fetch = spy as unknown as typeof fetch;
    await drain(anthropicProvider.stream(req({ profile: { provider: 'anthropic', model: 'c', apiKey: 'k' } })));
    const init = spy.mock.calls[0]![1];
    const headers = init.headers as Record<string, string>;
    expect(headers['anthropic-dangerous-direct-browser-access']).toBe('true');
    expect(headers['x-api-key']).toBe('k');
  });
});

describe('gemini provider', () => {
  it('reads candidates parts and usageMetadata', async () => {
    mockFetch([
      'data: {"candidates":[{"content":{"parts":[{"text":"Hey"}]}}]}\n\n',
      'data: {"candidates":[{"content":{"parts":[{"text":" there"}]},"finishReason":"STOP"}],"usageMetadata":{"promptTokenCount":5,"candidatesTokenCount":2}}\n\n',
    ]);
    const events = await drain(geminiProvider.stream(req({ profile: { provider: 'gemini', model: 'gemini-1.5-flash', apiKey: 'k' } })));
    expect(text(events)).toBe('Hey there');
    expect(events).toContainEqual({ type: 'usage', inputTokens: 5, outputTokens: 2 });
    expect(events.at(-1)).toEqual({ type: 'done', finishReason: 'STOP' });
  });
});

describe('pictures and PDFs with a message', () => {
  const withFiles = req({
    messages: [
      {
        role: 'user',
        content: 'what is this?',
        attachments: [
          { type: 'image', mime: 'image/png', data: 'AAAA' },
          { type: 'pdf', name: 'paper.pdf', data: 'BBBB' },
        ],
      },
    ],
  });
  const sentBody = async (gen: AsyncGenerator<StreamEvent>) => {
    mockFetch(['data: [DONE]\n\n']);
    await drain(gen);
    const [, init] = (globalThis.fetch as unknown as { mock: { calls: [string, RequestInit][] } }).mock.calls[0]!;
    return JSON.parse(String(init.body));
  };

  it('OpenAI-style (OpenRouter): image_url and file parts after the text', async () => {
    const body = await sentBody(makeOpenAICompatProvider({ id: 'openrouter', defaultBaseUrl: 'https://x/v1' }).stream(withFiles));
    expect(body.messages[1].content).toEqual([
      { type: 'text', text: 'what is this?' },
      { type: 'image_url', image_url: { url: 'data:image/png;base64,AAAA' } },
      { type: 'file', file: { filename: 'paper.pdf', file_data: 'data:application/pdf;base64,BBBB' } },
    ]);
  });

  it('Anthropic: image and document blocks, then the text', async () => {
    const body = await sentBody(anthropicProvider.stream({ ...withFiles, profile: { ...withFiles.profile, provider: 'anthropic' } }));
    expect(body.messages[0].content).toEqual([
      { type: 'image', source: { type: 'base64', media_type: 'image/png', data: 'AAAA' } },
      { type: 'document', source: { type: 'base64', media_type: 'application/pdf', data: 'BBBB' } },
      { type: 'text', text: 'what is this?' },
    ]);
  });

  it('Gemini: inline_data parts, then the text', async () => {
    const body = await sentBody(geminiProvider.stream({ ...withFiles, profile: { ...withFiles.profile, provider: 'gemini' } }));
    expect(body.contents[0].parts).toEqual([
      { inline_data: { mime_type: 'image/png', data: 'AAAA' } },
      { inline_data: { mime_type: 'application/pdf', data: 'BBBB' } },
      { text: 'what is this?' },
    ]);
  });

  it('a message without files is still a plain string', async () => {
    const body = await sentBody(makeOpenAICompatProvider({ id: 'openrouter', defaultBaseUrl: 'https://x/v1' }).stream(req()));
    expect(body.messages[1]).toEqual({ role: 'user', content: 'hi' });
  });
});

describe('who is asking', () => {
  afterEach(() => vi.unstubAllGlobals());
  const asked = async (baseUrl?: string) => {
    const seen: RequestInit[] = [];
    vi.stubGlobal('location', { origin: 'https://not-for-everybody.example' });
    vi.stubGlobal('fetch', vi.fn(async (_: unknown, init: RequestInit) => {
      seen.push(init);
      return new Response('data: [DONE]\n\n', { headers: { 'content-type': 'text/event-stream' } });
    }));
    await drain(openrouterProvider.stream(req({ profile: { provider: 'openrouter', model: 'x', apiKey: 'k', baseUrl } })));
    return seen[0];
  };

  it('is told to OpenRouter by the public site, and never by the address this page is open at', async () => {
    const init = await asked();
    expect(init.headers).toMatchObject({ 'http-referer': 'https://primnox.tech', 'x-openrouter-title': 'Primnox' });
    expect(JSON.stringify(init)).not.toContain('not-for-everybody');
    expect(init.referrerPolicy).toBe('no-referrer');
  });

  it('is told to nobody else', async () => {
    expect(Object.keys((await asked('https://api.example.com/v1')).headers as object)).toEqual(['content-type', 'authorization']);
  });
});
