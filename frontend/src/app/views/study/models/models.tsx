/* What a science or economics lesson can be tried out on. Each model is worked
 * out here, exactly or by small steps (Runge-Kutta), from the settings on its
 * sliders: no model writes any of it, so what it shows is right as far as its
 * own assumptions go, and those are printed under it.
 *
 * A lesson gets the one its topic names. The phrases are narrow on purpose:
 * "a wave of immigration" must not get two sine waves.
 */
import type { ReactNode } from 'react';
import { STUDY_FONT, studyVar as v } from '@primnox/ui';

export type Values = Record<string, number>;
export type Param =
  | { key: string; label: string; unit?: string; min: number; max: number; step: number; start: number }
  | { key: string; label: string; options: string[]; start: number };
export type Line = { name: string; unit?: string; points: [number, number][] };

export interface Model {
  id: string;
  title: string;
  match: RegExp;
  params: Param[];
  /* How long a run lasts, in the model's own time, and what starting it is called. Without it, it stands still. */
  run?: { lasts: (p: Values) => number; unit: string; verb: string; /* always moving, with no start or end */ live?: boolean };
  scene: (p: Values, t: number) => ReactNode;
  readouts: (p: Values, t: number) => { label: string; value: string }[];
  chart?: { x: string; lines: (p: Values) => Line[]; /* starts the axis there, so a change of size shows */ from0?: boolean };
  goals: { id: string; text: string; done: (p: Values) => boolean }[];
  assumes: string;
}

export const SCENE_W = 520;
export const SCENE_H = 220;
const FLOOR = SCENE_H - 26;
const EARTH = 9.8;

// ── small helpers ────────────────────────────────────────────────────────────
export const num = (n: number, digits = 3): string => {
  if (!Number.isFinite(n)) return '–';
  if (n === 0) return '0';
  const places = Math.max(0, Math.min(3, digits - 1 - Math.floor(Math.log10(Math.abs(n)))));
  return Number(n.toFixed(places)).toLocaleString('en-US', { maximumFractionDigits: places });
};
const near = (a: number, b: number, by: number) => Math.abs(a - b) <= by + 1e-9;
const rad = (deg: number) => (deg * Math.PI) / 180;
const every = (n: number, to: number): number[] => Array.from({ length: n + 1 }, (_, i) => (i / n) * to);
/* The next round number up: a scale that jumps in steps the eye can compare, not one that fits every setting snugly. */
const roundUp = (n: number, steps: number[]) => steps.find((s) => s >= n) ?? steps[steps.length - 1];
/* The same numbers each time, so a drawing doesn't reshuffle while a slider moves. */
const spread = (i: number, salt: number) => { const x = Math.sin(i * 127.1 + salt * 311.7) * 43758.5453; return x - Math.floor(x); };

const ink = { stroke: v('text2'), strokeWidth: 2, fill: 'none' } as const;
const faint = { stroke: v('nodeLine'), strokeWidth: 1.5, fill: 'none' } as const;
const hot = { stroke: v('brand'), strokeWidth: 2.5, fill: 'none' } as const;
const Label = ({ x, y, children, anchor = 'middle' }: { x: number; y: number; children: ReactNode; anchor?: 'start' | 'middle' | 'end' }) => (
  <text x={x} y={y} textAnchor={anchor} fill={v('text2')} fontSize={12} fontFamily={STUDY_FONT}>{children}</text>
);
const path = (points: [number, number][]) => points.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join('');

/* One solution for each setting: a slider's move asks for it, then every frame of the run. */
function kept<T>(make: (p: Values) => T): (p: Values) => T {
  let key = '';
  let last: T;
  return (p) => {
    const k = JSON.stringify(p);
    if (k !== key) { last = make(p); key = k; }
    return last;
  };
}

/* dy/dt = f(y) from y0, by fourth-order Runge-Kutta. */
export function solve(f: (y: number[]) => number[], y0: number[], dt: number, steps: number): number[][] {
  const out = [y0];
  const step = (y: number[], k: number[], h: number) => y.map((a, i) => a + k[i] * h);
  for (let n = 0; n < steps; n += 1) {
    const y = out[n];
    const a = f(y); const b = f(step(y, a, dt / 2)); const c = f(step(y, b, dt / 2)); const d = f(step(y, c, dt));
    out.push(y.map((u, i) => u + (dt / 6) * (a[i] + 2 * b[i] + 2 * c[i] + d[i])));
  }
  return out;
}

const gravity: Param = { key: 'g', label: 'Gravity', unit: 'm/s²', min: 1.6, max: 25, step: 0.1, start: EARTH };

// ── motion ───────────────────────────────────────────────────────────────────
export const flight = (p: Values) => {
  const vx = p.speed * Math.cos(rad(p.angle));
  const vy = p.speed * Math.sin(rad(p.angle));
  return { vx, vy, time: (2 * vy) / p.g, range: (2 * vx * vy) / p.g, top: (vy * vy) / (2 * p.g) };
};

