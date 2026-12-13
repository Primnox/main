import { describe, expect, it } from 'vitest';
import { createVault } from '../crypto/vault';
import { ModelRouter } from '../model';
import type { ModelRequest, Provider, ProviderId, StreamEvent } from '../model';
import { decryptEvent } from './eventcodec';
import { ingest, initialState, turnsOf } from './reducer';
import { MockTransport } from './transport';
import { runTurn, type LocalTurnEvent } from './turn';

const FAST = { alg: 'argon2id', m: 1024, t: 1, p: 1 } as const;
const profile = { provider: 'openrouter', model: 'm', apiKey: 'k' } as const;
const baseInput = {
  conversationId: 'conv_1',
  userText: 'hello',
  context: { systemPrompt: 'sys', history: [] },
};

function routerYielding(events: StreamEvent[]): ModelRouter {
  const p: Provider = {
    id: 'openrouter',
    defaultBaseUrl: '',
    async *stream(_req: ModelRequest) {
      for (const e of events) yield e;
    },
  };
  return new ModelRouter({ providers: { openrouter: p } as Record<ProviderId, Provider> });
}

/** replay the mock transport's log through decrypt + reduce, as a real client would */
async function foldMock(transport: MockTransport, dek: CryptoKey) {
  let state = initialState();
  const { events } = await transport.replay(0);
  for (const row of events) {
    state = ingest(state, await decryptEvent(dek, row));
  }
  return state;
}

