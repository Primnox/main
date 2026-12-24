/* The task list under a request Code is working on, in Poured and Liquid: a bead for each on a thread. One that is done
 * fills and sends a drop down to the next, which is the large one while it is being worked on. Flat has its ticks
 * (SessionPanes.tsx, TaskList), and the Tasks pane has those everywhere.
 *
 * It is drawn when something changes and while a drop runs, and not in between: a job here may take an hour. */
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { prefersReducedMotion } from '../../lib/motionPrefs';
import { Rail } from '../todo/Rail';
import { fallTime, LAST, type Bead, type Run } from '../todo/thread';
import type { Task } from './SessionPanes';

const SAID: Record<Task['status'], string> = { done: 'Done:', active: 'Working on:', todo: 'To do:', dropped: 'Not needed:' };

export function TaskThread({ tasks }: { tasks: Task[] }) {
  const list = useRef<HTMLOListElement>(null);
  const runs = useRef<Run[]>([]);
  const [moving, setMoving] = useState(false);
  // The clock beside it ticks each second and hands over the same list as another one each time.
  const states = tasks.map((t) => t.status).join(' ');
  const beads = useMemo<Bead[]>(() => states.split(' ').map((s, i) => ({ id: i + 1, state: s === 'done' || s === 'dropped' ? s : 'open' })), [states]);
  const was = useRef(states);
  useLayoutEffect(() => {
    const before = was.current.split(' ');
    was.current = states;
    const now = states.split(' ');
    // Another list, and not this one a step further.
    if (before.length !== now.length || prefersReducedMotion()) return;
    const done = now.flatMap((s, i) => (s === 'done' && before[i] !== 'done' && now.slice(i + 1).some((n) => n === 'active' || n === 'todo') ? [i] : []));
    if (!done.length) return;
    const at = [...(list.current?.querySelectorAll<HTMLElement>('[data-bead]') ?? [])].map((e) => e.getBoundingClientRect().top);
    // Several at once, as when it says so only at the end: the last one runs, or it would rain.
    const i = done[done.length - 1];
    const next = now.findIndex((s, k) => k > i && (s === 'active' || s === 'todo'));
    runs.current = [{ id: i + 1, way: 'next', born: performance.now(), time: fallTime((at[next] ?? 0) - (at[i] ?? 0)) }];
    setMoving(true);
  }, [states]);
  useEffect(() => {
    if (!moving) return undefined;
    const t = window.setTimeout(() => { runs.current = []; setMoving(false); }, LAST);
    return () => window.clearTimeout(t);
  }, [moving, states]);
  return (
    <div className="pnx-hang pnx-code-tasks">
      <Rail beads={beads} runs={runs} moving={moving} />
      <ol ref={list}>
        {tasks.map((t, i) => (
          <li key={i} data-is={t.status} aria-current={t.status === 'active' ? 'step' : undefined}>
            <span className="pnx-hung-bead" data-bead={i + 1} aria-hidden="true" />
            <span className="pnx-code-task" dir="auto"><span className="pnx-hung-aloud">{SAID[t.status]} </span>{t.text}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
