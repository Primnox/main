import { describe, expect, it, vi } from 'vitest';
import { deviceOf, issueTesterKey, openRouterKeys, testerKeyStatus, type IssuedRow, type TesterKeyDeps } from './tester-keys.js';

const NOW = new Date('2026-12-10T12:00:00Z');
const USER = '11111111-2222-3333-4444-555555555555';
const me = { userId: USER, email: 'Tester@Example.com' };

function makeDeps(over: Partial<TesterKeyDeps> = {}) {
  const rows: (IssuedRow & { place: string })[] = [];
  const created: Array<{ name: string; limitUsd: number }> = [];
  const disabled: string[] = [];
  let n = 0;
  const deps: TesterKeyDeps = {
    managementKey: 'mgmt',
    monthlyLimitUsd: 1,
    reissuesPer30d: 2,
    now: () => NOW,
    isTester: async (email) => email.toLowerCase() === 'tester@example.com',
    maxPcs: 3,
    activeKeys: async (userId, place) => rows.filter((r) => r.userId === userId && r.place === place && !r.disabledAt),
    issuedSince: async (userId, since, place, device) => {
      const all = rows.filter((r) => r.userId === userId && r.place === place && r.createdAt >= since);
      return { all: all.length, here: all.filter((r) => r.device === device).length };
    },
    saveKey: async (row) => {
      if (rows.some((r) => r.userId === row.userId && r.place === row.place && r.device === row.device && !r.disabledAt)) throw new Error('unique violation');
      rows.push({ ...row, id: `row${rows.length + 1}`, createdAt: NOW, disabledAt: null });
    },
    markDisabled: async (id) => {
      const r = rows.find((x) => x.id === id);
      if (r) r.disabledAt = NOW;
    },
    openrouter: {
      create: async (name, limitUsd) => {
        created.push({ name, limitUsd });
        n += 1;
        return { key: `sk-or-v1-new${n}`, hash: `hash${n}` };
      },
      disable: async (hash) => {
        disabled.push(hash);
      },
      usage: async () => ({ usd: 0, monthUsd: 0 }),
      setDisabled: async () => undefined,
      setLimit: async () => undefined,
    },
    ...over,
  };
  return { deps, rows, created, disabled };
}

