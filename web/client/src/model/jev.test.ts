import { describe, expect, it } from 'vitest';
import { afterEach, vi } from 'vitest';
import { askJev, DECIDER, decisionRequest, FREE_ROUTER, freeLeft, MODELS, nudge, pressure, readDecision, retryAfterFree, retryAfterJev, route, tierOf, type Budget } from './jev';

const budget = (five: number, week = 0, month: number | null = 0): Budget => ({
  fiveHour: { usedUsd: five, limitUsd: 0.15 },
  week: { usedUsd: week, limitUsd: 0.4 },
  month: { usedUsd: month, limitUsd: 1 },
});
const fresh = budget(0);
const say = (text: string, more: Partial<Parameters<typeof route>[0]> = {}) => route({ text, attachments: 0, history: [], budget: fresh, ...more });

const jev = (level: number, web = 0, artifact = 0) => ({ level, web, artifact });

describe('Jev decides, the code routes', () => {
  it('simple goes to the quick model, hard to the stronger one, each with its backups', () => {
    expect(say('hi', { decision: jev(0.1) })).toMatchObject({ tier: 'low', model: MODELS.low[0], extraBody: { models: MODELS.low }, label: 'Jev · low' });
    expect(say('build me a platform', { decision: jev(1.9) })).toMatchObject({ tier: 'medium', model: MODELS.medium[0], extraBody: { models: MODELS.medium }, label: 'Jev · medium' });
  });

  it('never sends the chat to a router or to the decision model', () => {
    for (const m of [...MODELS.low, ...MODELS.medium]) expect(m).not.toMatch(/jev|auto|router/);
  });

  it('an ordinary message keeps the model the chat is on, either way', () => {
    expect(say('and then?', { decision: jev(1), lastTier: 'medium' }).tier).toBe('medium');
    expect(say('and then?', { decision: jev(1), lastTier: 'low' }).tier).toBe('low');
    expect(say('thanks!', { decision: jev(0.2), lastTier: 'medium' }).tier).toBe('low');
  });

  it('no answer from Jev: the chat stays where it was, or starts on the quick model', () => {
    expect(say('hello')).toMatchObject({ tier: 'low', reason: 'Jev didn’t answer' });
    expect(say('hello', { lastTier: 'medium' }).tier).toBe('medium');
  });

  it('80% of any budget window used: everything goes free', () => {
    expect(say('hi', { budget: budget(0.11) }).tier).toBe('low');
    expect(say('hi', { budget: budget(0.12) })).toMatchObject({ tier: 'free', model: FREE_ROUTER, reason: 'budget nearly spent' });
    expect(say('hi', { budget: budget(0, 0, 0.95) }).tier).toBe('free');
  });

  it('no budget figures: assume half, so Jev still answers', () => {
    expect(pressure(null)).toBe(0.5);
    expect(say('Implement a trie in Rust', { budget: null }).tier).toBe('low');
  });

  it('a limit of $0 means none of that window: free only', () => {
    const zero: Budget = { ...fresh, week: { usedUsd: 0, limitUsd: 0 } };
    expect(pressure(zero)).toBe(1);
    expect(say('Implement a trie in Rust', { budget: zero }).tier).toBe('free');
  });

  it('an unknown month (null) or nonsense figures don’t count against you', () => {
    expect(pressure(budget(0, 0, null))).toBe(0);
    expect(pressure({ ...fresh, fiveHour: { usedUsd: Number.NaN, limitUsd: 0.15 } })).toBe(0);
  });
});

describe('when Jev can’t take it', () => {
  const q = (today: number, lastMinute = 0) => ({ today, dayLimit: 50, lastMinute, minuteLimit: 20 });
  it('busy or down before any word: one try on the free models', () => {
    expect(retryAfterJev('provider_rate_limited', false, q(3))).toMatchObject({ tier: 'free', reason: 'paid models busy' });
    expect(retryAfterJev('model_unavailable', false, null)).toMatchObject({ tier: 'free', reason: 'paid models unavailable' });
  });
  it('not once words were shown, for a refused key, or with the free requests spent', () => {
    expect(retryAfterJev('provider_rate_limited', true, null)).toBeNull();
    expect(retryAfterJev('provider_auth', false, null)).toBeNull();
    expect(retryAfterJev('provider_rate_limited', false, q(49))).toBeNull();
  });
});

