/* Engine v2 storage (migration 0005): one sealed row per chat, turn or
   settings blob, replaced in place, and each person's own change counter.

   PUT /records takes a batch (a turn start and the chat's title go in one
   request); GET /sync returns what changed after a person's last seq, a page
   at a time. Bodies are the client's ciphertext and are never parsed here. */
import type pg from 'pg';

export type RecordKind = 'conv' | 'turn' | 'set';

export interface RecordIn {
  id: string;
  kind: RecordKind;
  conversation_id: string | null;
  ts: number;
  deleted: boolean;
  body: string | null;
}

export interface RecordOut extends RecordIn {
  seq: number;
}

export const MAX_BATCH = 200;
/** One sealed body. A very long reply is ~100 KB of text; this leaves room. */
export const MAX_BODY = 512 * 1024;
export const SYNC_PAGE = 1000;

const ID = /^(conv|turn|set)_[A-Za-z0-9_-]{3,100}$/;
// "<v>.<iv b64>.<ct b64>", as the client's sealRecord writes it: v 1 is plain
// JSON inside, 2 is deflated first. Either way the server sees ciphertext.
const SEALED = /^[12]\.[A-Za-z0-9+/=]{16}\.[A-Za-z0-9+/=]+$/;

export class BadBatch extends Error {}

/** Check a client batch, keeping the last write of any id sent twice. */
export function validateBatch(raw: unknown): RecordIn[] {
  const list = (raw as { records?: unknown })?.records;
  if (!Array.isArray(list) || list.length === 0) throw new BadBatch('Send at least one record.');
  if (list.length > MAX_BATCH) throw new BadBatch(`Send at most ${MAX_BATCH} records at a time.`);
  const out = new Map<string, RecordIn>();
  for (const r of list as Record<string, unknown>[]) {
    const id = r?.id;
    const kind = r?.kind;
    if (typeof id !== 'string' || !ID.test(id)) throw new BadBatch('A record id is malformed.');
    if (kind !== 'conv' && kind !== 'turn' && kind !== 'set') throw new BadBatch('A record kind is unknown.');
    if (!id.startsWith(`${kind}_`)) throw new BadBatch('A record id does not match its kind.');
    const conv = r.conversation_id ?? null;
    if (kind === 'turn' && (typeof conv !== 'string' || !/^conv_[A-Za-z0-9_-]{3,100}$/.test(conv)))
      throw new BadBatch('A turn must name its chat.');
    if (kind === 'conv' && conv !== null && conv !== id) throw new BadBatch('A chat record names another chat.');
    const ts = Number(r.ts);
    if (!Number.isSafeInteger(ts) || ts <= 0) throw new BadBatch('A record time is malformed.');
    const deleted = r.deleted === true;
    const body = r.body ?? null;
    if (deleted) {
      if (body !== null) throw new BadBatch('A deleted record carries no body.');
    } else if (typeof body !== 'string' || body.length > MAX_BODY || !SEALED.test(body)) {
      throw new BadBatch('A record body is not sealed, or is too large.');
    }
    out.set(id, {
      id,
      kind,
      conversation_id: kind === 'conv' ? id : kind === 'turn' ? (conv as string) : null,
      ts,
      deleted,
      body: deleted ? null : (body as string),
    });
  }
  return [...out.values()];
}

type Q = Pick<pg.PoolClient, 'query'>;

/** Write a validated batch inside the caller's transaction. Returns the new head. */
export async function putRecords(c: Q, userId: string, batch: RecordIn[]): Promise<{ head: number }> {
  // Only this person's head row is locked: other people's writes don't wait.
  const { rows } = await c.query<{ head: string }>(
    `INSERT INTO record_heads (user_id, head) VALUES ($1, $2)
     ON CONFLICT (user_id) DO UPDATE SET head = record_heads.head + EXCLUDED.head
     RETURNING head`,
    [userId, batch.length],
  );
  const head = Number(rows[0]!.head);
  const first = head - batch.length + 1;
  await c.query(
    `INSERT INTO records (user_id, id, kind, conversation_id, seq, ts, deleted, body)
     SELECT $1, r.id, r.kind, r.conversation_id, r.seq, r.ts, r.deleted, r.body
       FROM unnest($2::text[], $3::text[], $4::text[], $5::bigint[], $6::bigint[], $7::boolean[], $8::text[])
         AS r(id, kind, conversation_id, seq, ts, deleted, body)
     ON CONFLICT (user_id, id) DO UPDATE SET
       kind = EXCLUDED.kind, conversation_id = EXCLUDED.conversation_id, seq = EXCLUDED.seq,
       ts = EXCLUDED.ts, deleted = EXCLUDED.deleted, body = EXCLUDED.body`,
    [
      userId,
      batch.map((r) => r.id),
      batch.map((r) => r.kind),
      batch.map((r) => r.conversation_id),
      batch.map((_, i) => first + i),
      batch.map((r) => r.ts),
      batch.map((r) => r.deleted),
      batch.map((r) => r.body),
    ],
  );
  // A deleted chat takes its turns with it; its tombstone tells other devices.
  const gone = batch.filter((r) => r.kind === 'conv' && r.deleted).map((r) => r.id);
  if (gone.length) {
    await c.query(`DELETE FROM records WHERE user_id = $1 AND kind = 'turn' AND conversation_id = ANY($2::text[])`, [
      userId,
      gone,
    ]);
  }
  return { head };
}

/** One page of what changed after `after`, oldest first. */
export async function syncAfter(
  c: Q,
  userId: string,
  after: number,
  limit = SYNC_PAGE,
): Promise<{ records: RecordOut[]; head: number; more: boolean }> {
  const [page, heads] = await Promise.all([
    c.query<{ id: string; kind: RecordKind; conversation_id: string | null; seq: string; ts: string; deleted: boolean; body: string | null }>(
      `SELECT id, kind, conversation_id, seq, ts, deleted, body FROM records
        WHERE user_id = $1 AND seq > $2 ORDER BY seq LIMIT $3`,
      [userId, after, limit + 1],
    ),
    c.query<{ head: string }>(`SELECT head FROM record_heads WHERE user_id = $1`, [userId]),
  ]);
  const more = page.rows.length > limit;
  const records = page.rows.slice(0, limit).map((r) => ({
    id: r.id,
    kind: r.kind,
    conversation_id: r.conversation_id,
    seq: Number(r.seq),
    ts: Number(r.ts),
    deleted: r.deleted,
    body: r.body,
  }));
  return { records, head: Number(heads.rows[0]?.head ?? 0), more };
}

/** Everything of a person's, for "start over" (DELETE /vault). */
export async function deleteAllRecords(c: Q, userId: string): Promise<void> {
  await c.query(`DELETE FROM records WHERE user_id = $1`, [userId]);
  await c.query(`DELETE FROM record_heads WHERE user_id = $1`, [userId]);
}