describe('giving a tester their own capped key', () => {
  it('switches a key off again when its person was removed while it was being made', async () => {
    let tester = true;
    const { deps, rows, disabled } = makeDeps({ isTester: async () => tester });
    const create = deps.openrouter.create;
    deps.openrouter.create = async (...a) => ((tester = false), create(...a)); // the role goes meanwhile: no key yet to find
    expect(await issueTesterKey(deps, me, { replace: false })).toEqual({ ok: false, code: 'not_a_tester' });
    expect(disabled).toEqual(['hash1']);
    expect(rows.map((r) => !!r.disabledAt)).toEqual([true]);
  });

  it('and the desktop’s key the same way, leaving the one it isn’t about to whoever removed the role', async () => {
    let tester = true;
    const { deps, rows, disabled } = makeDeps({ isTester: async () => tester });
    expect((await issueTesterKey(deps, me, { replace: false })).ok).toBe(true);
    const create = deps.openrouter.create;
    deps.openrouter.create = async (...a) => ((tester = false), create(...a));
    expect(await issueTesterKey(deps, me, { replace: false, place: 'desktop' })).toEqual({ ok: false, code: 'not_a_tester' });
    expect(disabled).toEqual(['hash2']);
    expect(rows.map((r) => [r.place, !!r.disabledAt])).toEqual([['web', false], ['desktop', true]]);
  });

  it('keeps that key on the list when it couldn’t be switched off, for “try again” to find', async () => {
    let tester = true;
    const { deps, rows } = makeDeps({ isTester: async () => tester });
    const create = deps.openrouter.create;
    deps.openrouter.create = async (...a) => ((tester = false), create(...a));
    deps.openrouter.disable = async () => { throw new Error('down'); };
    expect(await issueTesterKey(deps, me, { replace: false })).toEqual({ ok: false, code: 'not_a_tester' });
    expect(rows.map((r) => r.disabledAt)).toEqual([null]);
  });

  it('the desktop app gets one of its own, and the web’s goes on working', async () => {
    const { deps, rows, disabled } = makeDeps();
    expect((await issueTesterKey(deps, me, { replace: false })).ok).toBe(true);
    expect((await testerKeyStatus(deps, me, 'desktop')).issued).toBe(false);
    expect((await issueTesterKey(deps, me, { replace: false, place: 'desktop' })).ok).toBe(true);
    expect(disabled).toEqual([]);
    expect(rows.filter((r) => !r.disabledAt).map((r) => r.place)).toEqual(['web', 'desktop']);
    // A second one that doesn't say which PC it is (apps older than 7.5): the first one's key goes, and the web's still doesn't.
    expect(await issueTesterKey(deps, me, { replace: false, place: 'desktop' })).toEqual({ ok: false, code: 'already_issued' });
    expect((await issueTesterKey(deps, me, { replace: true, place: 'desktop' })).ok).toBe(true);
    expect(disabled).toEqual(['hash2']);
  });

  const PC = 'aaaaaaaa-0000-5000-8000-00000000000';
  const pc = (n: number) => ({ place: 'desktop' as const, device: `${PC}${n}` });

  it('each PC gets one of its own, and the others go on working', async () => {
    const { deps, rows, disabled } = makeDeps();
    for (const n of [1, 2, 3]) expect((await issueTesterKey(deps, me, { replace: false, ...pc(n) })).ok).toBe(true);
    expect(disabled).toEqual([]);
    expect(rows.filter((r) => !r.disabledAt)).toHaveLength(3);
    // The same PC asking again has one: a key it lost is changed only when it says so.
    expect(await issueTesterKey(deps, me, { replace: false, ...pc(2) })).toEqual({ ok: false, code: 'already_here' });
    expect((await issueTesterKey(deps, me, { replace: true, ...pc(2) })).ok).toBe(true);
    expect(disabled).toEqual(['hash2']);
  });

  it('one PC more than there may be takes the place of the first, and only when asked to', async () => {
    const { deps, disabled } = makeDeps();
    for (const n of [1, 2, 3]) await issueTesterKey(deps, me, { replace: false, ...pc(n) });
    expect(await issueTesterKey(deps, me, { replace: false, ...pc(4) })).toEqual({ ok: false, code: 'too_many_pcs' });
    expect(disabled).toEqual([]);
    expect((await issueTesterKey(deps, me, { replace: true, ...pc(4) })).ok).toBe(true);
    expect(disabled).toEqual(['hash1']);
  });

  it('a PC that calls itself another each time runs out of keys', async () => {
    const { deps, created, rows } = makeDeps();
    for (let n = 0; n < 30; n += 1) await issueTesterKey(deps, me, { replace: true, place: 'desktop', device: `${PC}${n}` });
    expect(created.length).toBe(9); // three PCs, each with its first key and two changes
    expect(rows.filter((r) => !r.disabledAt).length).toBeLessThanOrEqual(3);
  });

  it('asked for by many at the same moment, no more than three can spend', async () => {
    const { deps, rows } = makeDeps();
    await Promise.all(Array.from({ length: 12 }, (_, n) => issueTesterKey(deps, me, { replace: false, place: 'desktop', device: `${PC}${n}` })));
    expect(rows.filter((r) => !r.disabledAt).length).toBeLessThanOrEqual(3);
  });

  it('what a PC calls itself is held to what one looks like, and the web has no PC', () => {
    expect(deviceOf(`${PC}1`, 'desktop')).toBe(`${PC}1`);
    for (const x of ['', 'my laptop', "'; drop table", 'a'.repeat(65), 7, null]) expect(deviceOf(x, 'desktop')).toBe('');
    expect(deviceOf(`${PC}1`, 'web')).toBe('');
  });

  it('no replacement key while a 5-hour or weekly window is spent', async () => {
    let off = false;
    const { deps, created } = makeDeps({ creditIsOff: async () => off });
    expect((await issueTesterKey(deps, me, { replace: false })).ok).toBe(true);
    off = true;
    const out = await issueTesterKey(deps, me, { replace: true });
    expect(out).toEqual({ ok: false, code: 'limit_reached' });
    expect(created).toHaveLength(1);
  });

  it('nor a first one, or one for the other place: somebody paused on the web got a desktop key that worked', async () => {
    const { deps, rows, created } = makeDeps({ creditIsOff: async () => true });
    for (const place of ['web', 'desktop'] as const)
      expect(await issueTesterKey(deps, me, { replace: false, place })).toEqual({ ok: false, code: 'limit_reached' });
    expect([rows, created]).toEqual([[], []]);
  });

  it('no key while OpenRouter doesn’t say what was spent, and the old one goes on working', async () => {
    let down = false;
    const { deps, disabled } = makeDeps({ creditIsOff: async () => { if (down) throw new Error('no answer'); return false; } });
    await issueTesterKey(deps, me, { replace: false });
    down = true;
    expect(await issueTesterKey(deps, me, { replace: true })).toEqual({ ok: false, code: 'openrouter_failed', detail: 'no answer' });
    expect(disabled).toEqual([]);
  });

  it('what the old key spent is read once it is off, so nothing is spent behind the figure', async () => {
    const said: string[] = [];
    const { deps } = makeDeps();
    const { openrouter, markDisabled } = deps;
    deps.openrouter = { ...openrouter, disable: async (h) => void said.push(`off ${h}`), usage: async (h) => (said.push(`read ${h}`), { usd: 0.14, monthUsd: null }) };
    deps.markDisabled = async (id, usd) => (said.push(`kept ${usd}`), markDisabled(id, usd));
    await issueTesterKey(deps, me, { replace: false });
    expect((await issueTesterKey(deps, me, { replace: true })).ok).toBe(true);
    expect(said).toEqual(['off hash1', 'read hash1', 'kept 0.14']);
  });

  it('a listed tester gets a key capped at the monthly limit, and only its hash is kept', async () => {
    const { deps, rows, created } = makeDeps();
    const out = await issueTesterKey(deps, me, { replace: false });
    expect(out).toEqual({ ok: true, key: 'sk-or-v1-new1', limitUsd: 1 });
    expect(created).toEqual([{ name: 'Primnox tester 11111111', limitUsd: 1 }]);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ userId: USER, keyHash: 'hash1', limitUsd: 1 });
    expect(JSON.stringify(rows)).not.toContain('sk-or-v1');
  });

  it('the key name sent to OpenRouter never carries the email', async () => {
    const { deps, created } = makeDeps();
    await issueTesterKey(deps, me, { replace: false });
    expect(created[0]!.name.toLowerCase()).not.toContain('example.com');
  });

  it('someone not on the tester list gets nothing, and OpenRouter is not called', async () => {
    const { deps, created } = makeDeps();
    const out = await issueTesterKey(deps, { userId: USER, email: 'stranger@example.com' }, { replace: false });
    expect(out).toEqual({ ok: false, code: 'not_a_tester' });
    expect(created).toEqual([]);
  });

  it('a token with no email is not a tester', async () => {
    const { deps } = makeDeps();
    expect(await issueTesterKey(deps, { userId: USER }, { replace: false })).toEqual({ ok: false, code: 'not_a_tester' });
  });

  it('with no management key set, says so instead of calling OpenRouter', async () => {
    const { deps, created } = makeDeps({ managementKey: '' });
    expect(await issueTesterKey(deps, me, { replace: false })).toEqual({ ok: false, code: 'not_configured' });
    expect(created).toEqual([]);
  });

  it('asking again without replace does not make a second key', async () => {
    const { deps, created } = makeDeps();
    await issueTesterKey(deps, me, { replace: false });
    expect(await issueTesterKey(deps, me, { replace: false })).toEqual({ ok: false, code: 'already_issued' });
    expect(created).toHaveLength(1);
  });

  it('replacing switches the old key off first, then makes a new one', async () => {
    const { deps, rows, disabled } = makeDeps();
    await issueTesterKey(deps, me, { replace: false });
    const out = await issueTesterKey(deps, me, { replace: true });
    expect(out).toEqual({ ok: true, key: 'sk-or-v1-new2', limitUsd: 1 });
    expect(disabled).toEqual(['hash1']);
    expect(rows.filter((r) => !r.disabledAt).map((r) => r.keyHash)).toEqual(['hash2']);
  });

  it('replacements are limited, so nobody can collect fresh $1 keys', async () => {
    const { deps, created } = makeDeps();
    await issueTesterKey(deps, me, { replace: false });
    await issueTesterKey(deps, me, { replace: true });
    await issueTesterKey(deps, me, { replace: true });
    expect(await issueTesterKey(deps, me, { replace: true })).toEqual({ ok: false, code: 'too_many_replacements' });
    expect(created).toHaveLength(3);
  });

  it('a key an admin took back is no replacement of theirs: a fresh one always arrives', async () => {
    const { deps, rows, created } = makeDeps();
    for (let i = 0; i < 5; i++) {
      expect((await issueTesterKey(deps, me, { replace: false, place: 'desktop' })).ok).toBe(true);
      await deps.markDisabled(rows[rows.length - 1]!.id, 0); // admin.ts retireKey
    }
    expect(created).toHaveLength(5);
  });

  it('if switching the old key off fails, no new key is made', async () => {
    const { deps, created } = makeDeps();
    await issueTesterKey(deps, me, { replace: false });
    deps.openrouter.disable = async () => {
      throw new Error('OpenRouter 500');
    };
    expect(await issueTesterKey(deps, me, { replace: true })).toEqual({ ok: false, code: 'openrouter_failed', detail: 'OpenRouter 500' });
    expect(created).toHaveLength(1);
  });

  it('two requests racing: the loser\'s new key is switched off at OpenRouter', async () => {
    const { deps, disabled } = makeDeps();
    const save = deps.saveKey;
    deps.saveKey = async (row) => {
      await save({ ...row, keyHash: 'winner' });
      await save(row);
    };
    expect(await issueTesterKey(deps, me, { replace: false })).toEqual({ ok: false, code: 'already_issued' });
    expect(disabled).toEqual(['hash1']);
  });

  it('status says whether the person is a tester and has a key', async () => {
    const { deps } = makeDeps();
    expect(await testerKeyStatus(deps, me)).toEqual({ eligible: true, issued: false, limitUsd: 1 });
    await issueTesterKey(deps, me, { replace: false });
    expect(await testerKeyStatus(deps, me)).toEqual({ eligible: true, issued: true, limitUsd: 1 });
    expect(await testerKeyStatus(deps, { userId: USER, email: 'x@y.z' })).toEqual({ eligible: false, issued: false, limitUsd: 1 });
  });
});

