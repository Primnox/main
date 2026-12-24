/* What is left to do, in Poured and Liquid: each thing a bead on a thread of liquid, with its words large beside it.
 * Ticked, the bead fills and lets go: it runs down the thread into a pool, which stands higher the more is done. Undo
 * brings it back up. The list where things are flat is in TodoView.tsx, with the same words and the same things to do.
 *
 * A row that was ticked keeps its place until nothing has been ticked for a moment. Ticking several one after another,
 * the next one would otherwise slide under the pointer and be ticked by mistake. */
import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Button } from '@fluentui/react-components';
import { PnxClock16, PnxUndo16, useThemeMode } from '@primnox/ui';
import { api, errorText, type Todo, type Todos } from '../../lib/crs';
import { prefersReducedMotion } from '../../lib/motionPrefs';
import { Painted, useDressed, type Paint } from '../liquid/Painted';
import { Rail } from './Rail';
import { doneThisWeek, drawPool, fallTime, fullness, LAST, liquidOf, short, sideOf, since, weekSaid, type Bead, type Run } from './thread';
import { byDue, dueSaid, isLate } from './due';
import { useMinute } from '../../lib/useMinute';
import { useStanding, type Refused } from './useStanding';

const PAUSE = 900;
const CLOSE = 280;
/** Another chat may have changed the list while it is being looked at. */
const LOOK_AGAIN = 12_000;
/** How far down in the pool's box its surface is, empty and full (styles/style-todo.css leaves the room). */
const LOW = 46;
const HIGH = 16;

export type ThreadListProps = {
  all: Todos; setAll: (t: Todos) => void; stamp: { current: number }; onOpenChat?: (id: string) => void;
  /** What was done or dropped lately, as it is shown where things are flat. */
  settled: (now: Todos, putBack: (t: Todo) => void) => JSX.Element | null;
  onLeft: (n: number) => void;
};

type RowProps = { /** By the minute, for "Today" and "Was due". */ at: number; t: Todo; state: Todo['state']; first: boolean; back: boolean; closing: boolean; tick: (t: Todo, state: Todo['state']) => void; openChat?: (id: string) => void; noTime: (t: Todo) => void };
const Row = memo(function Row({ at, t, state, first, back, closing, tick, openChat, noTime }: RowProps) {
  const gone = state !== 'open';
  const box = useRef<HTMLInputElement>(null);
  return (
    <li className="pnx-hung" data-first={first || undefined} data-gone={gone ? state : undefined} data-back={back || undefined} data-closing={closing || undefined}>
      <div className="pnx-hung-in">
        <label>
          <span className="pnx-hung-bead" data-bead={t.id}>
            <input
              ref={box}
              type="checkbox"
              checked={state === 'done'}
              onChange={() => tick(t, gone ? 'open' : 'done')}
              onKeyDown={(e) => {
                // Everywhere else in the app Enter presses what is in focus.
                if (e.key !== 'Enter' || e.repeat) return;
                e.preventDefault();
                tick(t, gone ? 'open' : 'done');
              }}
            />
          </span>
          <span className="pnx-hung-words" dir="auto">
            {t.text}
            {!!t.due && !gone && <span className="pnx-hung-due" data-late={isLate(t, at) || undefined}><PnxClock16 aria-hidden="true" />{dueSaid(t, at)}</span>}
          </span>
        </label>
        {!gone && (
          <span className="pnx-hung-acts">
            {!!t.due && (
              <Button
                className="pnx-todo-do"
                appearance="subtle"
                aria-label={`No time: ${t.text}`}
                title="Take its time away"
                onClick={() => {
                  // As with Not needed, below: the button is gone with the time.
                  box.current?.focus({ preventScroll: true });
                  noTime(t);
                }}
              >
                No time
              </Button>
            )}
            {t.conversation_id && openChat && (
              <Button className="pnx-todo-do" appearance="subtle" aria-label={`Open the chat it came from: ${t.text}`} onClick={() => openChat(t.conversation_id!)}>Its chat</Button>
            )}
            <Button
              className="pnx-todo-do"
              aria-label={`Not needed: ${t.text}`}
              onClick={() => {
                // This button goes with the row; whoever is on the keyboard is not left nowhere.
                box.current?.focus({ preventScroll: true });
                tick(t, 'dropped');
              }}
            >
              Not needed
            </Button>
          </span>
        )}
      </div>
    </li>
  );
});

