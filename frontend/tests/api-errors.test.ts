import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, api } from '../src/lib/crs';

/* A request the server's validator refuses comes back as FastAPI's list of
   problems, not a sentence. The app threw "422 Unprocessable Entity" for
   it; the person should see what was wrong. */
describe('a refusal from the request validator', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('says which field and why, not the status line', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({
      detail: [{ type: 'string_too_long', loc: ['body', 'name'], msg: 'String should have at most 160 characters' }],
    }), { status: 422, headers: { 'Content-Type': 'application/json' } })));
    const err = await api.createCourse({ name: 'x'.repeat(200), code: '', subject: 'other', exam_at: null }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.message).toBe('name: String should have at most 160 characters');
    expect(err.status).toBe(422);
  });

  it('still uses a plain sentence when the server sends one', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ detail: 'Give the course a name.' }),
      { status: 400, headers: { 'Content-Type': 'application/json' } })));
    const err = await api.createCourse({ name: ' ', code: '', subject: 'other', exam_at: null }).catch((e) => e);
    expect(err.message).toBe('Give the course a name.');
  });
});