const projectile: Model = {
  id: 'projectile',
  title: 'Throw something',
  match: /projectile|free[- ]?fall|parabolic motion/i,
  params: [
    { key: 'speed', label: 'Speed', unit: 'm/s', min: 5, max: 40, step: 0.5, start: 15 },
    { key: 'angle', label: 'Angle', unit: '°', min: 5, max: 85, step: 1, start: 35 },
    gravity,
  ],
  run: { lasts: (p) => flight(p).time, unit: 's', verb: 'Throw' },
  scene: (p, t) => {
    const f = flight(p);
    const wide = roundUp(Math.max(f.range * 1.08, f.top * 2.8), [30, 60, 120, 240, 480, 1100]);
    const k = (SCENE_W - 50) / wide;
    const at = (s: number): [number, number] => [24 + f.vx * s * k, FLOOR - (f.vy * s - (p.g * s * s) / 2) * k];
    const [x, y] = at(t);
    return (
      <>
        <path d={`M0,${FLOOR}H${SCENE_W}`} {...faint} />
        {[0, 1, 2, 3].map((i) => <g key={i}><path d={`M${24 + (i / 3) * wide * k},${FLOOR}v5`} {...faint} /><Label x={24 + (i / 3) * wide * k} y={FLOOR + 19}>{num((i / 3) * wide)} m</Label></g>)}
        <path d={path(every(60, f.time).map(at))} {...faint} strokeDasharray="4 5" />
        <path d={path(every(60, t).map(at))} {...hot} />
        <circle cx={x} cy={y} r={7} fill={v('brand')} />
      </>
    );
  },
  readouts: (p, t) => {
    const f = flight(p);
    return [{ label: 'Lands', value: `${num(f.range)} m away` }, { label: 'Highest', value: `${num(f.top)} m` },
      { label: 'In the air', value: `${num(f.time)} s` }, { label: 'Speed now', value: `${num(Math.hypot(f.vx, f.vy - p.g * t))} m/s` }];
  },
  goals: [
    { id: 'forty', text: 'Land it 40 m away, give or take one.', done: (p) => near(flight(p).range, 40, 1) },
    { id: 'twice', text: 'Land it 40 m away again, with a throw steeper than 50°.', done: (p) => near(flight(p).range, 40, 1) && p.angle > 50 },
    { id: 'moon', text: 'Throw it at 15 m/s so that it goes over 100 m.', done: (p) => p.speed === 15 && flight(p).range > 100 },
  ],
  assumes: 'No air resistance, thrown and landing at the same height.',
};

/* A pendulum's exact period: the small-swing one over the arithmetic-geometric mean of 1 and cos(θ/2). */
export const period = (p: Values) => {
  let a = 1;
  let b = Math.cos(rad(p.angle) / 2);
  for (let i = 0; i < 6; i += 1) [a, b] = [(a + b) / 2, Math.sqrt(a * b)];
  return (2 * Math.PI * Math.sqrt(p.length / p.g)) / a;
};
const SWING_S = 12;
const SWING_DT = 0.005;
const swing = kept((p) => solve(([th, w]) => [w, -(p.g / p.length) * Math.sin(th)], [rad(p.angle), 0], SWING_DT, SWING_S / SWING_DT));
export const angleAt = (p: Values, t: number) => swing(p)[Math.min(Math.round(t / SWING_DT), SWING_S / SWING_DT)][0];

const pendulum: Model = {
  id: 'pendulum',
  title: 'Swing a pendulum',
  match: /pendulum/i,
  params: [
    { key: 'length', label: 'Length', unit: 'm', min: 0.2, max: 4, step: 0.05, start: 1.5 },
    { key: 'angle', label: 'Pulled back', unit: '°', min: 5, max: 80, step: 1, start: 20 },
    gravity,
  ],
  run: { lasts: () => SWING_S, unit: 's', verb: 'Let go' },
  scene: (p, t) => {
    const th = angleAt(p, t);
    const len = 40 + (p.length / 4) * 140;
    const x = SCENE_W / 2 + len * Math.sin(th);
    const y = 12 + len * Math.cos(th);
    return (
      <>
        <path d={`M${SCENE_W / 2 - 40},12h80`} {...ink} />
        <path d={`M${SCENE_W / 2},12v${len}`} {...faint} strokeDasharray="4 5" />
        <path d={`M${SCENE_W / 2},12L${x},${y}`} {...ink} />
        <circle cx={x} cy={y} r={11} fill={v('brand')} />
      </>
    );
  },
  readouts: (p) => [{ label: 'There and back', value: `${num(period(p))} s` },
    { label: 'By the small-swing rule', value: `${num(2 * Math.PI * Math.sqrt(p.length / p.g))} s` }],
  chart: { x: 'seconds', lines: (p) => [{ name: 'Angle', unit: '°', points: every(240, SWING_S).map((t) => [t, (angleAt(p, t) * 180) / Math.PI]) }] },
  goals: [
    { id: 'two', text: 'Make it take 2 seconds there and back, on Earth.', done: (p) => near(period(p), 2, 0.03) && near(p.g, EARTH, 0.05) },
    { id: 'rule', text: 'Pull it back far enough that the small-swing rule is off by 5% or more.', done: (p) => period(p) / (2 * Math.PI * Math.sqrt(p.length / p.g)) >= 1.05 },
    { id: 'slow', text: 'Get over 5 seconds without making it longer than 1.5 m.', done: (p) => period(p) > 5 && p.length <= 1.5 },
  ],
  assumes: 'No friction or air resistance, and a string with no weight.',
};

export const bounce = (p: Values) => {
  const w0 = Math.sqrt(p.k / p.m);
  const zeta = p.c / (2 * Math.sqrt(p.k * p.m));
  const wd = w0 * Math.sqrt(Math.abs(1 - zeta * zeta));
  return { w0, zeta, wd, takes: zeta < 1 ? (2 * Math.PI) / wd : Infinity };
};
/* Where it is, as a share of the first stretch: 1 at the start, 0 at rest. */
export const stretchAt = (p: Values, t: number) => {
  const { w0, zeta, wd } = bounce(p);
  const fade = Math.exp(-zeta * w0 * t);
  if (Math.abs(1 - zeta) < 1e-6) return fade * (1 + w0 * t);
  return zeta < 1 ? fade * (Math.cos(wd * t) + ((zeta * w0) / wd) * Math.sin(wd * t))
    : fade * (Math.cosh(wd * t) + ((zeta * w0) / wd) * Math.sinh(wd * t));
};
const BOUNCE_S = 8;

