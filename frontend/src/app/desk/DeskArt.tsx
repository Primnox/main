/* The drawing on a tile: each colour has its own, bent by the thing's own id, so it has a face you
 * learn. Ink on the tile's colour. One line draws itself in, and answers the pointer (ink.tsx);
 * nothing keeps moving. */
import { memo } from 'react';
import { give, inked } from './ink';

function rand(seed: string) {
  let h = [...seed].reduce((a, c) => Math.imul(a ^ c.charCodeAt(0), 16777619) >>> 0, 2166136261);
  return () => {
    h = Math.imul(h ^ (h >>> 15), 2246822519) >>> 0;
    h = Math.imul(h ^ (h >>> 13), 3266489917) >>> 0;
    return ((h ^= h >>> 16) >>> 0) / 4294967296;
  };
}
const n = (v: number) => Math.round(v * 10) / 10;

/** A smooth line through points, left to right. */
const through = (p: [number, number][]) =>
  p.slice(1).reduce((d, [x, y], i) => {
    const [a, b] = p[i];
    return `${d}C${n((a + x) / 2)} ${n(b)} ${n((a + x) / 2)} ${n(y)} ${n(x)} ${n(y)}`;
  }, `M${n(p[0][0])} ${n(p[0][1])}`);

const FAINT = 0.2;

function hills(r: () => number) {
  const w = 14 + r() * 26;
  const rows = [0, 1, 2, 3, 4].map((k) => through([-20, 110, 240, 370, 520].map((x, i) => [x, 210 + k * 46 + Math.sin(i * 1.7 + w) * w * (1 - k * 0.1)])));
  const way: [number, number][] = [[90, 345 - r() * 25], [235, 300 + r() * 25], [430, 192 + r() * 40]];
  return (<>
    {/* The nearer the hill, the further it goes. */}
    {rows.map((d, k) => <path key={d} d={d} strokeWidth="2" opacity={FAINT} {...give({ by: `${-4 * (k + 1)}px 0` })} />)}
    <path className="pnx-draw" pathLength={1} d={through(way)} strokeWidth="8" strokeLinecap="round" />
    {way.map(([x, y], i) => <circle key={x} cx={x} cy={y} r={i === 2 ? 17 : 11} fill="currentColor" stroke="none" {...give({ grow: '1.25', from: `${n(x)}px ${n(y)}px`, after: i * 170 })} />)}
  </>);
}
function orbits(r: () => number) {
  const [x, y] = [360 + r() * 50, 250 + r() * 50];
  const at = r() * 6;
  return (<>
    {[60, 108, 160, 216, 276].map((q) => <circle key={q} cx={x} cy={y} r={q} strokeWidth="2" opacity={FAINT} />)}
    <circle className="pnx-draw" pathLength={1} cx={x} cy={y} r="108" strokeWidth="8" strokeLinecap="round" />
    <circle cx={x} cy={y} r="30" fill="currentColor" stroke="none" />
    {[160, 216].map((q, i) => <circle key={q} cx={n(x + Math.cos(at + i * 2.2) * q)} cy={n(y + Math.sin(at + i * 2.2) * q)} r={15 - i * 3} fill="currentColor" stroke="none" {...give({ turn: `${52 - i * 18}deg`, from: `${n(x)}px ${n(y)}px` })} />)}
  </>);
}
function bars(r: () => number) {
  const h = Array.from({ length: 9 }, (_, i) => 60 + r() * 120 + i * 11);
  return (<>
    {h.map((v, i) => <rect key={i} x={24 + i * 52} y={n(420 - v)} width="36" height={n(v + 20)} rx="9" fill="currentColor" stroke="none" opacity={i === 8 ? 1 : FAINT} {...give({ grow: '1 1.1', from: '0 440px', after: i * 22 })} />)}
    <path className="pnx-draw" pathLength={1} d={through(h.filter((_, i) => i % 2 === 0).map((v, i) => [42 + i * 104, 372 - v]))} strokeWidth="8" strokeLinecap="round" />
  </>);
}
function petals(r: () => number) {
  const turn = r() * 60;
  return (
    <g transform={`translate(${n(370 + r() * 30)} ${n(270 + r() * 30)}) rotate(${n(turn)})`}>
      {/* view-box is the whole drawing's, so the flower's middle is said as this group's own 0 0. */}
      <g {...give({ turn: '22.5deg', from: '0 0' })}>
        {Array.from({ length: 8 }, (_, i) => <ellipse key={i} cx="0" cy="-94" rx="40" ry="92" transform={`rotate(${i * 45})`} strokeWidth="2" opacity={0.34} />)}
      </g>
      <circle className="pnx-draw" pathLength={1} r="94" strokeWidth="8" />
      <circle r="24" fill="currentColor" stroke="none" />
    </g>
  );
}
function tide(r: () => number) {
  const a = 18 + r() * 20;
  const row = (k: number) => through(Array.from({ length: 11 }, (_, i) => [-20 + i * 56, 190 + k * 38 + (i % 2 ? a : -a) * (1 - k * 0.12)]));
  return (<>
    {[0, 2, 3, 4, 5].map((k) => <path key={k} d={row(k)} strokeWidth="2" opacity={0.28} {...give({ by: `${k % 2 ? 15 : -15}px 0`, after: k * 25 })} />)}
    <path className="pnx-draw" pathLength={1} d={row(1)} strokeWidth="8" strokeLinecap="round" />
  </>);
}
function steps(r: () => number) {
  const p: [number, number][] = [[-10, 380]];
  for (let i = 0; i < 6; i += 1) {
    const [x, y] = p[p.length - 1];
    const on = x + 46 + r() * 44;
    p.push([on, y], [on, y - 36 - r() * 22]);
  }
  const d = p.map(([x, y], i) => `${i ? 'L' : 'M'}${n(x)} ${n(y)}`).join('');
  return (<>
    {[46, 92, 138].map((k) => <path key={k} d={d} transform={`translate(0 ${k})`} strokeWidth="2" opacity={FAINT} {...give({ by: `0 ${-k * 0.22}px` })} />)}
    <path className="pnx-draw" pathLength={1} d={d} strokeWidth="8" strokeLinecap="round" strokeLinejoin="round" />
    <circle cx={n(p[p.length - 1][0])} cy={n(p[p.length - 1][1])} r="17" fill="currentColor" stroke="none" {...give({ grow: '1.25', from: `${n(p[p.length - 1][0])}px ${n(p[p.length - 1][1])}px`, after: 340 })} />
  </>);
}
// In the order of the colours (colours.ts): five things on a desk are then never drawn alike. Named
// in this order for the model in tiles.ts (TILE_PATTERNS).
const DRAWN = [hills, orbits, steps, petals, tide, bars];

export const DeskArt = memo(function DeskArt({ seed, drawn, className = 'pnx-tile-art' }: { seed: string; drawn: number; className?: string }) {
  const r = rand(seed);
  const draw = DRAWN[drawn % DRAWN.length];
  return <svg className={className} viewBox="0 0 500 420" preserveAspectRatio="xMidYMax slice" fill="none" stroke="currentColor" aria-hidden="true">{inked(draw(r))}</svg>;
});
