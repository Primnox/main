/* A send that got no answer is retried under the same id. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from '../src/lib/crs';

afterEach(() => vi.unstubAllGlobals());

describe('sending a message again', () => {
  it('keeps the id until the server answers, then makes a new one', async () => {
    const ids: string[] = [];
    let fail = true;
    vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) => {
      ids.push(JSON.parse(String(init.body)).client_message_id);
      if (fail) throw new TypeError('network');
      return new Response('{"turn_id":"t1"}', { status: 200, headers: { 'Content-Type': 'application/json' } });
    }));
    await expect(api.send('c1', 'hello')).rejects.toThrow();
    fail = false;
    await api.send('c1', 'hello');
    await api.send('c1', 'hello');
    expect(ids[1]).toBe(ids[0]);
    expect(ids[2]).not.toBe(ids[1]);
  });
});