const spring: Model = {
  id: 'spring',
  title: 'Bounce a spring',
  match: /hooke|mass[- ]spring|spring constant|(damped|harmonic) (oscillat|motion)|\bdamping\b/i,
  params: [
    { key: 'm', label: 'Mass', unit: 'kg', min: 0.2, max: 5, step: 0.1, start: 2 },
    { key: 'k', label: 'Stiffness', unit: 'N/m', min: 2, max: 100, step: 1, start: 20 },
    { key: 'c', label: 'Friction', unit: 'N·s/m', min: 0, max: 40, step: 0.5, start: 1 },
  ],
  run: { lasts: () => BOUNCE_S, unit: 's', verb: 'Let go' },
  scene: (p, t) => {
    const x = 270 + 110 * stretchAt(p, t);
    const coils = 14;
    const zig = every(coils, x - 40).map((d, i): [number, number] => [40 + d, 110 + (i === 0 || i === coils ? 0 : i % 2 ? -13 : 13)]);
    const size = 34 + p.m * 6;
    return (
      <>
        <path d="M40,50V170" {...ink} />
        <path d={`M40,170H${SCENE_W - 20}`} {...faint} />
        <path d="M270,60V176" {...faint} strokeDasharray="4 5" />
        <Label x={270} y={194}>at rest</Label>
        <path d={path(zig)} {...ink} />
        <rect x={x} y={110 - size / 2} width={size} height={size} rx={6} fill={v('brandSoft')} stroke={v('brand')} strokeWidth={2} />
      </>
    );
  },
  readouts: (p) => {
    const b = bounce(p);
    return [{ label: 'There and back', value: b.zeta < 1 ? `${num(b.takes)} s` : 'never swings back' },
      { label: 'Damping ratio', value: num(b.zeta) }];
  },
  chart: { x: 'seconds', lines: (p) => [{ name: 'Stretched', unit: ' cm', points: every(320, BOUNCE_S).map((t) => [t, 20 * stretchAt(p, t)]) }] },
  goals: [
    { id: 'second', text: 'Make it bounce once a second.', done: (p) => near(bounce(p).takes, 1, 0.03) },
    { id: 'mass', text: 'Get back to a slow bounce, over 2 seconds, by changing only the mass and the stiffness.', done: (p) => p.c === 1 && bounce(p).takes > 2 && bounce(p).takes < Infinity },
    { id: 'critical', text: 'Add just enough friction that it comes to rest without swinging past.', done: (p) => bounce(p).zeta >= 1 && bounce(p).zeta <= 1.1 },
  ],
  assumes: 'A light spring that is never stretched too far, and friction that grows with speed.',
};

// ── waves and light ──────────────────────────────────────────────────────────
const waveAt = (p: Values, which: 1 | 2, t: number) => p[`a${which}`] * Math.sin(2 * Math.PI * p[`f${which}`] * t + (which === 2 ? rad(p.phase) : 0));

const waves: Model = {
  id: 'waves',
  title: 'Add two waves',
  match: /superposition of waves|wave (interference|superposition)|interference of (waves|sound|light)|(constructive|destructive) interference|sound waves?|noise cancell?ing|beat frequenc/i,
  params: [
    { key: 'f1', label: 'First wave', unit: 'Hz', min: 1, max: 10, step: 0.5, start: 3 },
    { key: 'f2', label: 'Second wave', unit: 'Hz', min: 1, max: 10, step: 0.5, start: 5 },
    { key: 'a1', label: 'First height', min: 0.1, max: 1, step: 0.1, start: 0.6 },
    { key: 'a2', label: 'Second height', min: 0.1, max: 1, step: 0.1, start: 0.4 },
    { key: 'phase', label: 'Second starts', unit: '° later', min: 0, max: 360, step: 5, start: 0 },
  ],
  scene: (p) => {
    const draw = (mid: number, k: number, y: (t: number) => number) => path(every(400, 2).map((t) => [90 + (t / 2) * (SCENE_W - 100), mid - y(t) * k]));
    return (
      <>
        {[34, 88].map((y, i) => <Label key={y} x={12} y={y + 4} anchor="start">{i ? 'Second' : 'First'}</Label>)}
        <Label x={12} y={166} anchor="start">Together</Label>
        <path d={`M90,34H${SCENE_W - 10}M90,88H${SCENE_W - 10}M90,162H${SCENE_W - 10}`} {...faint} strokeWidth={1} />
        <path d={draw(34, 24, (t) => waveAt(p, 1, t))} {...ink} />
        <path d={draw(88, 24, (t) => waveAt(p, 2, t))} {...ink} />
        <path d={draw(162, 24, (t) => waveAt(p, 1, t) + waveAt(p, 2, t))} {...hot} />
      </>
    );
  },
  readouts: (p) => {
    const same = p.f1 === p.f2;
    const height = same ? Math.sqrt(Math.max(0, p.a1 ** 2 + p.a2 ** 2 + 2 * p.a1 * p.a2 * Math.cos(rad(p.phase)))) : p.a1 + p.a2;
    return [{ label: same ? 'Height together' : 'Tallest together', value: num(height) },
      ...(same ? [] : [{ label: 'Swells and fades', value: `${num(Math.abs(p.f1 - p.f2))} times a second` }])];
  },
  goals: [
    { id: 'cancel', text: 'Make them cancel out completely, as noise-cancelling headphones do.', done: (p) => p.f1 === p.f2 && p.a1 === p.a2 && p.phase === 180 },
    { id: 'double', text: 'Make the sum exactly twice as tall as either one.', done: (p) => p.f1 === p.f2 && p.a1 === p.a2 && p.phase % 360 === 0 },
    { id: 'beats', text: 'Make the sum swell and fade once a second or slower.', done: (p) => p.f1 !== p.f2 && Math.abs(p.f1 - p.f2) <= 1 },
  ],
  assumes: 'Two seconds of two pure waves meeting at one place. Heights simply add.',
};

