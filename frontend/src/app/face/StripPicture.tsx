/* The strip as a still drawing: where the real one would be wasted (the Settings card).
 * Short pieces, far ones first, each as light as it would be under a lamp above. */
const PIECES = (() => {
  const at = (u: number, v: number): [number, number, number] => {
    const a = u / 2 + 0.75;
    const r = 1 + 0.34 * v * Math.cos(a);
    return [r * Math.cos(u), 0.34 * v * Math.sin(a), r * Math.sin(u)];
  };
  const flat = ([x, y, z]: number[]) => `${(32 + x * 22).toFixed(1)},${(20 + z * 8.5 - y * 20).toFixed(1)}`;
  const n = 72;
  return Array.from({ length: n }, (_, i) => {
    const u = (i / n) * Math.PI * 2;
    const w = ((i + 1.15) / n) * Math.PI * 2;
    const facing = Math.abs(Math.cos(u / 2 + 0.75));
    const lamp = Math.pow(Math.max(0, Math.cos(u * 1.5 - 2.4)), 6);
    return { z: Math.sin(u), d: [at(u, -1), at(w, -1), at(w, 1), at(u, 1)].map(flat).join(' '), light: Math.round(22 + facing * 30 + lamp * 46) };
  }).sort((a, b) => a.z - b.z);
})();

export const StripPicture = () => (
  <svg width="64" height="40" viewBox="0 0 64 40">
    {PIECES.map((p) => <polygon key={p.d} points={p.d} fill={`color-mix(in srgb, var(--pnx-light, #c2c4ef) ${Math.min(100, p.light)}%, #14141c)`} />)}
  </svg>
);
