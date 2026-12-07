/* Generates the 16-step Fluent brand ramp for each Primnox palette.
 *
 * Each palette is three colours (deep, main, light). They are pinned to the
 * ramp steps the app already treats as those roles: 90, 120 and 150. The other
 * steps are interpolated in OKLCH so lightness changes evenly: 10 is a
 * near-black with the deep colour's hue, 160 is the light colour taken a third
 * of the way to white, and everything between follows a smooth curve through
 * the three pinned colours.
 *
 * Lavender is not generated: its ramp is the one Fluent's Theme Designer made
 * from #8B93E0, and it stays exactly as it was. This script prints it as a
 * check of how close the method gets to the Designer's own output.
 *
 *   node scripts/gen-palette-ramps.mjs
 *
 * Paste the output into packages/ui/src/lib/palettes.ts. */

const PALETTES = {
  dusk: ['#7A4650', '#D9826C', '#F0B49A'],
  mercury: ['#4A4D55', '#A9ACB4', '#E4E2DC'],
  deepsea: ['#145A63', '#3FB8AE', '#A8EDE4'],
  candlelight: ['#7A4A1E', '#E0A85C', '#F6D9A8'],
  rose: ['#7A3B5A', '#E07FAF', '#F5BCD6'],
  forest: ['#2F5E3A', '#6CC183', '#B7E9C2'],
  ocean: ['#1F4C7A', '#5EA2EB', '#B5D7F8'],
  violet: ['#5B3E8F', '#B08AF0', '#DCCBFA'],
  lavender: ['#676CA3', '#8E95E1', '#C2C4EF'],
};
const DESIGNER_LAVENDER = ['#020204', '#16161D', '#222331', '#2D2E42', '#383A54', '#434667', '#4F527B', '#5B5F8F', '#676CA3', '#737AB8', '#8087CE', '#8E95E1', '#A0A4E6', '#B1B4EB', '#C2C4EF', '#D3D3F4'];

// sRGB <-> OKLab, after Björn Ottosson.
const toLin = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const toGam = (c) => (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);
function hexToOklch(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => toLin(parseInt(hex.slice(i, i + 2), 16) / 255));
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const L = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s;
  const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
  const B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
  return [L, Math.hypot(A, B), Math.atan2(B, A)];
}
function oklchToHex([L, C, H]) {
  // Reduce chroma until the colour fits in sRGB, rather than clipping channels.
  for (let c = C; c >= 0; c -= 0.002) {
    const A = c * Math.cos(H), B = c * Math.sin(H);
    const l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3;
    const m = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3;
    const s = (L - 0.0894841775 * A - 1.291485548 * B) ** 3;
    const rgb = [
      4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
      -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
      -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    ];
    if (rgb.every((v) => v >= -1e-4 && v <= 1 + 1e-4)) {
      return '#' + rgb.map((v) => Math.round(toGam(Math.min(1, Math.max(0, v))) * 255).toString(16).padStart(2, '0')).join('').toUpperCase();
    }
  }
  return '#000000';
}

// Monotone cubic (Fritsch–Carlson) through the knots, so lightness never dips back.
function monotone(xs, ys) {
  const n = xs.length, d = [], m = new Array(n);
  for (let i = 0; i < n - 1; i++) d.push((ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]));
  m[0] = d[0]; m[n - 1] = d[n - 2];
  for (let i = 1; i < n - 1; i++) m[i] = d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (d[i] === 0) { m[i] = m[i + 1] = 0; continue; }
    const a = m[i] / d[i], b = m[i + 1] / d[i], h = a * a + b * b;
    if (h > 9) { const t = 3 / Math.sqrt(h); m[i] = t * a * d[i]; m[i + 1] = t * b * d[i]; }
  }
  return (x) => {
    let i = xs.findIndex((v, k) => k < n - 1 && x <= xs[k + 1]);
    if (i < 0) i = n - 2;
    const h = xs[i + 1] - xs[i], t = (x - xs[i]) / h;
    const h00 = 2 * t ** 3 - 3 * t ** 2 + 1, h10 = t ** 3 - 2 * t ** 2 + t, h01 = -2 * t ** 3 + 3 * t ** 2, h11 = t ** 3 - t ** 2;
    return h00 * ys[i] + h10 * h * m[i] + h01 * ys[i + 1] + h11 * h * m[i + 1];
  };
}
const lerp = (a, b, t) => a + (b - a) * t;


/* The shape comes from the Designer's own Lavender ramp: its lightness and
 * chroma at every step, relative to its steps 90, 120 and 150. Each palette
 * keeps that shape and is stretched to land exactly on its own three colours,
 * so a generated ramp has the Designer's proportions: a quick climb out of
 * black, an even middle, and a short reach toward white. */
const TPL = DESIGNER_LAVENDER.map(hexToOklch);
const T = (step) => TPL[step / 10 - 1];
function ramp([deep, main, light]) {
  const A = { 90: hexToOklch(deep), 120: hexToOklch(main), 150: hexToOklch(light) };
  const out = [];
  for (let step = 10; step <= 160; step += 10) {
    if (A[step]) { out.push([deep, main, light][[90, 120, 150].indexOf(step)].toUpperCase()); continue; }
    let L, C, H;
    if (step < 90) {
      // Below deep: scale the template toward black, keeping the deep hue.
      L = T(step)[0] * (A[90][0] / T(90)[0]);
      C = T(step)[1] * (A[90][1] / Math.max(T(90)[1], 1e-6));
      H = A[90][2];
    } else if (step > 150) {
      // Above light: the same share of the remaining way to white as the template.
      const k = (T(step)[0] - T(150)[0]) / (1 - T(150)[0]);
      L = A[150][0] + k * (1 - A[150][0]);
      C = A[150][1] * (T(step)[1] / Math.max(T(150)[1], 1e-6));
      H = A[150][2];
    } else {
      const [a, b] = step < 120 ? [90, 120] : [120, 150];
      const k = (T(step)[0] - T(a)[0]) / (T(b)[0] - T(a)[0]);
      // Mixed in OKLab (a, b), not by hue: Mercury runs from a cool grey to a
      // warm cream, and turning the hue between them passes through green.
      L = lerp(A[a][0], A[b][0], k);
      const x = lerp(A[a][1] * Math.cos(A[a][2]), A[b][1] * Math.cos(A[b][2]), k);
      const y = lerp(A[a][1] * Math.sin(A[a][2]), A[b][1] * Math.sin(A[b][2]), k);
      C = Math.hypot(x, y);
      H = Math.atan2(y, x);
    }
    out.push(oklchToHex([L, C, H]));
  }
  return out;
}

for (const [name, cols] of Object.entries(PALETTES)) {
  const r = ramp(cols);
  console.log(`${name}: { ${r.map((h, i) => `${(i + 1) * 10}: '${h}'`).join(', ')} },`);
}
const gen = ramp(PALETTES.lavender);
const dist = (a, b) => { const [x, y] = [hexToOklch(a), hexToOklch(b)]; return Math.hypot(x[0] - y[0], x[1] * Math.cos(x[2]) - y[1] * Math.cos(y[2]), x[1] * Math.sin(x[2]) - y[1] * Math.sin(y[2])); };
console.log('\nlavender, generated vs Designer (OKLab distance per step; under ~0.02 is hard to see):');
console.log(gen.map((h, i) => `${(i + 1) * 10}:${dist(h, DESIGNER_LAVENDER[i]).toFixed(3)}`).join(' '));
