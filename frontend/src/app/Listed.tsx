/* What a reply put on the to-do list or took off it, said where it happened. Several new things are a list to tick
 * right there, and show how they stand now, not how they stood that day; anything else is a line, with a way to have it
 * otherwise. The model decides, and the person has the last word. */
import { useEffect, useMemo, useState } from 'react';
import { Button, Caption1, Link } from '@fluentui/react-components';
import { PnxCheckCircleFilled, PnxTaskList, type ToolCall } from '@primnox/ui';
import { api, errorText, type Todo, type Todos } from '../lib/crs';
import { dueSaid } from './todo/due';

type One = NonNullable<ToolCall['todos']>[number];
const SAID = { open: 'On your list', done: 'Done', dropped: 'Off your list' } as const;

/* A later reply ticks what an earlier one listed, further up the same page. */
const NEWS = 'pnx:todos';
const tell = () => window.dispatchEvent(new Event(NEWS));

function useNow(on: boolean): [Todos | null, (t: Todos) => void] {
  const [now, setNow] = useState<Todos | null>(null);
  useEffect(() => {
    if (!on) return undefined;
    let live = true;
    const look = () => void api.todos().then((t) => live && setNow(t), () => undefined);
    look();
    window.addEventListener(NEWS, look);
    window.addEventListener('focus', look);
    return () => {
      live = false;
      window.removeEventListener(NEWS, look);
      window.removeEventListener('focus', look);
    };
  }, [on]);
  return [now, setNow];
}

export function Listed({ calls, onOpen }: { calls: readonly ToolCall[]; onOpen?: () => void }) {
  // The last word on each: added and ticked in one reply is ticked.
  const all = useMemo(() => [...new Map(calls.flatMap((c) => c.todos ?? []).map((t) => [t.id, t])).values()], [calls]);
  const added = all.filter((t) => t.state === 'open');
  const asList = added.length > 1;
  const [now, setNow] = useNow(asList);
  const [undone, setUndone] = useState<ReadonlySet<number>>(new Set());
  const [failed, setFailed] = useState<string | null>(null);
  const heard = all.map((t) => `${t.id}${t.state}`).join(' ');
  useEffect(() => {
    if (heard) tell();
  }, [heard]);
  if (!all.length) return null;

  const change = async (id: number, state: Todo['state']) => {
    setFailed(null);
    try {
      const got = await api.changeTodo(id, { state });
      if (asList) setNow(got);
      tell();
      return true;
    } catch (e) {
      setFailed(errorText(e, 'That could not be changed.'));
      return false;
    }
  };
  const undo = async (t: One) => {
    if (await change(t.id, t.state === 'open' ? 'dropped' : 'open')) setUndone((u) => new Set([...u, t.id]));
  };
  /* Not among the open nor the lately settled: settled long ago. */
  const stands = (t: One): Todo['state'] => (!now || now.open.some((x) => x.id === t.id) ? 'open' : now.settled.find((x) => x.id === t.id)?.state ?? 'done');

  return (
    <div className="pnx-kept pnx-listed">
      {asList && (
        <section className="pnx-listed-many" aria-label="On your list">
          <Link as="button" className="pnx-kept-word" onClick={onOpen} title="Open your to-do list">On your list</Link>
          <ul>
            {added.map((t) => {
              const state = stands(t);
              const words = now?.open.find((x) => x.id === t.id)?.text ?? t.text;
              return (
                <li key={t.id} data-state={state}>
                  <button type="button" aria-label={`${state === 'open' ? 'Done' : 'Put back'}: ${words}`} onClick={() => void change(t.id, state === 'open' ? 'done' : 'open')}>
                    <i aria-hidden="true">{state === 'done' && <PnxCheckCircleFilled />}</i>
                    <span>{words}{!!t.due && <small>{dueSaid(t, Date.now())}</small>}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      )}
      {(asList ? all.filter((t) => t.state !== 'open') : all).map((t) => (
        <div key={t.id} className="pnx-kept-one">
          <PnxTaskList fontSize={16} aria-hidden="true" />
          <Caption1>
            <Link as="button" className="pnx-kept-word" onClick={onOpen} title="Open your to-do list">{undone.has(t.id) ? (t.state === 'open' ? 'Taken off' : 'Back on your list') : SAID[t.state]}</Link>: {t.text}{t.state === 'open' && t.due && !undone.has(t.id) ? `, ${dueSaid(t, Date.now()).toLowerCase()}` : ''}
            {t.why && !undone.has(t.id) ? ` (${t.why})` : ''}
          </Caption1>
          {!undone.has(t.id) && (
            <Button className="pnx-kept-forget" appearance="transparent" size="small" aria-label={`${t.state === 'open' ? 'Take off' : 'Put back'}: ${t.text}`} onClick={() => void undo(t)}>
              {t.state === 'open' ? 'Take off' : 'Put back'}
            </Button>
          )}
        </div>
      ))}
      {failed && <Caption1 role="alert">{failed}</Caption1>}
    </div>
  );
}
