/* How the list stands for the person who just ticked something: at once, and not when the service has answered. What they
 * did is laid over what the service last said until it has said so itself, and taken off again if it refuses. One change
 * is sent after another: each answer is the whole list, and an earlier answer that came later undid a later tick. */
import { useCallback, useMemo, useRef, useState } from 'react';
import { ApiError, api, errorText, type Todo, type Todos } from '../../lib/crs';
import { byDue } from './due';

/** What could not be done, and what was wanted of it. */
export type Refused = { things: Todo[]; wanted: Todo['state']; error: string; /** It is on nobody's list any more. */ gone: boolean };

export function lay(all: Todos, asked: ReadonlyMap<number, Todo>): Todos {
  if (!asked.size) return all;
  const mine = [...asked.values()];
  return {
    open: [...all.open.filter((t) => !asked.has(t.id)), ...mine.filter((t) => t.state === 'open')].sort(byDue),
    settled: [...mine.filter((t) => t.state !== 'open'), ...all.settled.filter((t) => !asked.has(t.id))].sort((a, b) => b.changed_at - a.changed_at || b.id - a.id),
  };
}

/** `stamp` goes up with every change that begins or ends: a list asked for before one, and got after it, is an old list. */
export function useStanding(all: Todos, setAll: (t: Todos) => void, stamp: { current: number }) {
  const [asked, setAsked] = useState<ReadonlyMap<number, Todo>>(new Map());
  const [refused, setRefused] = useState<Refused | null>(null);
  const line = useRef<Promise<void>>(Promise.resolve());
  const latest = useRef(new Map<number, Todo>());
  const now = useMemo(() => lay(all, asked), [all, asked]);
  const known = useRef(all);
  known.current = all;

  /** Asked again without a word: what is shown stays if there is no answer. */
  const look = useCallback(async () => {
    const at = stamp.current;
    const got = await api.todos().catch(() => null);
    if (got && at === stamp.current && JSON.stringify(got) !== JSON.stringify(known.current)) setAll(got);
  }, [setAll, stamp]);

  const change = useCallback((t: Todo, state: Todo['state'], after?: (ok: boolean) => void) => {
    const as: Todo = { ...t, state, why: null, changed_at: Date.now() };
    latest.current.set(t.id, as);
    setAsked(new Map(latest.current));
    setRefused(null);
    stamp.current += 1;
    line.current = line.current.then(async () => {
      let got: Todos | null = null;
      let wrong: unknown = null;
      try {
        got = await api.changeTodo(t.id, { state });
      } catch (e) {
        wrong = e;
      }
      // Ticked and unticked before the first had an answer: only what was asked last counts.
      stamp.current += 1;
      const last = latest.current.get(t.id) === as;
      if (last) latest.current.delete(t.id);
      if (got) setAll(got);
      setAsked(new Map(latest.current));
      if (got || !last) return after?.(!!got);
      setRefused((r) => ({ things: r && r.wanted === state ? [...r.things.filter((x) => x.id !== t.id), t] : [t], wanted: state, error: errorText(wrong), gone: wrong instanceof ApiError && wrong.status === 404 }));
      after?.(false);
      void look();
    });
  }, [setAll, look, stamp]);

  return { now, change, refused, look };
}