describe('runTurn (end to end through crypto + reducer)', () => {
  it('drives a full turn and the log folds back to the right conversation state', async () => {
    const { dek } = await createVault('p', FAST);
    const transport = new MockTransport();
    const seen: LocalTurnEvent[] = [];

    const res = await runTurn(
      {
        router: routerYielding([
          { type: 'token', text: 'Hel' },
          { type: 'token', text: 'lo' },
          { type: 'usage', inputTokens: 5, outputTokens: 2 },
          { type: 'done', finishReason: 'stop' },
        ]),
        transport,
        dek,
        profile,
        onEvent: (e) => seen.push(e),
      },
      baseInput,
    );

    expect(res).toMatchObject({ ok: true, text: 'Hello', usage: { input: 5, output: 2 } });
    expect(seen.map((e) => e.type)).toEqual(['status', 'status', 'status', 'token', 'token', 'done']);

    const state = await foldMock(transport, dek);
    const [t] = turnsOf(state, 'conv_1');
    expect(t!.userText).toBe('hello');
    expect(t!.assistantText).toBe('Hello');
    expect(t!.status).toBe('completed');
    expect(t!.usage).toEqual({ input_tokens: 5, output_tokens: 2 });
  });

  it('posts turn.failed and stops on a provider error; the fold shows failed', async () => {
    const { dek } = await createVault('p', FAST);
    const transport = new MockTransport();

    const res = await runTurn(
      {
        router: routerYielding([
          { type: 'token', text: 'partial' },
          { type: 'error', code: 'provider_rate_limited', message: 'slow down', retryable: true },
        ]),
        transport,
        dek,
        profile,
      },
      baseInput,
    );

    expect(res).toMatchObject({ ok: false, error: { code: 'provider_rate_limited', retryable: true } });

    const state = await foldMock(transport, dek);
    const [t] = turnsOf(state, 'conv_1');
    expect(t!.assistantText).toBe('partial');
    expect(t!.status).toBe('failed');
    expect(t!.error).toMatchObject({ code: 'provider_rate_limited', retryable: true });
  });

  it('on abort: posts turn.cancelled with partial text, cancels, and the fold agrees', async () => {
    const { dek } = await createVault('p', FAST);
    const transport = new MockTransport();
    const ac = new AbortController();

    const p: Provider = {
      id: 'openrouter',
      defaultBaseUrl: '',
      async *stream() {
        yield { type: 'token', text: 'half ' } as StreamEvent;
        ac.abort();
        yield { type: 'token', text: 'more' } as StreamEvent;
      },
    };
    const router = new ModelRouter({ providers: { openrouter: p } as Record<ProviderId, Provider> });

    const res = await runTurn({ router, transport, dek, profile }, { ...baseInput, signal: ac.signal });
    expect(res).toMatchObject({ ok: false, cancelled: true });
    expect(transport.cancelled).toContain(res.turnId);

    const state = await foldMock(transport, dek);
    const [t] = turnsOf(state, 'conv_1');
    expect(t!.status).toBe('cancelled');
    expect(t!.assistantText).toBe('half ');
  });

  it('a wrong DEK cannot read the turn log', async () => {
    const { dek } = await createVault('p', FAST);
    const { dek: otherDek } = await createVault('other', FAST);
    const transport = new MockTransport();
    await runTurn(
      { router: routerYielding([{ type: 'token', text: 'x' }, { type: 'done', finishReason: 'stop' }]), transport, dek, profile },
      baseInput,
    );
    const { events } = await transport.replay(0);
    await expect(decryptEvent(otherDek, events[0]!)).rejects.toThrow();
  });

  it('batches tokens: a burst of 200 tokens becomes a handful of token events, and folds back whole', async () => {
    const { dek } = await createVault('p', FAST);
    const transport = new MockTransport();
    const words = Array.from({ length: 200 }, (_, i) => `w${i} `);

    const res = await runTurn(
      {
        router: routerYielding([...words.map((text) => ({ type: 'token', text }) as StreamEvent), { type: 'done', finishReason: 'stop' }]),
        transport,
        dek,
        profile,
      },
      baseInput,
    );

    expect(res).toMatchObject({ ok: true, text: words.join('') });
    const { events } = await transport.replay(0);
    const tokenEvents = events.filter((e) => e.kind === 'token');
    // ~1.2 KB of text: one or two 1 KB flushes, never one request per token.
    expect(tokenEvents.length).toBeGreaterThan(0);
    expect(tokenEvents.length).toBeLessThanOrEqual(3);

    const [t] = turnsOf(await foldMock(transport, dek), 'conv_1');
    expect(t!.assistantText).toBe(words.join(''));
  });

  it('shows tokens without waiting for the network, and still finishes once posts land', async () => {
    const { dek } = await createVault('p', FAST);
    const transport = new MockTransport();
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    const realPost = transport.postEvent.bind(transport);
    transport.postEvent = async (a) => {
      if (a.kind === 'token') await gate;
      return realPost(a);
    };
    const shown: string[] = [];

    const running = runTurn(
      {
        router: routerYielding([
          { type: 'token', text: 'a' },
          { type: 'token', text: 'b' },
          { type: 'token', text: 'c' },
          { type: 'done', finishReason: 'stop' },
        ]),
        transport,
        dek,
        profile,
        flushBytes: 1, // force a post after every token
        onEvent: (e) => {
          if (e.type === 'token') shown.push(e.text);
        },
      },
      baseInput,
    );

    await new Promise((r) => setTimeout(r, 20));
    expect(shown).toEqual(['a', 'b', 'c']); // all on screen while every post is still stuck
    release();
    const res = await running;
    expect(res).toMatchObject({ ok: true, text: 'abc' });
    const [t] = turnsOf(await foldMock(transport, dek), 'conv_1');
    expect(t!.assistantText).toBe('abc'); // chunks arrived in order
  });

  it('flushes on the timer when tokens trickle in slowly', async () => {
    const { dek } = await createVault('p', FAST);
    const transport = new MockTransport();
    const p: Provider = {
      id: 'openrouter',
      defaultBaseUrl: '',
      async *stream() {
        yield { type: 'token', text: 'slow ' } as StreamEvent;
        await new Promise((r) => setTimeout(r, 60));
        yield { type: 'token', text: 'reply' } as StreamEvent;
        yield { type: 'done', finishReason: 'stop' } as StreamEvent;
      },
    };
    const router = new ModelRouter({ providers: { openrouter: p } as Record<ProviderId, Provider> });

    await runTurn({ router, transport, dek, profile, flushMs: 20 }, baseInput);
    const { events } = await transport.replay(0);
    const tokenEvents = events.filter((e) => e.kind === 'token');
    expect(tokenEvents.length).toBe(2); // 'slow ' went out on the timer, 'reply' at the end
  });

  it('refuses cleanly when the profile has no key', async () => {
    const { dek } = await createVault('p', FAST);
    const res = await runTurn(
      { router: routerYielding([{ type: 'done', finishReason: 'stop' }]), transport: new MockTransport(), dek, profile: { provider: 'openrouter', model: 'm', apiKey: '' } },
      baseInput,
    );
    expect(res).toMatchObject({ ok: false, error: { code: 'provider_auth' } });
  });
});
