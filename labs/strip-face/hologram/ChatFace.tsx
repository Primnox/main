import { useEffect, useRef, useState } from 'react';
import { IS_WEB } from '../../lib/platform';
import { face } from './engine';
import { Face, useStrip } from './Face';
import { openFaceStage } from './FaceStage';
import { paceOf, turnMood, type Mood } from './faceMood';

type Turn = { id: string; status: string; assistantText: string; toolCalls: { name: string; status: string }[] };

/* How long it stays in a mood that ends, before it rests. */
const ENDS: Partial<Record<Mood, number>> = { done: 2600, stopped: 3000, error: 4000 };
export const CHAT_FACE = { width: 76, height: 52, zoom: 1.75 };

/** The strip at the foot of a chat, doing what the newest reply is doing. A chat opened with
 *  everything long finished finds it resting: it only celebrates what it was there for. */
export function ChatFace({ turn }: { turn: Turn | undefined }) {
  const now = turnMood(turn, !IS_WEB);
  const [over, setOver] = useState(now in ENDS);
  const was = useRef({ id: turn?.id, mood: now });
  useEffect(() => {
    const before = was.current;
    was.current = { id: turn?.id, mood: now };
    const ms = ENDS[now];
    if (!ms) return setOver(false);
    // Another chat, or this one just opened: nothing happened here.
    if (before.id !== turn?.id || before.mood === now) return undefined;
    setOver(false);
    const t = window.setTimeout(() => setOver(true), ms);
    return () => window.clearTimeout(t);
  }, [turn?.id, now]);

  // The ripples keep the pace the words really arrive at.
  const written = turn?.assistantText.length ?? 0;
  const pace = useRef({ n: written, t: 0 });
  useEffect(() => {
    const t = performance.now();
    if (written > pace.current.n) face.rate(paceOf(written - pace.current.n, t - pace.current.t));
    pace.current = { n: written, t };
    const quiet = window.setTimeout(() => face.rate(0.08), 450);
    return () => window.clearTimeout(quiet);
  }, [written]);

  const on = useStrip();
  if (!on) return null;
  return (
    <button type="button" className="pnx-face-button" aria-label="See Primnox’s face" title="See Primnox’s face" onClick={() => openFaceStage()}>
      <Face mood={over && ENDS[now] ? 'idle' : now} {...CHAT_FACE} rank={1} />
    </button>
  );
}