export const bent = (p: Values): number | null => {
  const s = (p.n1 / p.n2) * Math.sin(rad(p.angle));
  return s > 1 ? null : (Math.asin(s) * 180) / Math.PI;
};

const refraction: Model = {
  id: 'refraction',
  title: 'Bend a ray of light',
  match: /refract|snell|total internal reflection|critical angle|fib(re|er)[- ]optic/i,
  params: [
    { key: 'angle', label: 'Ray comes in at', unit: '°', min: 0, max: 89, step: 1, start: 35 },
    { key: 'n1', label: 'Above (index)', min: 1, max: 2.5, step: 0.01, start: 1 },
    { key: 'n2', label: 'Below (index)', min: 1, max: 2.5, step: 0.01, start: 1.33 },
  ],
  scene: (p) => {
    const cx = SCENE_W / 2;
    const cy = SCENE_H / 2;
    const ray = (deg: number, down: boolean, back = false): string => {
      const r = 104;
      return `M${cx},${cy}L${cx + (back ? -1 : 1) * r * Math.sin(rad(deg))},${cy + (down ? 1 : -1) * r * Math.cos(rad(deg))}`;
    };
    const out = bent(p);
    return (
      <>
        <rect x={0} y={cy} width={SCENE_W} height={cy} fill={v('brandSoft')} opacity={Math.min(1, (p.n2 - 1) / 1.5 + 0.12)} />
        <rect x={0} y={0} width={SCENE_W} height={cy} fill={v('brandSoft')} opacity={(p.n1 - 1) / 1.5} />
        <path d={`M0,${cy}H${SCENE_W}`} {...ink} />
        <path d={`M${cx},6V${SCENE_H - 6}`} {...faint} strokeDasharray="4 5" />
        <path d={ray(p.angle, false, true)} {...hot} />
        <path d={ray(p.angle, false)} {...hot} strokeWidth={out === null ? 2.5 : 1} opacity={out === null ? 1 : 0.6} />
        {out !== null && <path d={ray(out, true)} {...hot} />}
        <Label x={14} y={22} anchor="start">above</Label>
        <Label x={14} y={SCENE_H - 12} anchor="start">below</Label>
      </>
    );
  },
  readouts: (p) => {
    const out = bent(p);
    return [{ label: 'Goes on at', value: out === null ? 'nothing gets through' : `${num(out)}°` },
      ...(p.n1 > p.n2 ? [{ label: 'All of it bounces back past', value: `${num((Math.asin(p.n2 / p.n1) * 180) / Math.PI)}°` }] : [])];
  },
  goals: [
    { id: 'trap', text: 'Trap the light: make all of it bounce back.', done: (p) => bent(p) === null },
    { id: 'straight', text: 'Send a slanted ray straight through without bending it.', done: (p) => p.angle >= 10 && p.n1 === p.n2 },
    { id: 'water', text: 'Bring it in at 60° or more and still have it go on at 30° or less.', done: (p) => p.angle >= 60 && (bent(p) ?? 90) <= 30 },
  ],
  assumes: 'One colour of light and a flat surface. Air is 1.00, water 1.33, glass about 1.5, diamond 2.42.',
};

// ── electricity and gases ────────────────────────────────────────────────────
export const circuitOf = (p: Values) => {
  const series = p.wiring === 0;
  const r = series ? p.r1 + p.r2 : (p.r1 * p.r2) / (p.r1 + p.r2);
  const i = p.volts / r;
  return { series, r, i, v1: series ? i * p.r1 : p.volts, v2: series ? i * p.r2 : p.volts };
};

