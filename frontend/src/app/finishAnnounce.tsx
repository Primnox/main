/* One sentence for a screen reader when a reply ends (tracker 2.8).
 *
 * While a reply streams, only its stage is announced ("Writing…"), never its
 * words; that line then simply disappears, so a reader who can't see the
 * screen heard nothing at the end. This says once, politely, that it ended
 * and how. Only for a reply that was seen running: opening a chat full of
 * finished replies announces nothing.
 */
import { useEffect, useRef, useState } from 'react';

const ENDED = ['completed', 'failed', 'cancelled'];
const SAY: Record<string, string> = {
  completed: 'Reply finished.',
  failed: 'Reply failed.',
  cancelled: 'Reply stopped.',
};

/** What to announce, given the statuses before and after, by turn id: the
 *  newest reply that went from running to ended, if any. */
export function endedSay(before: Map<string, string>, turns: { id: string; status: string }[]): string | null {
  for (let i = turns.length - 1; i >= 0; i--) {
    const t = turns[i];
    const was = before.get(t.id);
    if (was && !ENDED.includes(was) && ENDED.includes(t.status)) return SAY[t.status];
  }
  return null;
}

const hidden: React.CSSProperties = {
  position: 'absolute',
  width: 1,
  height: 1,
  overflow: 'hidden',
  clip: 'rect(0 0 0 0)',
  whiteSpace: 'nowrap',
};

export function FinishAnnouncer({ turns, scope }: { turns: { id: string; status: string }[]; scope: string }) {
  const seen = useRef(new Map<string, string>());
  const scopeRef = useRef(scope);
  const [say, setSay] = useState<{ text: string; n: number } | null>(null);
  useEffect(() => {
    // Another conversation: what was running there is not news here.
    if (scopeRef.current !== scope) {
      scopeRef.current = scope;
      seen.current = new Map();
      setSay(null);
    }
    const text = endedSay(seen.current, turns);
    seen.current = new Map(turns.map((t) => [t.id, t.status]));
    if (text) setSay((s) => ({ text, n: (s?.n ?? 0) + 1 }));
    // The mark nods when a reply lands (styles/motion.css, PrimnoxMark).
    if (text === SAY.completed) window.dispatchEvent(new Event('pnx:reply-done'));
  }, [turns, scope]);
  // Cleared after a moment, so the same sentence next time is a change.
  useEffect(() => {
    if (!say) return;
    const t = window.setTimeout(() => setSay(null), 4000);
    return () => window.clearTimeout(t);
  }, [say]);
  return (
    <div role="status" aria-live="polite" style={hidden}>
      {say ? <span key={say.n}>{say.text}</span> : null}
    </div>
  );
}
