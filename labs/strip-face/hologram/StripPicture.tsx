/* The strip as a still drawing: where the real one would be wasted (the Settings card). */
const THREADS = (() => {
  const at = (u: number, v: number) => {
    const a = u / 2 + 0.7;
    const r = 1 + 0.4 * v * Math.cos(a);
    const x = r * Math.cos(u);
    const y = 0.4 * v * Math.sin(a);
    const z = r * Math.sin(u);
    return `${(32 + x * 21).toFixed(1)} ${(20 + z * 8.5 - y * 19).toFixed(1)}`;
  };
  const loop = (v: number, turns: number) => Array.from({ length: 97 }, (_, i) => `${i ? 'L' : 'M'}${at((i / 96) * Math.PI * 2 * turns, v)}`).join('');
  return { edge: loop(1, 2), lanes: [0, 0.35, 0.7].map((v) => loop(v, v ? 2 : 1)) };
})();

export const StripPicture = () => (
  <svg width="64" height="40" viewBox="0 0 64 40" fill="none" stroke="currentColor" strokeLinejoin="round">
    {THREADS.lanes.map((d) => <path key={d.slice(0, 12)} d={d} strokeWidth="0.6" opacity="0.45" />)}
    <path d={THREADS.edge} strokeWidth="1.1" />
  </svg>
);