describe('the OpenRouter key calls', () => {
  it('creates a key with a monthly USD cap that also counts own-key usage', async () => {
    const fetchImpl = vi.fn(async () => new Response(JSON.stringify({ key: 'sk-or-v1-abc', data: { hash: 'h1' } }), { status: 201 }));
    const out = await openRouterKeys('mgmt', fetchImpl as never).create('Primnox tester 1', 1);
    expect(out).toEqual({ key: 'sk-or-v1-abc', hash: 'h1' });
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('https://openrouter.ai/api/v1/keys');
    expect(init.method).toBe('POST');
    expect((init.headers as Record<string, string>).authorization).toBe('Bearer mgmt');
    expect(JSON.parse(init.body as string)).toEqual({
      name: 'Primnox tester 1',
      limit: 1,
      limit_reset: 'monthly',
      include_byok_in_limit: true,
    });
  });

  it('switches a key off by its hash', async () => {
    const fetchImpl = vi.fn(async () => new Response('{"data":{}}', { status: 200 }));
    await openRouterKeys('mgmt', fetchImpl as never).disable('h/1');
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('https://openrouter.ai/api/v1/keys/h%2F1');
    expect(init.method).toBe('PATCH');
    expect(JSON.parse(init.body as string)).toEqual({ disabled: true });
  });

  it('an error from OpenRouter throws with its status, not the key', async () => {
    const fetchImpl = vi.fn(async () => new Response('{"error":{"message":"nope"}}', { status: 401 }));
    await expect(openRouterKeys('mgmt', fetchImpl as never).create('x', 1)).rejects.toThrow(/401/);
  });

  it('doesn’t wait for an OpenRouter that never answers: the sweep that stops people at their limits stood still', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout'] });
    try {
      const timeout = vi.spyOn(AbortSignal, 'timeout');
      const never = (_url: string, init: RequestInit) => new Promise((_ok, no) => init.signal!.addEventListener('abort', () => no(new Error('aborted'))));
      timeout.mockImplementation((ms) => {
        const c = new AbortController();
        setTimeout(() => c.abort(), ms);
        return c.signal;
      });
      const asked = expect(openRouterKeys('mgmt', never as never).usage('h1')).rejects.toThrow('aborted');
      await vi.advanceTimersByTimeAsync(10_000);
      await asked;
      timeout.mockRestore();
    } finally {
      vi.useRealTimers();
    }
  });

  it('says the cap that OpenRouter holds a key to', async () => {
    const answers = (data: object) => openRouterKeys('mgmt', (async () => new Response(JSON.stringify({ data }))) as never).usage('h1');
    expect(await answers({ usage: 0.4, limit: 1, limit_remaining: 0.7 })).toEqual({ usd: 0.4, monthUsd: expect.closeTo(0.3), capUsd: 1 });
    expect(await answers({ usage: 0.4, limit: null, limit_remaining: null })).toEqual({ usd: 0.4, monthUsd: null, capUsd: null });
  });

  it('a refusal keeps OpenRouter\'s own words, for the log', async () => {
    const fetchImpl = async () => new Response('{"error":{"code":403,"message":"Only management keys can create keys"}}', { status: 403 });
    await expect(openRouterKeys('mgmt', fetchImpl as never).create('x', 1)).rejects.toThrow(/403: .*Only management keys can create keys/);
  });
});