const saidOf = (r: Refused): string => {
  if (r.gone) return r.error;
  const what = r.things.length > 1 ? `${r.things.length} things are` : `“${short(r.things[0].text)}” is`;
  return `${what} ${r.wanted === 'open' ? 'not back on your list' : 'still on your list'}. ${r.error}`;
};

export function ThreadList({ all, setAll, stamp, onOpenChat, settled, onLeft }: ThreadListProps) {
  const way = useDressed();
  const day = useThemeMode().effectiveMode === 'light';
  const { now, change, refused, look } = useStanding(all, setAll, stamp);
  /** Ticked just now, and still in their places. */
  const [held, setHeld] = useState<ReadonlyMap<number, Todo>>(new Map());
  const [closing, setClosing] = useState(false);
  const [moving, setMoving] = useState(false);
  const [back, setBack] = useState<ReadonlySet<number>>(new Set());
  /** What was ticked or put aside here, in order: Undo takes them back one by one. */
  const [did, setDid] = useState<{ t: Todo; state: 'done' | 'dropped' }[]>([]);
  const [said, setSaid] = useState<Todo | null>(null);
  const runs = useRef<Run[]>([]);
  const minute = useMinute();
  const list = useRef<HTMLUListElement>(null);
  const pool = useRef<HTMLDivElement>(null);
  const undo = useRef<HTMLButtonElement>(null);
  /** Put back with the keyboard: that is where to go on from. */
  const goTo = useRef<number | null>(null);
  const timers = useRef<{ close?: number; gone?: number; rest?: number }>({});
  const mine = useRef({ held, now });
  mine.current = { held, now };

  const open = useMemo(() => new Set(now.open.map((t) => t.id)), [now.open]);
  const rows = useMemo(() => [...now.open, ...[...held.values()].filter((t) => !open.has(t.id))].sort(byDue), [now.open, held, open]);
  const stateOf = useCallback((t: Todo): Todo['state'] => (open.has(t.id) ? 'open' : held.get(t.id)?.state ?? 'done'), [open, held]);
  const left = now.open.length;
  useEffect(() => onLeft(left), [left, onLeft]);

  /* ── what moves ── */
  const run = useCallback((id: number, way: Run['way']) => {
    const from = list.current?.querySelector(`[data-bead="${id}"]`)?.getBoundingClientRect();
    const to = pool.current?.getBoundingClientRect();
    runs.current = [...runs.current.filter((r) => r.id !== id), { id, way, born: performance.now(), time: fallTime(from && to ? to.top + LOW - from.top : 400) }];
    if (prefersReducedMotion()) return;
    setMoving(true);
    window.clearTimeout(timers.current.rest);
    timers.current.rest = window.setTimeout(() => {
      runs.current = runs.current.filter((r) => mine.current.held.has(r.id));
      setMoving(false);
      setBack(new Set());
    }, LAST);
  }, []);

  /* The rows close up once the person has stopped for a moment. */
  const closeUp = useCallback(() => {
    window.clearTimeout(timers.current.close);
    window.clearTimeout(timers.current.gone);
    setClosing(false);
    timers.current.close = window.setTimeout(() => {
      setClosing(true);
      timers.current.gone = window.setTimeout(() => {
        // Whoever ticked with the keyboard goes on from the next one.
        const at = document.activeElement?.closest?.('.pnx-hung');
        if (at && at.hasAttribute('data-gone') && list.current?.contains(at)) {
          const rest = [...list.current.children];
          const i = rest.indexOf(at);
          const next = [...rest.slice(i + 1), ...rest.slice(0, i).reverse()].find((r) => !r.hasAttribute('data-gone'));
          (next?.querySelector('input') ?? undo.current)?.focus({ preventScroll: !next });
        }
        setHeld(new Map());
        setClosing(false);
      }, prefersReducedMotion() ? 0 : CLOSE);
    }, PAUSE);
  }, []);
  useEffect(() => {
    const t = timers.current;
    return () => [t.close, t.gone, t.rest].forEach((x) => window.clearTimeout(x));
  }, []);

  const tick = useCallback((t: Todo, state: Todo['state']) => {
    setSaid(null);
    if (state === 'open') {
      if (!list.current?.contains(document.activeElement) && document.activeElement?.matches(':focus-visible')) goTo.current = t.id;
      setDid((d) => d.filter((x) => x.t.id !== t.id));
      setBack((b) => new Set([...b, t.id]));
      setSaid(t);
      run(t.id, 'up');
    } else {
      setDid((d) => [...d.filter((x) => x.t.id !== t.id), { t, state }]);
      setHeld((h) => new Map([...h, [t.id, { ...t, state }]]));
      if (state === 'done') run(t.id, 'down');
    }
    if (state !== 'open' || mine.current.held.size) closeUp();
    change(t, state, (ok) => {
      if (ok) return;
      // Refused: it comes back up the thread, and the pool says why.
      setDid((d) => d.filter((x) => x.t.id !== t.id));
      setHeld((h) => new Map([...h].filter(([id]) => id !== t.id)));
      setSaid(null);
      if (state === 'done') run(t.id, 'up');
    });
  }, [change, closeUp, run]);

  const [failed, setFailed] = useState<string | null>(null);
  const noTime = useCallback((t: Todo) => {
    setFailed(null);
    stamp.current += 1;
    api.changeTodo(t.id, { due: '' }).then((got) => { stamp.current += 1; setAll(got); }, (e) => { stamp.current += 1; setFailed(errorText(e)); });
  }, [setAll, stamp]);

  useLayoutEffect(() => {
    if (goTo.current === null) return;
    const to = list.current?.querySelector<HTMLElement>(`[data-bead="${goTo.current}"] input`);
    if (!to) return;
    goTo.current = null;
    to.focus();
  }, [rows]);

  useEffect(() => {
    const again = () => {
      if (document.visibilityState === 'visible') void look();
    };
    const every = window.setInterval(again, LOOK_AGAIN);
    window.addEventListener('pnx:todos', again);
    window.addEventListener('pnx:reply-done', again);
    return () => {
      window.clearInterval(every);
      window.removeEventListener('pnx:todos', again);
      window.removeEventListener('pnx:reply-done', again);
    };
  }, [look]);

  /* ── what is drawn ── */
  const beads = useMemo<Bead[]>(() => (rows.length ? rows.map((t) => ({ id: t.id, state: stateOf(t) })) : [{ id: 0, state: 'open' }]), [rows, stateOf]);
  const week = doneThisWeek(now.settled);
  const never = !rows.length && !now.settled.length;
  const finished = !rows.length && !never;
  const amount = useRef(week.n);
  amount.current = week.n;
  const level = finished ? HIGH + 14 : null;
  const height = useCallback(() => {
    // What has landed counts; what is on its way, up or down, is on its way in here too.
    let n = amount.current;
    const t = performance.now();
    if (!prefersReducedMotion()) {
      for (const r of runs.current) {
        const k = Math.max(0, Math.min(1, since(r, t) * 2));
        n += r.way === 'up' ? 1 - k : k - 1;
      }
    }
    return level ?? LOW + (HIGH - LOW) * fullness(n);
  }, [level]);
  const poolTop = useCallback(() => (pool.current ? pool.current.getBoundingClientRect().top + height() : null), [height]);
  const paint = useCallback<Paint>((pen, w, h) => {
    const box = pool.current;
    const rail = box?.parentElement?.querySelector('.pnx-hang-rail')?.getBoundingClientRect();
    const at = box?.getBoundingClientRect();
    const t = performance.now();
    const stir = prefersReducedMotion() ? [] : runs.current.map((r) => since(r, t)).filter((s) => s > 0 && s < 1.6);
    drawPool(pen, { w, h, x: rail && at ? rail.left + rail.width / 2 - at.left : 32, level: height(), thread: true, stir }, { colour: liquidOf(day), shade: way === 'poured' });
  }, [height, day, way, week.n, finished]); // eslint-disable-line react-hooks/exhaustive-deps -- drawn again when what it holds is another amount

  const last = did[did.length - 1];
  const side = useMemo(() => sideOf(rows.map((t) => t.text)), [rows]);
  const wrong = refused ? saidOf(refused) : failed;
  const count = weekSaid(week);
  // Until its row has closed up a thing is in its place on the thread, and not below as well.
  const below = useMemo(() => (held.size ? { ...now, settled: now.settled.filter((t) => !held.has(t.id)) } : now), [now, held]);

  return (
    <>
      <div className="pnx-hang" dir={side} data-way={way ?? undefined}>
        <Rail beads={beads} runs={runs} moving={moving} poolTop={poolTop} />
        <ul ref={list} aria-label="To do">
          {rows.map((t, i) => (
            <Row key={t.id} at={t.due ? minute : 0} t={t} state={stateOf(t)} first={i === 0} back={back.has(t.id)} closing={closing && !open.has(t.id)} tick={tick} openChat={onOpenChat} noTime={noTime} />
          ))}
        </ul>
        {never && (
          <div className="pnx-hung pnx-hung-none" data-first role="status">
            <span className="pnx-hung-bead" data-bead={0} />
            <div>
              <p className="pnx-hung-words">Nothing to do</p>
              <p className="pnx-hung-more">Add something above, or say it in a chat: “Put calling the bank on my to-do list.”</p>
            </div>
          </div>
        )}
        <div ref={pool} className="pnx-pool" data-full={finished || undefined}>
          <Painted paint={paint} live={moving} depth={18} />
          <div className="pnx-pool-words" dir="ltr">
            <div>
              {finished && <><p className="pnx-pool-title">All done</p><p className="pnx-pool-line">Nothing is left on your list.</p></>}
              <p className="pnx-pool-said" role="alert">{wrong}</p>
              {!wrong && last && <p className="pnx-pool-said"><span>{last.state === 'done' ? 'Done: ' : 'Not needed: '}</span><bdi>{last.t.text}</bdi></p>}
              {!wrong && !last && said && <p className="pnx-pool-said"><span>Back on your list: </span><bdi>{said.text}</bdi></p>}
              {count ? <p className="pnx-pool-count">{count}</p> : !wrong && !last && !said && !finished && <p className="pnx-pool-count">What you finish goes in here.</p>}
            </div>
            {last && (
              <button ref={undo} type="button" className="pnx-pool-undo" aria-label={`Undo: put back ${last.t.text}`} onClick={() => tick(last.t, 'open')}>
                <PnxUndo16 aria-hidden="true" />Undo
              </button>
            )}
          </div>
        </div>
      </div>
      {/* Read out as it happens. What stands in the pool is about the last one there is to undo. */}
      <p className="pnx-hung-aloud" role="status">{wrong ? '' : said ? `Back on your list: ${said.text}` : last ? `${last.state === 'done' ? 'Done' : 'Not needed'}: ${last.t.text}. ${left ? `${left} left.` : 'Nothing is left.'}` : ''}</p>
      {settled(below, (t) => tick(t, 'open'))}
    </>
  );
}
