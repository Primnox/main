/* A message typed while a turn ran is read after the model's current step. If the turn ends first, the
 * backend marks it "missed" (kernel/scheduler.py). What happens to it then:
 *
 * - the turn finished by itself: it goes out as the next message, so nothing typed is lost;
 * - the turn was stopped: it goes back into the box instead. Measured 2026-12-20 in Code: a scan of the
 *   whole user folder ran for minutes, "the project is PRIMNOX" and its path were typed meanwhile, the
 *   turn was stopped, and both were simply gone (Code never sent them on). Sending them after a Stop
 *   would start work the person had just stopped, so they are handed back to edit or send.
 *
 * Only for turns this window saw running: opening a chat replays its old events, and a note missed
 * days ago must not be sent again. */

export interface NoteLike { id: string; text: string; status: string }
export interface TurnLike { id: string; status: string; notes?: NoteLike[] }

const FINAL = new Set(['completed', 'failed', 'cancelled']);

export interface MissedNotes { send: string[]; restore: string[] }

export function takeMissedNotes(turns: TurnLike[], seenRunning: Set<string>, handled: Set<string>): MissedNotes {
  const out: MissedNotes = { send: [], restore: [] };
  for (const t of turns) {
    if (!FINAL.has(t.status)) seenRunning.add(t.id);
    for (const n of t.notes ?? []) {
      if (n.status !== 'missed' || handled.has(n.id)) continue;
      handled.add(n.id);
      if (!seenRunning.has(t.id) || !n.text.trim()) continue;
      (t.status === 'cancelled' ? out.restore : out.send).push(n.text);
    }
  }
  return out;
}

/** The box's text with the handed-back messages after it, one per line. */
export function withRestored(draft: string, restore: string[]): string {
  const back = restore.join('\n');
  if (!back) return draft;
  return draft.trim() ? `${draft.replace(/\s+$/, '')}\n${back}` : back;
}
