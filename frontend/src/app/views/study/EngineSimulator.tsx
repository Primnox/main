import { useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { mergeClasses } from '@fluentui/react-components';
import { StudyFigure, figureHeight, usePrefersReducedMotion } from '@primnox/ui';
import { api, errorText, type SimulateEngine, type SimulateInputs, type SimulateRun } from '../../../lib/crs';
import { StatusCard } from './StudyCards';
import { Choice, Counts, Goals, SimulateCard, Slider, useReached, useSimulateStyles } from './simulateParts';

/* The lesson's own engine with the learner at the controls. Every change is
 * run by the backend (study/simulate.py) and played back; nothing is saved but
 * the goals reached, and the lesson itself is left alone. */

const FRAME_MS = 900;
const FAST_MS = 320;          // a sort is a hundred steps
const MANY = 24;
const SLIDE_WAIT_MS = 120;

const TITLES: Record<SimulateEngine, string> = {
  avl: 'Grow the tree yourself', sorting: 'Sort your own list', search: 'Search your own list', linear: 'Put things in, take them out',
  graph: 'Change the graph', maths: 'Move the curve', diagram: 'Take a part away',
};

export function EngineSimulator({ lessonId, engine }: { lessonId: string; engine: SimulateEngine }) {
  const s = useSimulateStyles();
  const reduced = usePrefersReducedMotion();
  const [run, setRun] = useState<SimulateRun | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [at, setAt] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [reached, reach] = useReached(lessonId);
  // Only the last change counts: a slider sends several before one is back.
  const asked = useRef(0);

  const send = (inputs: SimulateInputs | null) => {
    const mine = ++asked.current;
    api.simulateLesson(lessonId, inputs)
      .then((next) => {
        if (asked.current !== mine) return;
        setError(null);
        setRun(next);
        const last = next.frames.length - 1;
        setAt(inputs === null || reduced ? Math.max(last, 0) : 0);
        setPlaying(inputs !== null && !reduced && last > 0);
        reach(next.goals.filter((g) => g.done).map((g) => g.id));
      })
      .catch((e) => { if (asked.current === mine) setError(errorText(e, 'That couldn’t be tried just now.')); });
  };
  useEffect(() => {
    send(null);
    return () => { asked.current += 1; };
    // Once for each lesson.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lessonId]);

  const frames = run?.frames ?? [];
  const last = frames.length - 1;
  useEffect(() => {
    if (!playing) return;
    if (at >= last) { setPlaying(false); return; }
    const timer = window.setTimeout(() => setAt((n) => n + 1), frames.length > MANY ? FAST_MS : FRAME_MS);
    return () => window.clearTimeout(timer);
  }, [playing, at, last, frames.length]);
  // One height for the whole run, so the card doesn't jump as it plays.
  const height = useMemo(() => Math.max(0, ...(run?.frames ?? []).map((f) => figureHeight(f.frame))), [run]);

  if (!run) {
    return error
      ? <StatusCard title="Nothing to try out" body={error} action={{ label: 'Try again', run: () => { setError(null); send(null); } }} />
      : <StatusCard busy title="Setting it up" body="It starts from the lesson’s own example." />;
  }
  const now = frames[Math.min(at, last)];
  const change = (more: SimulateInputs) => send({ ...run.inputs, ...more });
  const pick = engine === 'graph' ? (id: string) => change({ start: id.replace(/^v:/, '') })
    : engine === 'diagram' ? (id: string) => {
      const part = id.replace(/^d:/, '');
      const gone = run.inputs.removed ?? [];
      change({ removed: gone.includes(part) ? gone.filter((x) => x !== part) : [...gone, part] });
    } : undefined;
  return (
    <SimulateCard
      title={TITLES[engine]}
      label={`${TITLES[engine]}, a simulation`}
      action={<button type="button" className={s.btn} onClick={() => send(null)}>Start over</button>}
      picture={now ? <StudyFigure frame={now.frame} height={height} label={now.event || 'Before the change'} onPick={pick} /> : null}
    >
      {!now && <p className={s.note} style={{ paddingTop: 16 }}>{engine === 'linear' ? 'It’s empty. Put something in.' : 'The tree is empty. Add a key.'}</p>}
      {frames.length > 1 && (
        <div className={s.row}>
          <button type="button" className={s.btn} disabled={at === 0} onClick={() => { setPlaying(false); setAt(at - 1); }}>Back</button>
          <button type="button" className={s.btn} onClick={() => { if (at >= last) setAt(0); setPlaying(!playing); }}>{playing ? 'Pause' : at >= last ? 'Play again' : 'Play'}</button>
          <button type="button" className={s.btn} disabled={at >= last} onClick={() => { setPlaying(false); setAt(at + 1); }}>Next</button>
          {frames.length > 4 && (
            <input className={mergeClasses(s.range, s.grow)} type="range" min={0} max={last} value={at} aria-label="Step"
              aria-valuetext={`${at} of ${last}`} onChange={(e) => { setPlaying(false); setAt(Number(e.target.value)); }} />
          )}
        </div>
      )}
      {now && <p className={s.event} aria-live={playing ? 'off' : 'polite'}>{now.event}</p>}
      {run.note && <p className={s.note}>{run.note}</p>}
      <Controls run={run} change={change} />
      {error && <p className={s.bad} role="alert">{error}</p>}
      <Counts counts={run.counts} />
      {run.table.length > 0 && <SortTable rows={run.table} />}
      <Goals goals={run.goals} reached={reached} />
    </SimulateCard>
  );
}

/* The same list, every sort: the comparison no single run shows. */
function SortTable({ rows }: { rows: SimulateRun['table'] }) {
  const s = useSimulateStyles();
  const cell = { padding: '3px 0', textAlign: 'right' } as const;
  return (
    <table style={{ borderCollapse: 'collapse', width: '100%', fontSize: 13, fontVariantNumeric: 'tabular-nums' }}>
      <caption className={s.small} style={{ textAlign: 'left', captionSide: 'top', paddingBottom: 4 }}>This list, sorted each way</caption>
      <thead><tr className={s.small}><th style={{ ...cell, textAlign: 'left', fontWeight: 400 }} /><th style={{ ...cell, fontWeight: 400 }}>Comparisons</th><th style={{ ...cell, fontWeight: 400 }}>Moves</th></tr></thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.label} style={{ fontWeight: r.now ? 600 : 400 }} aria-current={r.now ? 'true' : undefined}>
            <th scope="row" style={{ ...cell, textAlign: 'left', fontWeight: 'inherit' }}>{r.label}</th>
            {r.values.map((n, i) => <td key={i} style={cell}>{n}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ── the controls of each engine ──────────────────────────────────────────────
type ControlProps = { run: SimulateRun; change: (more: SimulateInputs) => void };

function Controls(props: ControlProps) {
  switch (props.run.engine) {
    case 'avl': return <Tree {...props} />;
    case 'sorting': return <Sorting {...props} />;
    case 'search': return <Search {...props} />;
    case 'linear': return <Linear {...props} />;
    case 'graph': return <Graph {...props} />;
    case 'maths': return <Curve {...props} />;
    default: return <Diagram {...props} />;
  }
}

const Btn = ({ onClick, main, disabled, children, submit }: { onClick?: () => void; main?: boolean; disabled?: boolean; submit?: boolean; children: ReactNode }) => {
  const s = useSimulateStyles();
  return <button type={submit ? 'submit' : 'button'} className={mergeClasses(s.btn, main && s.main)} disabled={disabled} onClick={onClick}>{children}</button>;
};

function Tree({ run, change }: ControlProps) {
  const s = useSimulateStyles();
  const [key, setKey] = useState('');
  const ops = run.inputs.ops ?? [];
  const n = Number(key);
  const ready = key.trim() !== '' && Number.isInteger(n);
  const add = (op: string) => { if (ready) { change({ ops: [...ops, [op, n]] }); setKey(''); } };
  return (
    <>
      <form className={s.row} onSubmit={(e) => { e.preventDefault(); add('insert'); }}>
        <input className={mergeClasses(s.input, s.short)} inputMode="numeric" value={key} aria-label="A key" placeholder="A key" onChange={(e) => setKey(e.target.value)} />
        <Btn submit main disabled={!ready}>Add it</Btn>
        <Btn disabled={!ready} onClick={() => add('delete')}>Delete it</Btn>
        <Btn disabled={!ops.length} onClick={() => change({ ops: ops.slice(0, -1) })}>Undo</Btn>
        <Btn disabled={!ops.length} onClick={() => change({ ops: [] })}>Empty tree</Btn>
      </form>
      <Choice label="Balancing" value={run.inputs.balanced ? 1 : 0} onChange={(id) => change({ balanced: id === 1 })}
        options={[{ id: 1, label: 'Keeps itself balanced' }, { id: 0, label: 'Never rebalances' }]} />
    </>
  );
}

const listed = (text: string): number[] => text.split(/[\s,;]+/).filter(Boolean).map(Number);

/* A list of numbers as typed; what isn't one is refused before it is sent. */
function NumberList({ value, onSet, children, submit }: { value: number[]; onSet: (list: number[]) => void; children?: ReactNode; submit: string }) {
  const s = useSimulateStyles();
  const [text, setText] = useState(value.join(', '));
  // Shuffled or sorted by a button: the box follows.
  useEffect(() => { setText(value.join(', ')); }, [value]);
  const list = listed(text);
  const bad = list.some((n) => !Number.isFinite(n));
  return (
    <>
      <form className={s.row} onSubmit={(e) => { e.preventDefault(); if (!bad && list.length) onSet(list); }}>
        <input className={mergeClasses(s.input, s.grow)} value={text} aria-label="The list" aria-invalid={bad || undefined} onChange={(e) => setText(e.target.value)} />
        <Btn submit main disabled={bad || !list.length}>{submit}</Btn>
        {children}
      </form>
      {bad && <p className={s.bad}>Use numbers with commas between them, like 5, 2, 9.</p>}
    </>
  );
}

const SORTS = [['insertion', 'Insertion'], ['bubble', 'Bubble'], ['selection', 'Selection'], ['merge', 'Merge'], ['quick', 'Quick']] as const;

function Sorting({ run, change }: ControlProps) {
  const list = run.inputs.array ?? [];
  const shuffled = () => {
    const next = [...list];
    for (let i = next.length - 1; i > 0; i -= 1) { const j = Math.floor(Math.random() * (i + 1)); [next[i], next[j]] = [next[j], next[i]]; }
    change({ array: next });
  };
  return (
    <>
      <NumberList value={list} submit="Sort it" onSet={(array) => change({ array })}><Btn onClick={shuffled}>Shuffle</Btn></NumberList>
      <Choice label="Sort with" value={run.inputs.algorithm ?? ''} onChange={(algorithm) => change({ algorithm })} options={SORTS.map(([id, label]) => ({ id: id as string, label }))} />
    </>
  );
}

function Search({ run, change }: ControlProps) {
  const s = useSimulateStyles();
  const list = run.inputs.array ?? [];
  const [target, setTarget] = useState(String(run.inputs.target ?? ''));
  useEffect(() => { setTarget(String(run.inputs.target ?? '')); }, [run.inputs]);
  const ready = target.trim() !== '' && Number.isFinite(Number(target));
  return (
    <>
      <form className={s.row} onSubmit={(e) => { e.preventDefault(); if (ready) change({ target: Number(target) }); }}>
        <span className={s.label}>Look for</span>
        <input className={mergeClasses(s.input, s.short)} inputMode="numeric" value={target} aria-label="Look for" onChange={(e) => setTarget(e.target.value)} />
        <Btn submit main disabled={!ready}>Search</Btn>
      </form>
      {/* Sorted for them, since the search needs it: an unsorted list only says so. */}
      <NumberList value={list} submit="Use this list" onSet={(array) => change({ array: [...array].sort((a, b) => a - b) })} />
    </>
  );
}

function Linear({ run, change }: ControlProps) {
  const s = useSimulateStyles();
  const [text, setText] = useState('');
  const ops = run.inputs.ops ?? [];
  const [put, take, putWord, takeWord] = {
    stack: ['push', 'pop', 'Push', 'Pop'], queue: ['enqueue', 'dequeue', 'Enqueue', 'Dequeue'], both: ['add', 'remove', 'Add to both', 'Take from both'],
  }[run.inputs.kind ?? 'stack'];
  return (
    <form className={s.row} onSubmit={(e) => { e.preventDefault(); if (text.trim()) { change({ ops: [...ops, [put, text.trim()]] }); setText(''); } }}>
      <input className={mergeClasses(s.input, s.short)} value={text} maxLength={10} aria-label="Something to put in" placeholder="A, 7, …" onChange={(e) => setText(e.target.value)} />
      <Btn submit main disabled={!text.trim()}>{putWord}</Btn>
      <Btn onClick={() => change({ ops: [...ops, [take, null]] })}>{takeWord}</Btn>
      <Btn disabled={!ops.length} onClick={() => change({ ops: ops.slice(0, -1) })}>Undo</Btn>
      <Btn disabled={!ops.length} onClick={() => change({ ops: [] })}>Empty it</Btn>
    </form>
  );
}

function Graph({ run, change }: ControlProps) {
  const s = useSimulateStyles();
  const { nodes = [], edges = [], directed, algorithm = 'bfs', start = '' } = run.inputs;
  const [ends, setEnds] = useState<[string, string]>([nodes[0] ?? '', nodes[1] ?? '']);
  const [from, to] = ends;
  const joins = ([a, b]: [string, string]) => (a === from && b === to) || (!directed && a === to && b === from);
  const joined = edges.some(joins);
  const fresh = [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'].map((c) => (nodes.every((n) => n === n.toLowerCase()) ? c.toLowerCase() : c)).find((c) => !nodes.includes(c));
  const select = (which: 0 | 1, label: string) => (
    <select className={s.input} aria-label={label} value={ends[which]} onChange={(e) => setEnds(which ? [from, e.target.value] : [e.target.value, to])}>
      {nodes.map((n) => <option key={n}>{n}</option>)}
    </select>
  );
  return (
    <>
      <div className={s.row}>
        <Choice label="Visit" value={algorithm} onChange={(id) => change({ algorithm: id })} options={[{ id: 'bfs', label: 'Breadth-first' }, { id: 'dfs', label: 'Depth-first' }]} />
        <span className={s.label}>from {start}. Click a node to start there.</span>
      </div>
      <div className={s.row}>
        {select(0, 'From node')}<span className={s.label}>{directed ? 'to' : 'and'}</span>{select(1, 'To node')}
        <Btn main disabled={from === to} onClick={() => change({ edges: joined ? edges.filter((e) => !joins(e)) : [...edges, [from, to]] })}>
          {joined ? 'Take the edge away' : 'Join them'}
        </Btn>
        {fresh && <Btn onClick={() => change({ nodes: [...nodes, fresh] })}>Add node {fresh}</Btn>}
      </div>
    </>
  );
}

function Curve({ run, change }: ControlProps) {
  const s = useSimulateStyles();
  const [text, setText] = useState(run.inputs.expression ?? '');
  const [moved, setMoved] = useState({ stretch: run.inputs.stretch ?? 1, right: run.inputs.right ?? 0, up: run.inputs.up ?? 0 });
  const wait = useRef(0);
  // "Start over" puts them all back.
  useEffect(() => {
    setText(run.inputs.expression ?? '');
    setMoved({ stretch: run.inputs.stretch ?? 1, right: run.inputs.right ?? 0, up: run.inputs.up ?? 0 });
  }, [run.inputs]);
  useEffect(() => () => window.clearTimeout(wait.current), []);
  const slide = (more: Partial<typeof moved>) => {
    const next = { ...moved, ...more };
    setMoved(next);
    window.clearTimeout(wait.current);
    wait.current = window.setTimeout(() => change(next), SLIDE_WAIT_MS);
  };
  return (
    <>
      <form className={s.row} onSubmit={(e) => { e.preventDefault(); if (text.trim()) change({ expression: text, stretch: 1, right: 0, up: 0 }); }}>
        <span className={s.label}>y =</span>
        <input className={mergeClasses(s.input, s.grow)} value={text} maxLength={60} aria-label="The function" onChange={(e) => setText(e.target.value)} />
        <Btn submit main disabled={!text.trim()}>Draw it</Btn>
      </form>
      <div>
        <Slider label="Stretch it upwards" shown={`×${moved.stretch}`} min={-3} max={3} step={0.5} value={moved.stretch} onChange={(stretch) => slide({ stretch })} />
        <Slider label="Move it right" min={-10} max={10} step={0.5} value={moved.right} onChange={(right) => slide({ right })} />
        <Slider label="Move it up" min={-10} max={10} step={0.5} value={moved.up} onChange={(up) => slide({ up })} />
      </div>
    </>
  );
}

function Diagram({ run, change }: ControlProps) {
  const s = useSimulateStyles();
  return (
    <div className={s.row}>
      <Btn disabled={!run.inputs.removed?.length} onClick={() => change({ removed: [] })}>Put everything back</Btn>
      <span className={s.label}>Not sure? Ask about it below.</span>
    </div>
  );
}
