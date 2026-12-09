import { describe, expect, it, vi } from 'vitest';
import {
  SandboxError,
  blobFor,
  fixMessage,
  loadResult,
  prettyBytes,
  runBlocks,
  runCode,
  saveResult,
  type RunResult,
} from './sandbox';

const key = () =>
  crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);

const result: RunResult = {
  ok: true,
  exit_code: 0,
  timed_out: false,
  stdout: 'made deck.pptx',
  stderr: '',
  files: [{ name: 'deck.pptx', mime: 'application/x', bytes: 2, b64: 'UEs=' }],
};

function memKV() {
  const m = new Map<string, unknown>();
  return {
    m,
    get: async <T,>(k: string) => m.get(k) as T | undefined,
    set: async (k: string, v: unknown) => void m.set(k, v),
  };
}

describe('run blocks', () => {
  it('finds only run-python blocks, in order', () => {
    const text = [
      'Here is the deck.',
      '```python\nprint("read me")\n```',
      '```run-python\nprint(1)\n```',
      'and',
      '```run-python title\nprint(2)\n```',
    ].join('\n');
    expect(runBlocks(text)).toEqual([
      { index: 0, code: 'print(1)' },
      { index: 1, code: 'print(2)' },
    ]);
  });

  it('ignores empty or unfinished blocks', () => {
    expect(runBlocks('```run-python\n\n```')).toEqual([]);
    expect(runBlocks('```run-python\nprint(1)')).toEqual([]);
    expect(runBlocks(undefined)).toEqual([]);
  });
});

describe('runCode', () => {
  it('posts the code with the session token', async () => {
    const fetchImpl = vi.fn(async () => new Response(JSON.stringify(result), { status: 200 }));
    const r = await runCode(
      { url: 'https://gate.example/', accessToken: async () => 'tok', fetchImpl },
      'print(1)',
    );
    expect(r.stdout).toBe('made deck.pptx');
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('https://gate.example/run');
    expect((init.headers as Record<string, string>).authorization).toBe('Bearer tok');
    expect(JSON.parse(init.body as string)).toEqual({ code: 'print(1)', files: [] });
  });

  it('turns gate errors into plain messages', async () => {
    const fetchImpl = vi.fn(
      async () =>
        new Response(JSON.stringify({ error: { code: 'auth', message: 'Sign in again.' } }), { status: 401 }),
    );
    await expect(
      runCode({ url: 'https://g', accessToken: async () => 't', fetchImpl }, 'x'),
    ).rejects.toMatchObject({ code: 'auth', message: 'Sign in again.' });
  });

  it('reports an unreachable sandbox', async () => {
    const fetchImpl = vi.fn(async () => Promise.reject(new TypeError('network')));
    const err = await runCode({ url: 'https://g', accessToken: async () => 't', fetchImpl }, 'x').catch(
      (e) => e,
    );
    expect(err).toBeInstanceOf(SandboxError);
    expect(err.code).toBe('unreachable');
  });
});

describe('result cache', () => {
  it('stores results sealed and reads them back', async () => {
    const kv = memKV();
    const k = await key();
    await saveResult(kv, k, 'turn_1', 0, result);
    const stored = JSON.stringify([...kv.m.values()]);
    expect(stored).not.toContain('deck.pptx');
    expect(await loadResult(kv, k, 'turn_1', 0)).toEqual(result);
  });

  it('returns null for a missing entry, a wrong key, or a moved entry', async () => {
    const kv = memKV();
    const k = await key();
    expect(await loadResult(kv, k, 'turn_1', 0)).toBeNull();
    await saveResult(kv, k, 'turn_1', 0, result);
    expect(await loadResult(kv, await key(), 'turn_1', 0)).toBeNull();
    kv.m.set('sandbox:turn_2:0', kv.m.get('sandbox:turn_1:0'));
    expect(await loadResult(kv, k, 'turn_2', 0)).toBeNull();
  });
});

describe('helpers', () => {
  it('fix message carries the error tail', () => {
    const msg = fixMessage({ ...result, ok: false, stderr: 'NameError: x' });
    expect(msg).toContain('NameError: x');
    expect(msg).toContain('Please fix it.');
    expect(fixMessage({ ...result, ok: false, timed_out: true })).toContain('60-second');
  });

  it('decodes files and formats sizes', async () => {
    const b = blobFor('UEs=', 'application/x');
    expect(new Uint8Array(await b.arrayBuffer())).toEqual(new Uint8Array([80, 75]));
    expect(prettyBytes(512)).toBe('512 B');
    expect(prettyBytes(41_233)).toBe('41 KB');
    expect(prettyBytes(2_500_000)).toBe('2.5 MB');
  });
});
