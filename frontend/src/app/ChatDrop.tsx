import { useEffect, useRef, useState } from 'react';
import { IS_WEB } from '../lib/platform';
import { Drop } from './Drop';
import { DropBody } from './dropBody';
import { paceOf, turnMood, type Mood } from './dropMood';

type Turn = { id: string; status: string; assistantText: string; toolCalls: { name: string; status: string }[] };

/* One body for the waiting line and the foot of the chat: it is the same drop, moving. */
const body = new DropBody();
const SIZE = 44;

/* How long it stays in a mood that ends, before it rests. */
const ENDS: Partial<Record<Mood, number>> = { done: 2000, stopped: 3000, error: 3000 };

/** Beside "Thinking" and the other waiting words. */
export function WaitingDrop({ status, toolCalls }: { status: string; toolCalls: { name: string; status: string }[] }) {
  return <Drop body={body} mood={turnMood({ status, toolCalls }, !IS_WEB)} size={SIZE} className="pnx-chat-drop" />;
}

/** The drop at the foot of a chat, doing what the newest reply is doing. A chat opened with
 *  everything long finished finds it resting: it only celebrates what it was there for. */
export function ChatDrop({ turn }: { turn: Turn | undefined }) {
  const now = turnMood(turn, !IS_WEB);
  const [over, setOver] = useState(now in ENDS);
  const was = useRef({ id: turn?.id, mood: now });
  useEffect(() => {
    const before = was.current;
    was.current = { id: turn?.id, mood: now };
    const ms = ENDS[now];
    if (!ms) {
      setOver(false);
      return undefined;
    }
    // Another chat, or this one just opened: nothing happened here.
    if (before.id !== turn?.id || before.mood === now) return undefined;
    setOver(false);
    const t = window.setTimeout(() => setOver(true), ms);
    return () => window.clearTimeout(t);
  }, [turn?.id, now]);

  // Its wave keeps the pace the words really arrive at.
  const written = turn?.assistantText.length ?? 0;
  const pace = useRef({ n: written, t: 0 });
  useEffect(() => {
    const t = performance.now();
    if (written > pace.current.n) body.rate = paceOf(written - pace.current.n, t - pace.current.t);
    pace.current = { n: written, t };
    const quiet = window.setTimeout(() => {
      body.rate = 0.08;
    }, 450);
    return () => window.clearTimeout(quiet);
  }, [written]);

  return <Drop body={body} mood={over && ENDS[now] ? 'idle' : now} size={SIZE} className="pnx-chat-drop" />;
}