describe('asking Jev', () => {
  const at = { baseUrl: 'https://openrouter.ai/api/v1/', apiKey: 'k' };
  const what = { text: 'hi', attachments: 0, history: [] };
  const answer = (level: unknown, web: unknown = 0.1, artifact: unknown = 0.1) => ({ answers: { level: { score: level }, web: { noul: web }, artifact: { noul: artifact } } });
  afterEach(() => vi.unstubAllGlobals());

  it('posts typed questions to /decisions and reads the numbers', async () => {
    const f = vi.fn(async (_u: string, _i: RequestInit) => new Response(JSON.stringify(answer(1.8, 0.2, 0.9))));
    vi.stubGlobal('fetch', f);
    expect(await askJev(at, what)).toEqual({ level: 1.8, web: 0.2, artifact: 0.9 });
    expect(f.mock.calls[0]![0]).toBe('https://openrouter.ai/api/v1/decisions');
    expect(JSON.parse(String(f.mock.calls[0]![1].body))).toMatchObject({ model: DECIDER, questions: { level: { type: 'score' }, web: { type: 'noul' }, artifact: { type: 'noul' } } });
  });

  it('refused, broken, unreachable or slow: null, in time', async () => {
    vi.stubGlobal('fetch', async () => new Response('no', { status: 503 }));
    expect(await askJev(at, what)).toBeNull();
    vi.stubGlobal('fetch', async () => new Response('<html>'));
    expect(await askJev(at, what)).toBeNull();
    vi.stubGlobal('fetch', async () => Promise.reject(new TypeError('Failed to fetch')));
    expect(await askJev(at, what)).toBeNull();
    vi.stubGlobal('fetch', (_u: string, i: RequestInit) => new Promise((_r, no) => i.signal!.addEventListener('abort', () => no(new Error('aborted')))));
    const t = performance.now();
    expect(await askJev(at, what, [], 50)).toBeNull();
    expect(performance.now() - t).toBeLessThan(1000);
  });

  it('numbers that make no sense are not acted on', () => {
    for (const bad of [null, {}, answer('2'), answer(7), answer(1, 1.5), answer(1, 0.5, Number.NaN)]) expect(readDecision(bad)).toBeNull();
  });

  it('a huge message or chat stays well under Jev’s limit, with both ends of the message', () => {
    const r = decisionRequest({ text: `START${'x'.repeat(300_000)}END`, attachments: 2, history: Array.from({ length: 50 }, () => ({ role: 'user' as const, content: 'y'.repeat(50_000) })) });
    expect(JSON.stringify(r).length).toBeLessThan(20_000);
    expect(r.state.message).toMatch(/^START[\s\S]*END$/);
  });

  it('tells the model plainly when to make an artifact or search, only where it can', () => {
    const can = { artifacts: true, web: true };
    expect(nudge(jev(1, 0.9, 0.9), can)).toMatch(/<artifact>[\s\S]*search the web/);
    expect(nudge(jev(1, 0.1, 0.1), can)).toBe('');
    expect(nudge(jev(1, 0.9, 0.9), { artifacts: false, web: false })).toBe('');
    expect(nudge(null, can)).toBe('');
  });

  it('reads back the tier from a saved reply', () => {
    expect(tierOf('Jev · low')).toBe('low');
    expect(tierOf('google/gemini-2.5-flash')).toBeNull();
    expect(tierOf(null)).toBeNull();
  });
});

describe('when the free router can’t take it', () => {
  it('busy, no free model for the file, or too long: one cheap paid try', () => {
    for (const code of ['provider_rate_limited', 'model_unavailable', 'context_overflow', 'internal'])
      expect(retryAfterFree(code, false, fresh)).toMatchObject({ tier: 'low' });
    expect(retryAfterFree('provider_rate_limited', false, fresh)?.reason).toBe('free models busy');
  });

  it('no retry once words were shown, for a refused key, or with the budget nearly spent', () => {
    expect(retryAfterFree('provider_rate_limited', true, fresh)).toBeNull();
    expect(retryAfterFree('provider_auth', false, fresh)).toBeNull();
    expect(retryAfterFree('provider_quota', false, fresh)).toBeNull();
    expect(retryAfterFree('provider_rate_limited', false, budget(0.13))).toBeNull();
  });
});

describe('the shared free requests', () => {
  const q = (today: number, lastMinute = 0) => ({ today, dayLimit: 50, lastMinute, minuteLimit: 20 });

  it('knows when today’s or this minute’s free requests are spent', () => {
    expect(freeLeft(null)).toBe('ok');
    expect(freeLeft(q(10, 3))).toBe('ok');
    expect(freeLeft(q(49))).toBe('day');
    expect(freeLeft(q(10, 19))).toBe('minute');
  });
});