const circuit: Model = {
  id: 'circuit',
  title: 'Wire two resistors',
  match: /ohm.?s law|electric(al)? circuits?|series and parallel|parallel circuits?|series circuits?|resistors?|voltage divider|kirchhoff/i,
  params: [
    { key: 'volts', label: 'Battery', unit: 'V', min: 1, max: 24, step: 0.5, start: 9 },
    { key: 'r1', label: 'First resistor', unit: 'Ω', min: 1, max: 100, step: 1, start: 20 },
    { key: 'r2', label: 'Second resistor', unit: 'Ω', min: 1, max: 100, step: 1, start: 10 },
    { key: 'wiring', label: 'Wired', options: ['One after the other', 'Side by side'], start: 0 },
  ],
  scene: (p) => {
    const c = circuitOf(p);
    const box = (x: number, y: number, ohms: number, volts: number) => (
      <g key={`${x}`}>
        <rect x={x} y={y - 15} width={86} height={30} rx={6} fill={v('raised')} stroke={v('text2')} strokeWidth={2} />
        <text x={x + 43} y={y + 4} textAnchor="middle" fill={v('text')} fontSize={13} fontWeight={600} fontFamily={STUDY_FONT}>{num(ohms)} Ω</text>
        <Label x={x + 43} y={y + 31}>{`${num(volts)} V, ${num(volts / ohms)} A`}</Label>
      </g>
    );
    return (
      <>
        <path d={c.series ? 'M70,95V40H460V180H70V125' : 'M70,95V40H460V180H70V125M300,40V180'} {...ink} />
        <path d="M50,95H90" {...ink} strokeWidth={3} /><path d="M60,125H80" {...ink} strokeWidth={5} />
        <Label x={42} y={115} anchor="end">{`${num(p.volts)} V`}</Label>
        {c.series ? [box(150, 40, p.r1, c.v1), box(300, 40, p.r2, c.v2)] : [box(257, 105, p.r1, c.v1), box(417, 105, p.r2, c.v2)]}
        <path d="M108,34l9,6l-9,6z" fill={v('brand')} />
        <text x={112} y={24} textAnchor="middle" fill={v('brandText')} fontSize={13} fontWeight={600} fontFamily={STUDY_FONT}>{num(c.i)} A</text>
      </>
    );
  },
  readouts: (p) => {
    const c = circuitOf(p);
    return [{ label: 'Resistance in all', value: `${num(c.r)} Ω` }, { label: 'Current from the battery', value: `${num(c.i)} A` },
      { label: 'Power', value: `${num(p.volts * c.i)} W` }];
  },
  goals: [
    { id: 'two', text: 'Draw exactly 2 A from the battery.', done: (p) => near(circuitOf(p).i, 2, 0.01) },
    { id: 'share', text: 'One after the other, give the second resistor three quarters of the voltage.', done: (p) => p.wiring === 0 && near(circuitOf(p).v2 / p.volts, 0.75, 0.005) },
    { id: 'less', text: 'Make the two of them together resist less than either one alone.', done: (p) => circuitOf(p).r < Math.min(p.r1, p.r2) },
  ],
  assumes: 'A battery that never sags and wires with no resistance.',
};

export const pressure = (p: Values) => (p.n * 8.314 * p.temp) / p.volume;

const gas: Model = {
  id: 'gas',
  title: 'Squeeze a gas',
  match: /ideal gas|boyle.?s? law|charles.?s? law|gay-lussac|gas laws?|kinetic theory of gas/i,
  params: [
    { key: 'volume', label: 'Volume', unit: 'L', min: 5, max: 50, step: 0.5, start: 24 },
    { key: 'temp', label: 'Temperature', unit: 'K', min: 100, max: 900, step: 10, start: 300 },
    { key: 'n', label: 'Gas', unit: 'mol', min: 0.2, max: 3, step: 0.1, start: 1 },
  ],
  run: { lasts: () => 3600, unit: 's', verb: 'Start', live: true },
  scene: (p, t) => {
    const wide = 60 + (p.volume / 50) * 380;
    const dots = Math.round(p.n * 20);
    // To and fro between the walls, at a speed that goes with the root of the temperature.
    const fro = (from: number, speed: number, room: number) => { const d = (((from * room + speed * t) % (2 * room)) + 2 * room) % (2 * room); return d < room ? d : 2 * room - d; };
    const pace = 46 * Math.sqrt(p.temp / 300);
    return (
      <>
        <path d={`M${SCENE_W - 20},24H30V196H${SCENE_W - 20}`} {...ink} />
        <rect x={30 + wide} y={26} width={12} height={168} fill={v('nodeLine')} />
        <path d={`M${42 + wide},110H${Math.min(SCENE_W - 6, 42 + wide + 60)}`} stroke={v('nodeLine')} strokeWidth={8} />
        {Array.from({ length: dots }, (_, i) => {
          const way = 2 * Math.PI * spread(i, 3);
          return <circle key={i} r={4} fill={v('brand')} cx={35 + fro(spread(i, 1), pace * Math.cos(way), wide - 10)} cy={31 + fro(spread(i, 2), pace * Math.sin(way), 158)} />;
        })}
      </>
    );
  },
  readouts: (p) => [{ label: 'Pressure', value: `${num(pressure(p))} kPa` }, { label: 'Temperature', value: `${num(p.temp - 273.15)} °C` },
    { label: 'Next to the air outside', value: `×${num(pressure(p) / 101.325, 3)}` }],
  goals: [
    { id: 'squeeze', text: 'Double the pressure (to about 208 kPa) without heating it or adding any.', done: (p) => p.temp === 300 && p.n === 1 && near(pressure(p), 207.9, 5) },
    { id: 'heat', text: 'Heat it to 600 K and keep the pressure at about 104 kPa, with the same gas.', done: (p) => p.temp === 600 && p.n === 1 && near(pressure(p), 103.9, 2.5) },
    { id: 'half', text: 'Let half the gas out and keep both the pressure and the temperature.', done: (p) => p.n === 0.5 && p.temp === 300 && near(pressure(p), 103.9, 2.5) },
  ],
  assumes: 'An ideal gas: particles with no size that don’t attract each other. Each dot stands for a twentieth of a mole.',
};

// ── things that grow, spread and fade ────────────────────────────────────────
const DECAY_DAYS = 30;
const lifeOf = (i: number, half: number) => -half * Math.log2(1 - spread(i, 7) * 0.9999);
const leftAt = (p: Values, t: number) => Array.from({ length: 100 }, (_, i) => lifeOf(i, p.half)).filter((life) => life > t).length;

