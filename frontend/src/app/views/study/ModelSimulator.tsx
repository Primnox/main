import { useEffect, useMemo, useRef, useState } from 'react';
import type { PointerEvent } from 'react';
import { makeStyles, mergeClasses } from '@fluentui/react-components';
import { STUDY_FONT, STUDY_MONO, studyVar as v, usePrefersReducedMotion } from '@primnox/ui';
import { Choice, Counts, Goals, SimulateCard, Slider, useReached, useSimulateStyles } from './simulateParts';
import { SCENE_H, SCENE_W, num, startOf, type Line, type Model } from './models/models';

/* A science model to play with: its scene, its sliders, what it comes to, and
 * a few things to try to make happen. Everything is worked out as a slider
 * moves; nothing here asks the backend or a model. */

/* A run in the model's own time (forty years, twelve seconds) is played in at
   most this long. */
const LONGEST_S = 9;

export function ModelSimulator({ lessonId, model }: { lessonId: string; model: Model }) {
  const s = useSimulateStyles();
  const reduced = usePrefersReducedMotion();
  const [p, setP] = useState(() => startOf(model));
  const [t, setT] = useState(0);
  const live = !!model.run?.live;
  const [playing, setPlaying] = useState(live && !reduced);
  const [reached, reach] = useReached(lessonId);
  const lasts = model.run?.lasts(p) ?? 0;

  useEffect(() => {
    if (!playing) return;
    const rate = live ? 1 : Math.max(1, lasts / LONGEST_S);
    let last = performance.now();
    let frame = requestAnimationFrame(function step(now) {
      const dt = Math.min((now - last) / 1000, 0.1);   // a window left in the background doesn't jump
      last = now;
      setT((was) => Math.min(was + dt * rate, lasts));
      frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing, lasts, live]);
  const over = !!model.run && !live && t >= lasts;
  useEffect(() => { if (over) setPlaying(false); }, [over]);

  const change = (key: string, value: number) => {
    const next = { ...p, [key]: value };
    setP(next);
    // Another setting is another run, but for one that never stops.
    if (!live) { setT(0); setPlaying(false); }
    reach(model.goals.filter((g) => g.done(next)).map((g) => g.id));
  };
  const play = () => {
    if (reduced) { setT(lasts); return; }
    if (over) setT(0);
    setPlaying(!playing);
  };
  const lines = useMemo(() => model.chart?.lines(p) ?? [], [model, p]);

  return (
    <SimulateCard
      title={model.title}
      label={`${model.title}, a simulation`}
      action={<button type="button" className={s.btn} onClick={() => { setP(startOf(model)); setT(0); setPlaying(live && !reduced); }}>Start over</button>}
      picture={<svg viewBox={`0 0 ${SCENE_W} ${SCENE_H}`} style={{ display: 'block', width: '100%' }} role="img" aria-label={model.readouts(p, t).map((r) => `${r.label}: ${r.value}`).join('. ')}>{model.scene(p, t)}</svg>}
    >
      {model.run && !live && (
        <div className={s.row}>
          <button type="button" className={mergeClasses(s.btn, s.main)} onClick={play}>{playing ? 'Pause' : over ? 'Again' : t > 0 ? 'Go on' : model.run.verb}</button>
          <input className={mergeClasses(s.range, s.grow)} type="range" min={0} max={lasts} step={lasts / 500} value={t} aria-label="Time"
            aria-valuetext={`${num(t)} ${model.run.unit}`} onChange={(e) => { setPlaying(false); setT(Number(e.target.value)); }} />
          <span className={s.value}>{num(t)} {model.run.unit}</span>
        </div>
      )}
      <Counts counts={model.readouts(p, t)} />
      {model.chart && <Chart lines={lines} x={model.chart.x} from0={model.chart.from0} at={t} />}
      <div className={s.params}>
        {model.params.map((q) => ('options' in q
          ? <Choice key={q.key} label={q.label} options={q.options.map((o, i) => ({ id: i, label: o }))} value={p[q.key]} onChange={(n) => change(q.key, n)} />
          : <Slider key={q.key} {...{ label: q.label, unit: q.unit, min: q.min, max: q.max, step: q.step }} value={p[q.key]} onChange={(n) => change(q.key, n)} />))}
      </div>
      <Goals goals={model.goals} reached={reached} />
      <p className={s.small}>{model.assumes}</p>
    </SimulateCard>
  );
}

// ── the chart under a run ────────────────────────────────────────────────────
const W = 488;
const H = 132;
const PAD = { left: 40, right: 8, top: 8, bottom: 22 };
const COLOURS = ['brand', 'series2', 'series3'] as const;

const useChartStyles = makeStyles({
  legend: { display: 'flex', flexWrap: 'wrap', columnGap: '16px', rowGap: '2px', fontSize: '12px', lineHeight: '18px', color: v('text2') },
  key: { display: 'inline-flex', alignItems: 'center', columnGap: '6px' },
  dash: { width: '12px', height: '2px', borderRadius: '1px' },
  strong: { fontWeight: 600, color: v('text') },
  svg: { display: 'block', width: '100%', touchAction: 'none' },
  tick: { fill: v('text3'), fontFamily: STUDY_MONO, fontSize: '10px' },
  axis: { fill: v('text3'), fontFamily: STUDY_FONT, fontSize: '11px' },
});

const valueAt = (line: Line, x: number): number => {
  const i = line.points.findIndex(([px]) => px >= x);
  if (i <= 0) return line.points[i === 0 ? 0 : line.points.length - 1][1];
  const [[x0, y0], [x1, y1]] = [line.points[i - 1], line.points[i]];
  return y0 + ((y1 - y0) * (x - x0)) / (x1 - x0);
};

/* Round numbers up the side, about three gaps' worth: the lines' own highest
   and lowest read as "2.21" and "-15.6". */
export function marks(low: number, high: number): number[] {
  const rough = (high > low ? high - low : 1) / 3;
  const ten = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((k) => k * ten).find((k) => k >= rough * 0.999) ?? 10 * ten;
  const first = Math.floor(low / step + 1e-9);
  const last = Math.max(first + 1, Math.ceil(high / step - 1e-9));
  return Array.from({ length: last - first + 1 }, (_, i) => (first + i) * step);
}

/* Lines over the run. The hairline is where the run is now, or under the
   pointer; the names above it carry the values there, so none has to be aimed at. */
export function Chart({ lines, x: xName, from0, at }: { lines: Line[]; x: string; from0?: boolean; at: number }) {
  const s = useChartStyles();
  const svg = useRef<SVGSVGElement>(null);
  const [over, setOver] = useState<number | null>(null);
  const all = lines.flatMap((l) => l.points);
  const right = Math.max(...all.map(([x]) => x));
  const ys = all.map(([, y]) => y);
  const ticks = marks(from0 ? 0 : Math.min(...ys), Math.max(...ys));
  const [bottom, top] = [ticks[0], ticks[ticks.length - 1]];
  const sx = (x: number) => PAD.left + (x / right) * (W - PAD.left - PAD.right);
  const sy = (y: number) => H - PAD.bottom - ((y - bottom) / (top - bottom)) * (H - PAD.top - PAD.bottom);
  const now = over ?? at;
  const move = (e: PointerEvent) => {
    const box = svg.current?.getBoundingClientRect();
    if (!box?.width) return;
    const x = ((e.clientX - box.left) / box.width) * W;
    setOver(Math.min(right, Math.max(0, ((x - PAD.left) / (W - PAD.left - PAD.right)) * right)));
  };
  return (
    <figure style={{ margin: 0 }}>
      <figcaption className={s.legend}>
        {lines.map((l, i) => (
          <span key={l.name} className={s.key}>
            {lines.length > 1 && <span className={s.dash} style={{ backgroundColor: v(COLOURS[i]) }} aria-hidden="true" />}
            {l.name} <span className={s.strong}>{num(valueAt(l, now))}{l.unit}</span>
          </span>
        ))}
        <span>at {num(now)} {xName}</span>
      </figcaption>
      <svg ref={svg} className={s.svg} viewBox={`0 0 ${W} ${H}`} onPointerMove={move} onPointerLeave={() => setOver(null)}
        role="img" aria-label={`${lines.map((l) => l.name).join(', ')} over ${num(right)} ${xName}`}>
        {ticks.map((y) => (
          <g key={y}>
            <path d={`M${PAD.left},${sy(y)}H${W - PAD.right}`} stroke={v('rule')} strokeWidth={1} />
            <text className={s.tick} x={PAD.left - 6} y={sy(y) + 3} textAnchor="end">{num(y)}</text>
          </g>
        ))}
        <text className={s.tick} x={PAD.left} y={H - 6}>0</text>
        <text className={s.axis} x={W - PAD.right} y={H - 6} textAnchor="end">{num(right)} {xName}</text>
        <path d={`M${sx(now)},${PAD.top}V${H - PAD.bottom}`} stroke={v('nodeLine')} strokeWidth={1} />
        {lines.map((l, i) => (
          <g key={l.name}>
            <path d={l.points.map(([x, y], k) => `${k ? 'L' : 'M'}${sx(x).toFixed(1)},${sy(y).toFixed(1)}`).join('')}
              fill="none" stroke={v(COLOURS[i])} strokeWidth={2} strokeLinejoin="round" />
            <circle cx={sx(now)} cy={sy(valueAt(l, now))} r={4} fill={v(COLOURS[i])} stroke={v('card')} strokeWidth={2} />
          </g>
        ))}
      </svg>
    </figure>
  );
}
