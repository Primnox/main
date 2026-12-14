import { describe, expect, it } from 'vitest';
import { FREE_ROUTER, JEV_MODEL, freeLeft, isHard, pressure, retryAfterFree, route, tierOf, type Budget } from './jev';

const budget = (five: number, week = 0, month: number | null = 0): Budget => ({
  fiveHour: { usedUsd: five, limitUsd: 0.15 },
  week: { usedUsd: week, limitUsd: 0.4 },
  month: { usedUsd: month, limitUsd: 1 },
});
const fresh = budget(0);
const say = (text: string, more: Partial<Parameters<typeof route>[0]> = {}) => route({ text, attachments: 0, history: [], budget: fresh, ...more });

describe('Jev: free first', () => {
  it('easy messages go free, in any language', () => {
    expect(say('hi! what’s a good name for a cat?')).toMatchObject({ tier: 'free', model: FREE_ROUTER, label: 'Jev · free' });
    expect(say('¿Qué tiempo hace en Madrid en mayo?').tier).toBe('free');
    expect(say('   ').tier).toBe('free');
  });

  it('hard work gets the Auto Router at medium while the budget is fine, never high', () => {
    const r = say('Can you refactor this function to be O(n log n)?');
    expect(r).toMatchObject({ tier: 'medium', model: JEV_MODEL, extraBody: { plugins: [{ id: 'auto-router', cost_tier: 'medium' }] } });
    for (const t of ['```js\nconst x = 1;\n```', 'Prove that √2 is irrational', 'x^2 + 3x = 10, solve', '∫ x dx from 0 to 1', 'a'.repeat(1600)])
      expect(['low', 'medium']).toContain(say(t).tier);
  });

  it('a picture or PDF is hard work: free models may not read it', () => {
    expect(say('what is this?', { attachments: 1 }).tier).toBe('medium');
  });

  it('a third of any window used: hard work drops to low; 80%: everything free', () => {
    const hard = 'Debug this Python traceback please';
    expect(say(hard, { budget: budget(0.049) }).tier).toBe('medium');
    expect(say(hard, { budget: budget(0.05) }).tier).toBe('low'); // exactly a third of $0.15
    expect(say(hard, { budget: budget(0, 0.2) }).tier).toBe('low'); // the week is the most-used
    expect(say(hard, { budget: budget(0.12) }).tier).toBe('free'); // 80% of the 5 hours
    expect(say(hard, { budget: budget(0, 0, 0.95) })).toMatchObject({ tier: 'free', reason: 'budget nearly spent' });
  });

  it('no budget figures: assume half, so hard work stays cheap', () => {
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

  it('spent free requests send even easy messages to the cheap paid tier, while the budget allows', () => {
    expect(say('hi', { free: q(50) })).toMatchObject({ tier: 'low', reason: 'free requests used up today' });
    expect(say('hi', { free: q(5, 20) })).toMatchObject({ tier: 'low', reason: 'free requests used up this minute' });
    // No budget for paid either: free anyway (it may be turned away; the reply says so).
    expect(say('hi', { free: q(50), budget: budget(0.14) }).tier).toBe('free');
  });
});