const decay: Model = {
  id: 'decay',
  title: 'Watch 100 atoms decay',
  match: /radioactiv|half[- ]?li(fe|ves)|carbon[- ]?(14|dating)|nuclear decay/i,
  params: [{ key: 'half', label: 'Half-life', unit: 'days', min: 1, max: 30, step: 0.5, start: 8 }],
  run: { lasts: () => DECAY_DAYS, unit: 'days', verb: 'Start' },
  scene: (p, t) => (
    <>
      {Array.from({ length: 100 }, (_, i) => {
        const gone = lifeOf(i, p.half) <= t;
        return <circle key={i} cx={35 + (i % 20) * 23.7} cy={38 + Math.floor(i / 20) * 36} r={8} fill={gone ? 'none' : v('brand')} stroke={gone ? v('nodeLine') : v('brand')} strokeWidth={1.5} />;
      })}
    </>
  ),
  readouts: (p, t) => [{ label: 'Left now', value: `${leftAt(p, t)} of 100` }, { label: 'Expected', value: num(100 * 2 ** (-t / p.half)) },
    { label: 'Half-lives gone by', value: num(t / p.half) }],
  chart: { x: 'days', from0: true, lines: (p) => [
    { name: 'Expected', points: every(120, DECAY_DAYS).map((t) => [t, 100 * 2 ** (-t / p.half)]) },
    { name: 'These 100', points: every(240, DECAY_DAYS).map((t) => [t, leftAt(p, t)]) }] },
  goals: [
    { id: 'quarter', text: 'Have a quarter expected to be left after 10 days.', done: (p) => p.half === 5 },
    { id: 'eighth', text: 'Have an eighth expected to be left at the end, day 30.', done: (p) => p.half === 10 },
    { id: 'slow', text: 'Have at least three quarters expected to be left after 10 days.', done: (p) => 2 ** (-10 / p.half) >= 0.75 },
  ],
  assumes: 'Nobody can say which atom goes next, only how many to expect.',
};

const GROW_DAYS = 40;
const sizeAt = (p: Values, t: number) => {
  const free = p.n0 * Math.exp(p.rate * t);
  return p.room === 1 ? free : (p.limit * free) / (p.limit + free - p.n0);
};

const growth: Model = {
  id: 'growth',
  title: 'Grow a population',
  match: /(exponential|logistic|population|bacterial?) growth|carrying capacity|population (dynamics|ecology)/i,
  params: [
    { key: 'n0', label: 'To begin with', min: 1, max: 100, step: 1, start: 10 },
    { key: 'rate', label: 'Growth a day', min: 0.02, max: 0.6, step: 0.01, start: 0.15 },
    { key: 'limit', label: 'Room for', min: 200, max: 1000, step: 50, start: 500 },
    { key: 'room', label: 'Space and food', options: ['Limited', 'Without end'], start: 0 },
  ],
  run: { lasts: () => GROW_DAYS, unit: 'days', verb: 'Start' },
  scene: (p, t) => {
    const n = sizeAt(p, t);
    const each = n > 1000 ? Math.ceil(n / 500) : 5;
    const dots = Math.min(200, Math.max(1, Math.round(n / each)));
    const cap = p.room === 0 ? Math.round(p.limit / 5) : 0;
    return (
      <>
        {Array.from({ length: Math.max(dots, cap) }, (_, i) => (
          <circle key={i} cx={22 + (i % 40) * 12.2} cy={34 + Math.floor(i / 40) * 26} r={4} fill={i < dots ? v('brand') : 'none'} stroke={i < dots ? v('brand') : v('nodeLine')} />
        ))}
        <Label x={22} y={SCENE_H - 14} anchor="start">{`Each dot is ${num(each)}`}</Label>
      </>
    );
  },
  readouts: (p, t) => [{ label: 'Now', value: num(sizeAt(p, t)) }, { label: 'Doubles at first every', value: `${num(Math.LN2 / p.rate)} days` },
    { label: 'By day 40', value: num(sizeAt(p, GROW_DAYS)) }],
  chart: { x: 'days', from0: true, lines: (p) => [{ name: 'How many', points: every(160, GROW_DAYS).map((t) => [t, sizeAt(p, t)]) }] },
  goals: [
    { id: 'half', text: 'With limited room, have it half full by day 10, give or take a day.', done: (p) => p.room === 0 && near(Math.log(p.limit / p.n0 - 1) / p.rate, 10, 1) },
    { id: 'flat', text: 'With limited room, have it as good as full (99%) before day 20.', done: (p) => p.room === 0 && sizeAt(p, 20) >= 0.99 * p.limit },
    { id: 'million', text: 'Take the limit away and pass a million by day 40.', done: (p) => p.room === 1 && sizeAt(p, GROW_DAYS) > 1e6 },
  ],
  assumes: 'Everyone grows and dies at the same steady rate, and nobody comes or leaves.',
};

const SICK_DAYS = 200;
const SICK_DT = 0.25;
const outbreak = kept((p) => {
  const heal = 1 / p.days;
  const start = 0.001;
  const open = Math.max(0, 1 - p.vaccinated / 100 - start);
  const runs = solve(([s, i]) => [-p.r0 * heal * s * i, p.r0 * heal * s * i - heal * i, heal * i], [open, start, 0], SICK_DT, SICK_DAYS / SICK_DT);
  return { runs, peak: Math.max(...runs.map((y) => y[1])), ever: runs[runs.length - 1][2] + runs[runs.length - 1][1] };
});
export const epidemicOf = (p: Values) => outbreak(p);
const sickAt = (p: Values, t: number) => outbreak(p).runs[Math.min(Math.round(t / SICK_DT), SICK_DAYS / SICK_DT)];

