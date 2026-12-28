import pg from 'pg';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

/* How much one page of /sync and /replay reads, asked of a real Postgres: a stand-in can't say what a query adds up.
   Runs with PRIMNOX_TEST_PG=postgres://… and is skipped without. It makes temporary tables, which stand in front of
   the real ones for this connection and go with it, so nothing in that database is read or changed. */

const url = process.env.PRIMNOX_TEST_PG;
const db = new pg.Client({ connectionString: url });
vi.mock('./db.js', () => ({ tx: vi.fn(), pool: { query: (q: string, p: unknown[]) => db.query(q, p) } }));

const { SYNC_BYTES, syncAfter } = await import('./records.js');
const { replayAfter } = await import('./events.js');

describe.skipIf(!url)('a page, from a real database', () => {
  const ME = 'me';
  beforeAll(async () => {
    await db.connect();
    await db.query(`
      create temp table records (user_id text, id text, kind text, conversation_id text, seq bigint, ts bigint, deleted boolean, body text);
      create temp table record_heads (user_id text, head bigint);
      create temp table events (event_id text, sequence bigint, ts bigint, scope text, conversation_id text, turn_id text, kind text, user_id text, payload_ct jsonb);
      insert into record_heads values ('me', 61);
      -- Text that packs small: 60 rows of 500 KB, which are 30 MB when read and a few hundred KB as stored.
      insert into records select 'me', 'turn_' || g, 'turn', 'conv_1', g, 1, false, repeat('A', 500000) from generate_series(1, 60) g;
      -- And one larger than a page by itself.
      insert into records values ('me', 'turn_61', 'turn', 'conv_1', 61, 1, false, repeat('A', 6000000));
      insert into records select 'other', 'theirs_' || g, 'turn', 'conv_9', g, 1, false, 'x' from generate_series(1, 5) g;
      insert into events select 'evt_' || g, g * 2, 1, 'conversation', 'c', 't', 'token', 'me', jsonb_build_object('ct', repeat('A', 500000)) from generate_series(1, 30) g;
      insert into events select 'evt_x' || g, g * 2 + 1, 1, 'conversation', 'c', 't', 'token', 'other', '{}' from generate_series(1, 30) g;`);
  });
  afterAll(() => db.end());

  it('sync stops at its size, and the pages after it bring every record once', async () => {
    const got: string[] = [];
    let after = 0;
    let pages = 0;
    for (let more = true; more; pages++) {
      const page = await syncAfter(db as never, ME, after);
      const size = page.records.reduce((n, r) => n + (r.body?.length ?? 0), 0);
      expect(page.records.length).toBeGreaterThan(0);
      if (page.records.length > 1) expect(size).toBeLessThanOrEqual(SYNC_BYTES);
      got.push(...page.records.map((r) => r.id));
      after = page.records.at(-1)!.seq;
      more = page.more;
    }
    expect(got).toEqual(Array.from({ length: 61 }, (_, i) => `turn_${i + 1}`));
    expect(pages).toBe(9); // 8 rows of 500 KB in each, then the large one alone
  });

  it('sync still ends at its count, and at nothing', async () => {
    const page = await syncAfter(db as never, 'other', 0, 3);
    expect([page.records.map((r) => r.seq), page.more]).toEqual([[1, 2, 3], true]);
    expect(await syncAfter(db as never, 'other', 3, 3)).toMatchObject({ records: [{ seq: 4 }, { seq: 5 }], more: false });
    expect(await syncAfter(db as never, ME, 61)).toEqual({ records: [], head: 61, more: false });
  });

  it('replay stops at its size too, and goes on from there with nobody else’s events', async () => {
    const got: string[] = [];
    let after = 0;
    for (;;) {
      const page = await replayAfter(ME, after);
      if (!page.length) break;
      expect(JSON.stringify(page).length).toBeLessThan(SYNC_BYTES + 1024 * 1024);
      got.push(...page.map((e) => e.event_id));
      after = Number(page.at(-1)!.sequence);
    }
    expect(got).toEqual(Array.from({ length: 30 }, (_, i) => `evt_${i + 1}`));
    expect((await replayAfter(ME, 0, 3)).map((e) => Number(e.sequence))).toEqual([2, 4, 6]);
  });
});
