/* What the people who run Primnox can do to every copy of it at once: show a sentence, and let a part rest (the owner's wish of 2026-12-31).

   That is all of it, on purpose. A copy only ever reads two things from here, words to show as words and the names of parts it knows;
   nothing in it can open a chat, change a setting, run anything or lead to an address. Admins only, and each change is in the log. */

import { randomUUID } from 'node:crypto';

export const PARTS = ['sync', 'credits', 'files', 'pages'] as const;
export type Part = (typeof PARTS)[number];
export interface Notice {
  id: string;
  text: string;
  kind: 'info' | 'warning';
  until: string;
}
export interface Controls {
  notice: Notice | null;
  off: Part[];
}
export const NOTHING: Controls = { notice: null, off: [] };
const LONGEST = 300;
const MOST_HOURS = 168;

type Query = (sql: string, args?: unknown[]) => Promise<{ rows: Record<string, unknown>[] }>;

/** What an admin sent, or why not. */
export function parseControls(body: unknown, now = Date.now()): Controls | string {
  const b = (body ?? {}) as { notice?: unknown; off?: unknown };
  if (!Array.isArray(b.off) || b.off.some((p) => !PARTS.includes(p as Part))) return 'Choose which parts are to rest.';
  const off = PARTS.filter((p) => (b.off as unknown[]).includes(p));
  if (b.notice === null || b.notice === undefined) return { notice: null, off };
  const n = b.notice as { text?: unknown; kind?: unknown; hours?: unknown };
  // eslint-disable-next-line no-control-regex
  const text = typeof n.text === 'string' ? n.text.replace(/[\u0000-\u001f\u007f\u200b-\u200f\u202a-\u202e]+/g, ' ').replace(/ {2,}/g, ' ').trim() : '';
  if (!text) return 'Write the message, or take it away.';
  if (text.length > LONGEST) return `Keep the message under ${LONGEST} characters.`;
  // Whoever got hold of an admin's account could send everybody to a page of theirs.
  if (/:\/\/|\bwww\.|\b[\w-]+\.(?:com|net|org|io|tech|app|dev|in|co|xyz|link|site|online)\b/i.test(text)) return 'A message can’t have an address in it. Say it in words.';
  const hours = typeof n.hours === 'number' && Number.isFinite(n.hours) ? Math.min(MOST_HOURS, Math.max(1, Math.round(n.hours))) : 24;
  return { notice: { id: randomUUID(), text, kind: n.kind === 'warning' ? 'warning' : 'info', until: new Date(now + hours * 3_600_000).toISOString() }, off };
}

export class ControlsStore {
  private kept: Controls = NOTHING;
  private readAt = -Infinity;

  constructor(
    private query: Query,
    private now: () => number = Date.now,
    private keepMs = 15_000,
  ) {}

  /** Asked by everybody, so read once in a while. With the database away, what was true last: never an error. */
  async read(): Promise<Controls> {
    if (this.now() - this.readAt >= this.keepMs) {
      this.readAt = this.now();
      try {
        const row = (await this.query(`SELECT notice, off FROM app_controls`)).rows[0];
        this.kept = { notice: (row?.notice as Notice | null | undefined) ?? null, off: PARTS.filter((p) => ((row?.off as string[] | undefined) ?? []).includes(p)) };
      } catch {
        /* as it was */
      }
    }
    const { notice, off } = this.kept;
    return { notice: notice && Date.parse(notice.until) > this.now() ? notice : null, off };
  }

  async write(next: Controls, by: string): Promise<void> {
    await this.query(
      `INSERT INTO app_controls (only_row, notice, off, changed_at, changed_by) VALUES (true, $1::jsonb, $2::text[], now(), $3)
       ON CONFLICT (only_row) DO UPDATE SET notice = EXCLUDED.notice, off = EXCLUDED.off, changed_at = now(), changed_by = EXCLUDED.changed_by`,
      [next.notice ? JSON.stringify(next.notice) : null, next.off, by],
    );
    this.kept = next;
    this.readAt = this.now();
  }
}