const epidemic: Model = {
  id: 'epidemic',
  title: 'Spread a disease',
  match: /herd immunity|\bSIR model|epidemiology|infectious disease|disease (spread|transmission)|spread of (a )?(disease|infection)s?|how (a |an )?(disease|epidemic|pandemic|virus)(e?s)? spread/i,
  params: [
    { key: 'r0', label: 'Each ill person infects', min: 0.5, max: 8, step: 0.1, start: 2.5 },
    { key: 'days', label: 'Ill for', unit: 'days', min: 2, max: 20, step: 1, start: 7 },
    { key: 'vaccinated', label: 'Vaccinated', unit: '%', min: 0, max: 95, step: 1, start: 0 },
  ],
  run: { lasts: () => SICK_DAYS, unit: 'days', verb: 'Start' },
  scene: (p, t) => {
    const [, ill, done] = sickAt(p, t);
    // The same person stays the same dot: shuffled once, then filled in order.
    const order = Array.from({ length: 200 }, (_, i) => i).sort((a, b) => spread(a, 5) - spread(b, 5));
    const rank = new Map(order.map((who, i) => [who, i / 200]));
    return (
      <>
        {Array.from({ length: 200 }, (_, i) => {
          const r = rank.get(i)!;
          const vaccinated = r >= 1 - p.vaccinated / 100;
          const state = r < done ? 'over' : r < done + ill ? 'ill' : vaccinated ? 'safe' : 'open';
          return <circle key={i} cx={24 + (i % 25) * 19.7} cy={22 + Math.floor(i / 25) * 22} r={6.5}
            fill={state === 'ill' ? v('brand') : state === 'over' ? v('series3') : 'none'}
            stroke={state === 'ill' ? v('brand') : state === 'open' ? v('nodeLine') : v('series3')} strokeWidth={1.5} />;
        })}
        {([['Ill now', 'brand', true], ['Recovered', 'series3', true], ['Vaccinated', 'series3', false]] as const).map(([name, tone, solid], i) => (
          <g key={name}>
            <circle cx={24 + i * 110} cy={SCENE_H - 13.5} r={5} fill={solid ? v(tone) : 'none'} stroke={v(tone)} strokeWidth={1.5} />
            <Label x={36 + i * 110} y={SCENE_H - 10} anchor="start">{name}</Label>
          </g>
        ))}
      </>
    );
  },
  readouts: (p) => [{ label: 'Most ill at once', value: `${num(100 * outbreak(p).peak)}%` }, { label: 'Ever ill', value: `${num(100 * outbreak(p).ever)}%` },
    { label: 'Vaccinated to stop it', value: p.r0 > 1 ? `over ${num(100 * (1 - 1 / p.r0))}%` : 'none needed' }],
  chart: { x: 'days', from0: true, lines: (p) => [
    { name: 'Ill', unit: '%', points: every(200, SICK_DAYS).map((t) => [t, 100 * sickAt(p, t)[1]]) },
    { name: 'Not immune', unit: '%', points: every(200, SICK_DAYS).map((t) => [t, 100 * sickAt(p, t)[0]]) },
    { name: 'Recovered', unit: '%', points: every(200, SICK_DAYS).map((t) => [t, 100 * sickAt(p, t)[2]]) }] },
  goals: [
    { id: 'stop', text: 'When each ill person infects 2 or more, vaccinate just enough to stop it (within 3%).', done: (p) => p.r0 >= 2 && p.vaccinated / 100 > 1 - 1 / p.r0 && p.vaccinated / 100 <= 1 - 1 / p.r0 + 0.03 },
    { id: 'flatten', text: 'Without vaccines, keep fewer than 5% ill at once, though it still spreads.', done: (p) => p.vaccinated === 0 && p.r0 > 1 && outbreak(p).peak < 0.05 },
    { id: 'escape', text: 'Without vaccines, have it die out by itself with over a quarter never ill.', done: (p) => p.vaccinated === 0 && p.r0 > 1.2 && sickAt(p, SICK_DAYS)[1] < 0.001 && sickAt(p, SICK_DAYS)[0] > 0.25 },
  ],
  assumes: 'Everyone meets everyone equally, vaccines always work, and recovering makes you immune.',
};

// ── money ────────────────────────────────────────────────────────────────────
export const marketOf = (p: Values) => {
  const wanted = Math.max(0, p.demand - p.price);
  const offered = Math.max(0, p.price - p.cost);
  return { wanted, offered, at: (p.demand + p.cost) / 2, sold: Math.min(wanted, offered) };
};

