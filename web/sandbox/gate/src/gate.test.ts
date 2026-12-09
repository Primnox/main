import { describe, expect, it, vi } from 'vitest';
import { LIMITS, makeGate, type GateDeps, type UrlEvent } from './gate.js';

const ORIGIN = 'https://primnox-tester.onrender.com';

function setup(over: Partial<GateDeps> = {}) {
  const deps: GateDeps = {
    allowedOrigins: [ORIGIN],
    verify: vi.fn(async (t: string) => {
      if (t !== 'good') throw new Error('bad');
      return 'user-1234-5678';
    }),
    invokeRunner: vi.fn(async () => ({ status: 200, body: { ok: true, files: [] } })),
    log: vi.fn(),
    ...over,
  };
  return { deps, handle: makeGate(deps) };
}

const post = (body: unknown, headers: Record<string, string> = {}): UrlEvent => ({
  rawPath: '/run',
  headers: { origin: ORIGIN, authorization: 'Bearer good', ...headers },
  body: typeof body === 'string' ? body : JSON.stringify(body),
  requestContext: { http: { method: 'POST' } },
});

describe('sandbox gate', () => {
  it('runs a valid job and passes the runner result through', async () => {
    const { handle, deps } = setup();
    const r = await handle(post({ code: 'print(1)' }));
    expect(r.statusCode).toBe(200);
    expect(JSON.parse(r.body)).toEqual({ ok: true, files: [] });
    expect(deps.invokeRunner).toHaveBeenCalledWith({ code: 'print(1)', files: [] });
    expect(r.headers['access-control-allow-origin']).toBe(ORIGIN);
    expect(r.headers['cache-control']).toBe('no-store');
  });

  it('refuses a missing or bad token before running anything', async () => {
    const { handle, deps } = setup();
    expect((await handle(post({ code: 'x' }, { authorization: '' }))).statusCode).toBe(401);
    expect((await handle(post({ code: 'x' }, { authorization: 'Bearer nope' }))).statusCode).toBe(401);
    expect(deps.invokeRunner).not.toHaveBeenCalled();
  });

  it('refuses oversize code, too many files and bad JSON', async () => {
    const { handle, deps } = setup();
    const big = 'x'.repeat(LIMITS.maxCodeBytes + 1);
    expect((await handle(post({ code: big }))).statusCode).toBe(400);
    const files = Array.from({ length: LIMITS.maxFiles + 1 }, (_, i) => ({ name: `f${i}`, b64: '' }));
    expect((await handle(post({ code: 'x', files }))).statusCode).toBe(400);
    expect((await handle(post('{not json'))).statusCode).toBe(400);
    expect((await handle(post({ code: '  ' }))).statusCode).toBe(400);
    expect(deps.invokeRunner).not.toHaveBeenCalled();
  });

  it('answers preflight and only POST /run', async () => {
    const { handle } = setup();
    const pre = await handle({ headers: { origin: ORIGIN }, requestContext: { http: { method: 'OPTIONS' } } });
    expect(pre.statusCode).toBe(204);
    expect(pre.headers['access-control-allow-origin']).toBe(ORIGIN);
    const get = await handle({ ...post({ code: 'x' }), requestContext: { http: { method: 'GET' } } });
    expect(get.statusCode).toBe(404);
  });

  it('gives no CORS origin to an unlisted site', async () => {
    const { handle } = setup();
    const r = await handle(post({ code: 'x' }, { origin: 'https://evil.example' }));
    expect(r.headers['access-control-allow-origin']).toBeUndefined();
  });

  it('reports a runner outage as 502', async () => {
    const { handle } = setup({ invokeRunner: async () => Promise.reject(new Error('down')) });
    expect((await handle(post({ code: 'x' }))).statusCode).toBe(502);
  });

  it('never logs code or results', async () => {
    const { handle, deps } = setup();
    await handle(post({ code: 'SECRET_CODE_MARKER' }));
    await handle(post({ code: 'y'.repeat(LIMITS.maxCodeBytes + 1) }));
    const logged = JSON.stringify((deps.log as ReturnType<typeof vi.fn>).mock.calls);
    expect(logged).not.toContain('SECRET_CODE_MARKER');
    expect(logged).not.toContain('yyyy');
  });

  it('accepts a base64-encoded body', async () => {
    const { handle } = setup();
    const ev = post('');
    ev.body = Buffer.from(JSON.stringify({ code: 'print(2)' })).toString('base64');
    ev.isBase64Encoded = true;
    expect((await handle(ev)).statusCode).toBe(200);
  });
});
