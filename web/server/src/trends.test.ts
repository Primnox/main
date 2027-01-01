import pg from 'pg';
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { rangeOf, trends } from './trends.js';

it('a range is one of three, and a month otherwise', () => {
  expect(['7', '30', '90', '8', undefined, "1'; DROP"].map(rangeOf)).toEqual([7, 30, 90, 30, 30, 30]);
});

const url = process.env.PRIMNOX_TEST_PG;
describe.skipIf(!url)('in a real database', () => {
  const db = new pg.Client({ connectionString: url });
  const NOW = Date.parse('2027-01-10T12:00:00Z');
  const [A, B] = ['00000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-00000000000b'];
  // auth.users is Supabase's: here it is a table of this connection's own.
  const read = (days: 7 | 30 | 90) => trends((sql, args) => db.query(sql.replaceAll('auth.users', 'users_here'), args as unknown[]), days, NOW);
  beforeAll(async () => {
    await db.connect();
    await db.query(`create temp table turn_stats (user_id uuid, at timestamptz, status text);
                    create temp table users_here (created_at timestamptz);
                    create temp table tester_usage_samples (user_id uuid, at timestamptz, usage_usd numeric)`);
  });
  afterAll(() => db.end());
  beforeEach(() => db.query('truncate turn_stats, users_here, tester_usage_samples'));
  const reply = (who: string, at: string, status = 'completed') => db.query('insert into turn_stats values ($1, $2, $3)', [who, at, status]);
  const sample = (who: string, at: string, usd: number) => db.query('insert into tester_usage_samples values ($1, $2, $3)', [who, at, usd]);

  it('has every day, the empty ones too, and counts a person once however many days', async () => {
    await reply(A, '2027-01-10T01:00:00Z');
    await reply(A, '2027-01-09T23:59:00Z', 'failed');
    await reply(B, '2027-01-04T00:00:00Z');
    await reply(B, '2027-01-03T23:59:59Z'); // the day before the seven
    await db.query(`insert into users_here values ('2027-01-08T09:00:00Z'), ('2026-12-30T09:00:00Z')`);
    const t = await read(7);
    expect(t.daily.map((d) => d.day)).toEqual(['04', '05', '06', '07', '08', '09', '10'].map((d) => `2027-01-${d}`));
    expect(t.daily.map((d) => [d.replies, d.failed, d.people, d.joined])).toEqual([[1, 0, 1, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 1], [1, 1, 1, 0], [1, 0, 1, 0]]);
    expect(t.now).toMatchObject({ replies: 3, failed: 1, people: 2, joined: 1 });
    expect(t.before).toMatchObject({ replies: 0, people: 0, joined: 1 }); // the last reply is after this time of that day
  });

  it('compares with the same time of day', async () => {
    await reply(A, '2027-01-03T11:59:00Z');
    await reply(A, '2027-01-03T12:01:00Z');
    expect((await read(7)).before.replies).toBe(1);
  });

  it('adds up what each person’s total went up by, and never below nothing', async () => {
    await sample(A, '2026-12-27T10:00:00Z', 1);
    await sample(A, '2027-01-02T10:00:00Z', 1.25); // before
    await sample(A, '2027-01-05T10:00:00Z', 1.75);
    await sample(A, '2027-01-05T11:00:00Z', 1.7); // a correction
    await sample(A, '2027-01-10T10:00:00Z', 1.9);
    await sample(B, '2027-01-05T10:00:00Z', 5); // their first: how much of it is new isn't known
    const t = await read(7);
    expect(t.daily.find((d) => d.day === '2027-01-05')!.spend_usd).toBeCloseTo(0.5);
    expect(t.now.spend_usd).toBeCloseTo(0.7);
    expect(t.before.spend_usd).toBeCloseTo(0.25);
  });

  it('says nothing of spending that isn’t known any more', async () => {
    const t = await read(90);
    expect(t.daily.filter((d) => d.spend_usd === null)).toHaveLength(59);
    expect(t.before.spend_usd).toBeNull();
    expect((await read(30)).before.spend_usd).toBeNull();
  });
});
