/* Admin › Overview: how it goes, day by day, and against as many days before (the owner's wish of 2027-01-01).
 *
 * Counted from what is there already: turn_stats (a reply on AI credits: when, whose, which model, how it ended), the accounts, and the spending
 * OpenRouter reports for each key. Nothing new is kept for it, and nothing of what anybody wrote is anywhere near it. Days are UTC's. */

export const RANGES = [7, 30, 90] as const;
export type Range = (typeof RANGES)[number];
/** Spending is read from samples that are let go after 32 days (tester-limits-db.ts prune). What was spent before isn't known. */
const SPEND_KNOWN_DAYS = 31;
const DAY = 86_400_000;

type Query = (sql: string, args?: unknown[]) => Promise<{ rows: Record<string, unknown>[] }>;
/** `spend_usd` null: not known any more. */
export type Totals = { replies: number; failed: number; people: number; joined: number; spend_usd: number | null };
export type Trends = { days: Range; daily: ({ day: string } & Totals)[]; now: Totals; before: Totals };

const n = (x: unknown) => Number(x ?? 0);
const ymd = (ms: number) => new Date(ms).toISOString().slice(0, 10);

/** `days` of them, today the last, each against its own midnight. */
export async function trends(query: Query, days: Range, now = Date.now()): Promise<Trends> {
  const today = Date.parse(`${ymd(now)}T00:00:00Z`);
  const since = today - (days - 1) * DAY;
  // As long before as this is now: "today so far" against a whole day would always look worse.
  const earlier = { from: new Date(since - days * DAY), to: new Date(now - days * DAY) };
  const [replies, joined, spent, both] = await Promise.all([
    query(
      `SELECT to_char(at AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS day, count(*) AS replies, count(*) FILTER (WHERE status = 'failed') AS failed, count(DISTINCT user_id) AS people
         FROM turn_stats WHERE at >= $1 GROUP BY 1`,
      [new Date(since)],
    ),
    query(`SELECT to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS day, count(*) AS joined FROM auth.users WHERE created_at >= $1 GROUP BY 1`, [new Date(since)]),
    query(
      `WITH steps AS (SELECT at, usage_usd - lag(usage_usd) OVER (PARTITION BY user_id ORDER BY at) AS more FROM tester_usage_samples)
       SELECT to_char(at AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS day, sum(greatest(more, 0)) AS usd,
              sum(greatest(more, 0)) FILTER (WHERE at <= $2) AS usd_by_then
         FROM steps WHERE at >= $1 GROUP BY 1`,
      [earlier.from, earlier.to],
    ),
    query(
      `SELECT (SELECT count(DISTINCT user_id) FROM turn_stats WHERE at >= $1) AS people_now,
              (SELECT count(*) FROM turn_stats WHERE at >= $2 AND at <= $3) AS replies_before,
              (SELECT count(*) FROM turn_stats WHERE at >= $2 AND at <= $3 AND status = 'failed') AS failed_before,
              (SELECT count(DISTINCT user_id) FROM turn_stats WHERE at >= $2 AND at <= $3) AS people_before,
              (SELECT count(*) FROM auth.users WHERE created_at >= $2 AND created_at <= $3) AS joined_before`,
      [new Date(since), earlier.from, earlier.to],
    ),
  ]);
  const of = (r: { rows: Record<string, unknown>[] }) => new Map(r.rows.map((x) => [String(x.day), x]));
  const [r, j, s] = [of(replies), of(joined), of(spent)];
  const known = today - (SPEND_KNOWN_DAYS - 1) * DAY;
  const daily = Array.from({ length: days }, (_, i) => {
    const at = since + i * DAY;
    const day = ymd(at);
    return { day, replies: n(r.get(day)?.replies), failed: n(r.get(day)?.failed), people: n(r.get(day)?.people), joined: n(j.get(day)?.joined), spend_usd: at >= known ? n(s.get(day)?.usd) : null };
  });
  const sum = (of_: (d: (typeof daily)[number]) => number) => daily.reduce((a, d) => a + of_(d), 0);
  const b = both.rows[0] ?? {};
  const spentBefore = spent.rows.filter((x) => String(x.day) < ymd(since)).reduce((a, x) => a + n(x.usd_by_then), 0);
  return {
    days,
    daily,
    now: { replies: sum((d) => d.replies), failed: sum((d) => d.failed), people: n(b.people_now), joined: sum((d) => d.joined), spend_usd: sum((d) => d.spend_usd ?? 0) },
    before: { replies: n(b.replies_before), failed: n(b.failed_before), people: n(b.people_before), joined: n(b.joined_before), spend_usd: earlier.from.getTime() >= known ? spentBefore : null },
  };
}

export const rangeOf = (x: unknown): Range => RANGES.find((d) => String(d) === x) ?? 30;
