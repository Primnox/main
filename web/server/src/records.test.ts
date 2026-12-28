import { describe, expect, it } from 'vitest';
import { BadBatch, MAX_BATCH, putRecords, syncAfter, validateBatch } from './records.js';

const sealed = `1.${'A'.repeat(16)}.QUJDRA==`;
const rec = (over: Record<string, unknown> = {}) => ({
  id: 'turn_0001-aaaa',
  kind: 'turn',
  conversation_id: 'conv_0001-bbbb',
  ts: 1_800_000_000_000,
  deleted: false,
  body: sealed,
  ...over,
});

describe('validateBatch', () => {
  it('accepts sealed turns, chats and settings', () => {
    const out = validateBatch({
      records: [rec(), rec({ id: 'conv_0001-bbbb', kind: 'conv', conversation_id: null }), rec({ id: 'set_main', kind: 'set', conversation_id: null })],
    });
    expect(out.map((r) => [r.id, r.conversation_id])).toEqual([
      ['turn_0001-aaaa', 'conv_0001-bbbb'],
      ['conv_0001-bbbb', 'conv_0001-bbbb'],
      ['set_main', null],
    ]);
  });

  it('keeps the last write of an id sent twice', () => {
    const out = validateBatch({ records: [rec({ ts: 1 }), rec({ ts: 2 })] });
    expect(out).toHaveLength(1);
    expect(out[0]!.ts).toBe(2);
  });

  it('refuses plaintext, wrong kinds, orphan turns, bodies on tombstones and oversize batches', () => {
    const bad = [
      { records: [rec({ body: '{"text":"hello"}' })] },
      { records: [rec({ kind: 'msg' })] },
      { records: [rec({ id: 'conv_x123' })] },
      { records: [rec({ conversation_id: null })] },
      { records: [rec({ deleted: true })] },
      { records: [rec({ id: 'turn_../../etc' })] },
      { records: Array.from({ length: MAX_BATCH + 1 }, (_, i) => rec({ id: `turn_${1000 + i}` })) },
      { records: [] },
      {},
    ];
    for (const b of bad) expect(() => validateBatch(b), JSON.stringify(b).slice(0, 80)).toThrow(BadBatch);
  });

  it('a deleted chat is a bodyless tombstone', () => {
    const [r] = validateBatch({ records: [rec({ id: 'conv_0001-bbbb', kind: 'conv', conversation_id: null, deleted: true, body: null })] });
    expect(r).toMatchObject({ deleted: true, body: null });
  });
});

/** A query recorder standing in for pg, enough to check what is sent. */
function fakeDb(head = 0) {
  const calls: { sql: string; params: unknown[] }[] = [];
  return {
    calls,
    async query(sql: string, params: unknown[] = []) {
      calls.push({ sql, params });
      if (/record_heads/.test(sql) && /RETURNING head/.test(sql)) {
        head += params[1] as number;
        return { rows: [{ head: String(head) }] };
      }
      if (/SELECT head/.test(sql)) return { rows: [{ head: String(head) }] };
      return { rows: [] };
    },
  };
}

describe('putRecords and syncAfter', () => {
  it('numbers a batch from the person\u2019s own head, in order', async () => {
    const db = fakeDb(10);
    const batch = validateBatch({ records: [rec(), rec({ id: 'turn_0002-cccc' })] });
    const { head } = await putRecords(db as never, 'user-1', batch);
    expect(head).toBe(12);
    const insert = db.calls.find((c) => /INSERT INTO records/.test(c.sql))!;
    expect(insert.params[4]).toEqual([11, 12]);
    expect(db.calls.some((c) => /DELETE FROM records/.test(c.sql))).toBe(false);
  });

  it('a deleted chat drops its turns', async () => {
    const db = fakeDb();
    await putRecords(db as never, 'user-1', validateBatch({ records: [rec({ id: 'conv_0001-bbbb', kind: 'conv', conversation_id: null, deleted: true, body: null })] }));
    const del = db.calls.find((c) => /DELETE FROM records/.test(c.sql))!;
    expect(del.params).toEqual(['user-1', ['conv_0001-bbbb']]);
  });

  it('reports whether another page follows', async () => {
    const rows = Array.from({ length: 3 }, (_, i) => ({ id: `turn_${100 + i}`, kind: 'turn', conversation_id: 'conv_1234', seq: String(i + 1), ts: '1', deleted: false, body: sealed }));
    const db = {
      async query(sql: string) {
        if (/FROM records/.test(sql)) return { rows };
        return { rows: [{ head: '3' }] };
      },
    };
    const page = await syncAfter(db as never, 'user-1', 0, 2);
    expect(page.records.map((r) => r.seq)).toEqual([1, 2]);
    expect(page.more).toBe(true);
    expect(page.head).toBe(3);
  });

  it('says that more follows when a page ends early for its size, not only for its count', async () => {
    const row = { id: 'turn_100', kind: 'turn', conversation_id: 'conv_1234', seq: '1', ts: '1', deleted: false, body: sealed };
    const page = (found: string) => syncAfter({ query: async (sql: string) => (/FROM records/.test(sql) ? { rows: [{ ...row, found }] } : { rows: [{ head: '9' }] }) } as never, 'user-1', 0, 1000);
    expect((await page('9')).more).toBe(true);
    expect((await page('1')).more).toBe(false);
    expect((await page('9')).records[0]).not.toHaveProperty('found');
  });
});
