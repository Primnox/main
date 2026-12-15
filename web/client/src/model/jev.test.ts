import { describe, expect, it } from 'vitest';
import { FREE_ROUTER, JEV_MODEL, freeLeft, isHard, pressure, retryAfterFree, retryAfterJev, route, tierOf, type Budget } from './jev';

const budget = (five: number, week = 0, month: number | null = 0): Budget => ({
  fiveHour: { usedUsd: five, limitUsd: 0.15 },
  week: { usedUsd: week, limitUsd: 0.4 },
  month: { usedUsd: month, limitUsd: 1 },
});
const fresh = budget(0);
const say = (text: string, more: Partial<Parameters<typeof route>[0]> = {}) => route({ text, attachments: 0, history: [], budget: fresh, ...more });

describe('Jev answers every message', () => {
  it('easy or hard, any language: Jev on low reasoning effort', () => {
    for (const t of ['hi', '¿Qué tiempo hace en Madrid en mayo?', 'design me a platform like Google Apps Script', 'Implement a trie in Rust', '   '])
      expect(say(t)).toMatchObject({ tier: 'low', model: JEV_MODEL, extraBody: { reasoning: { effort: 'low' } }, label: 'Jev · low' });
    expect(say('what is this?', { attachments: 1 }).tier).toBe('low');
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
    expect(retryAfterJev('provider_rate_limited', false, q(3))).toMatchObject({ tier: 'free', reason: 'Jev busy' });
    expect(retryAfterJev('model_unavailable', false, null)).toMatchObject({ tier: 'free', reason: 'Jev unavailable' });
  });
  it('not once words were shown, for a refused key, or with the free requests spent', () => {
    expect(retryAfterJev('provider_rate_limited', true, null)).toBeNull();
    expect(retryAfterJev('provider_auth', false, null)).toBeNull();
    expect(retryAfterJev('provider_rate_limited', false, q(49))).toBeNull();
  });
});

describe('Jev reads the conversation', () => {
  const codeChat = [
    { role: 'user' as const, content: 'Why does this throw?\n```ts\nconst a = b!.c;\n```' },
    { role: 'assistant' as const, content: '`b` is undefined at that point. Check it first.' },
  ];

  it('a short follow-up in a code chat stays hard', () => {
    expect(isHard({ text: 'now make it faster', attachments: 0, history: codeChat })).toBe(true);
    expect(isHard({ text: 'why?', attachments: 0, history: codeChat })).toBe(true);
  });

  it('the same follow-up in small talk stays free', () => {
    const chat = [
      { role: 'user' as const, content: 'Suggest a film for tonight' },
      { role: 'assistant' as const, content: 'Try Paddington 2.' },
    ];
    expect(isHard({ text: 'why?', attachments: 0, history: chat })).toBe(false);
  });

  it('a chat answered on a paid tier keeps it for its follow-ups', () => {
    expect(isHard({ text: 'continue', attachments: 0, history: [], lastTier: 'low' })).toBe(true);
    expect(isHard({ text: 'continue', attachments: 0, history: [], lastTier: 'free' })).toBe(false);
  });

  it('a long chat is hard: free models have smaller windows', () => {
    const long = [{ role: 'user' as const, content: 'x '.repeat(6500) }];
    expect(isHard({ text: 'and?', attachments: 0, history: long })).toBe(true);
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