const market: Model = {
  id: 'market',
  title: 'Set a price',
  match: /supply and demand|demand and supply|market equilibrium|equilibrium price|price (ceiling|floor)/i,
  params: [
    { key: 'price', label: 'Price', min: 0, max: 120, step: 1, start: 45 },
    { key: 'demand', label: 'Most anyone would pay', min: 60, max: 120, step: 1, start: 100 },
    { key: 'cost', label: 'Cheapest to make', min: 0, max: 50, step: 1, start: 20 },
  ],
  scene: (p) => {
    const m = marketOf(p);
    const x = (q: number) => 60 + (q / 120) * (SCENE_W - 90);
    const y = (price: number) => FLOOR - (price / 120) * (FLOOR - 12);
    return (
      <>
        <path d={`M60,12V${FLOOR}H${SCENE_W - 20}`} {...faint} />
        <Label x={SCENE_W - 20} y={FLOOR + 18} anchor="end">how many →</Label>
        <Label x={52} y={22} anchor="end">price</Label>
        <path d={`M${x(0)},${y(p.demand)}L${x(p.demand)},${y(0)}`} {...ink} stroke={v('series2')} />
        <path d={`M${x(0)},${y(p.cost)}L${x(120 - p.cost)},${y(120)}`} {...ink} stroke={v('series3')} />
        <Label x={x(4) + 14} y={y(p.demand - 4) - 2} anchor="start">wanted</Label>
        <Label x={x(8) + 14} y={y(p.cost + 8) + 8} anchor="start">offered</Label>
        <path d={`M60,${y(p.price)}H${SCENE_W - 20}`} {...hot} strokeDasharray="6 5" strokeWidth={1.5} />
        {[m.wanted, m.offered].map((q, i) => <circle key={i} cx={x(q)} cy={y(p.price)} r={5} fill={v(i ? 'series3' : 'series2')} stroke={v('card')} strokeWidth={2} />)}
      </>
    );
  },
  readouts: (p) => {
    const m = marketOf(p);
    const gap = m.wanted - m.offered;
    return [{ label: 'Wanted', value: num(m.wanted) }, { label: 'Offered', value: num(m.offered) },
      { label: gap > 0 ? 'Short by' : gap < 0 ? 'Left over' : 'Balanced', value: gap ? num(Math.abs(gap)) : 'all sold' }];
  },
  goals: [
    { id: 'clear', text: 'Set the price where everything offered is sold and nobody goes without.', done: (p) => { const m = marketOf(p); return m.wanted > 0 && m.wanted === m.offered; } },
    { id: 'short', text: 'Set a price that leaves 60 or more people without one.', done: (p) => marketOf(p).wanted - marketOf(p).offered >= 60 },
    { id: 'shift', text: 'Make the balancing price 75, without anyone willing to pay more than 100.', done: (p) => p.demand <= 100 && marketOf(p).at === 75 && p.price === 75 },
  ],
  assumes: 'Straight lines, many buyers and sellers, and one price for all.',
};

const YEARS = 40;
const worth = (p: Values, t: number) => p.deposit * (1 + p.rate / 100) ** t;

const interest: Model = {
  id: 'interest',
  title: 'Leave money to grow',
  match: /compound(ing)? interest|time value of money/i,
  params: [
    { key: 'deposit', label: 'Put in', min: 100, max: 5000, step: 100, start: 1000 },
    { key: 'rate', label: 'Interest a year', unit: '%', min: 0.5, max: 15, step: 0.25, start: 5 },
  ],
  run: { lasts: () => YEARS, unit: 'years', verb: 'Start' },
  scene: (p, t) => {
    const rows = [{ name: 'Put in', value: p.deposit, fill: v('nodeLine') },
      { name: 'Interest on that', value: (p.deposit * p.rate * t) / 100, fill: v('series2') },
      { name: 'Interest on interest', value: worth(p, t) - p.deposit - (p.deposit * p.rate * t) / 100, fill: v('brand') }];
    const k = 300 / Math.max(...rows.map((r) => r.value), worth(p, YEARS) - p.deposit);
    return (
      <>
        {rows.map((r, i) => (
          <g key={r.name}>
            <Label x={130} y={56 + i * 54} anchor="end">{r.name}</Label>
            <rect x={140} y={36 + i * 54} width={Math.max(2, r.value * k)} height={32} rx={4} fill={r.fill} />
            <Label x={148 + Math.max(2, r.value * k)} y={56 + i * 54} anchor="start">{num(Math.max(0, r.value), 4)}</Label>
          </g>
        ))}
      </>
    );
  },
  readouts: (p, t) => [{ label: `After ${num(t)} years`, value: num(worth(p, t), 5) }, { label: 'Doubles in', value: `${num(Math.log(2) / Math.log(1 + p.rate / 100))} years` },
    { label: '72 ÷ the rate', value: num(72 / p.rate) }],
  chart: { x: 'years', from0: true, lines: (p) => [
    { name: 'Compound', points: every(120, YEARS).map((t) => [t, worth(p, t)]) },
    { name: 'Simple', points: every(1, YEARS).map((t) => [t, p.deposit * (1 + (p.rate * t) / 100)]) }] },
  goals: [
    { id: 'double', text: 'Have it double in 10 years, give or take three months.', done: (p) => near(Math.log(2) / Math.log(1 + p.rate / 100), 10, 0.25) },
    { id: 'ten', text: 'Turn 1,000 into 10,000 or more within 40 years.', done: (p) => p.deposit === 1000 && worth(p, YEARS) >= 10000 },
    { id: 'over', text: 'Have interest on interest overtake interest on the deposit within 25 years.', done: (p) => worth(p, 25) - p.deposit >= (2 * p.deposit * p.rate * 25) / 100 },
  ],
  assumes: 'The rate never changes, and each year’s growth is spread evenly over it. No tax and no inflation.',
};

export const MODELS: Model[] = [projectile, pendulum, spring, waves, refraction, circuit, gas, decay, growth, epidemic, market, interest];

/* The model a topic names, or null. */
export const modelFor = (...said: (string | null | undefined)[]): Model | null => {
  const text = said.filter(Boolean).join(' · ');
  return MODELS.find((m) => m.match.test(text)) ?? null;
};

export const startOf = (m: Model): Values => Object.fromEntries(m.params.map((q) => [q.key, q.start]));
