import { afterEach, describe, expect, it, vi } from 'vitest';
import { HttpTransport } from './transport';

const row = (sequence: number) => ({
  event_id: `evt_${sequence}`,
  sequence,
  ts: 0,
  scope: 'conversation',
  conversation_id: 'conv_1',
  turn_id: 'turn_1',
  kind: 'token',
  payload_ct: null,
});

describe('HttpTransport.replay', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('pages through a history longer than one server page', async () => {
    // The server answers at most 1000 events per call (replayAfter's limit).
    const all = Array.from({ length: 2500 }, (_, i) => row(i + 1));
    const calls: number[] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        const after = Number(new URL(url).searchParams.get('after'));
        calls.push(after);
        const events = all.filter((e) => e.sequence > after).slice(0, 1000);
        const head = events.length ? events[events.length - 1]!.sequence : after;
        return new Response(JSON.stringify({ events, sync: { head } }), { status: 200 });
      }),
    );
    const t = new HttpTransport('https://api.test', () => 'tok');
    const { events, head } = await t.replay(0);
    expect(events).toHaveLength(2500);
    expect(head).toBe(2500);
    expect(calls).toEqual([0, 1000, 2000]);
  });

  it('makes one call when the history fits in a page', async () => {
    const fetch = vi.fn(async () => new Response(JSON.stringify({ events: [row(1), row(2)], sync: { head: 2 } }), { status: 200 }));
    vi.stubGlobal('fetch', fetch);
    const { events, head } = await new HttpTransport('https://api.test', () => 'tok').replay(0);
    expect(events).toHaveLength(2);
    expect(head).toBe(2);
    expect(fetch).toHaveBeenCalledTimes(1);
  });
});
