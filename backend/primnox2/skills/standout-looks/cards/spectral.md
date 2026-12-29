---
triggers: spectral.js, mix colors, mix colours, mixes colors, mixes colours, color mixer, colour mixer, mix like paint, mixes like paint, paint mixing, mix paint, mixes paint, pigment mixing, kubelka, muddy gradient, watercolor look, watercolour look, watercolor effect, watercolour effect, watercolor palette, watercolour palette
---
# spectral: colours that mix like paint

After Spectral.js by Ronald van Wijnen, github.com/rvanwijnen/spectral.js (MIT). The recipe is Primnox's own, worked out afresh from the
Kubelka-Munk formula; it comes within a hair of the results that library prints.

**Take it for** paint, ink, dye, food, printing, a palette that should feel mixed by hand, gradients that go grey in the middle. **Not for**
light on a screen (glows, spotlights) or a scale of data, which wants even steps.

- **Blue and yellow give green, red and white give pink.** On a screen blue and yellow give grey: that is the point of this.
- **Build a palette by mixing**: two parents and what lies between them. All of them are related, which picked colours never are.
- Darks from two opposite colours, not from black. Tints with the paper's white, not `#fff`.
- A strong pigment drowns a weak one: the third number (`tint`, under 1) holds it back.
- A gradient needs 7 to 9 mixed stops. Check text on the **mixed** colour, not on the parents.

## In an artifact

`mix([colour, parts], [colour, parts], …)` gives a hex. `steps(a, b, n)` gives the row between two.

```html
<style>
  .paints { --gap: 12px; background: #f6f1e6; color: #2a2521; padding: 24px; font: 15px/1.5 system-ui, sans-serif; display: grid; gap: 20px; max-width: 640px; } .paints h2 { margin: 0; font-size: 22px; } .paints p { margin: 0; }
  .paints .pots { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: var(--gap); } .paints label { display: grid; gap: 6px; } .paints input { width: 100%; accent-color: #2a2521; }
  .paints .pot { height: 56px; border-radius: 8px; box-shadow: inset 0 0 0 1px #2a252126; } .paints .out { height: 140px; border-radius: 12px; display: grid; place-items: end start; padding: 16px; font-weight: 600; font-variant-numeric: tabular-nums; }
  .paints .row { display: grid; grid-template-columns: repeat(9, 1fr); height: 48px; border-radius: 8px; overflow: hidden; }
</style>
<section class="paints" id="mixer"><h2>What the brush makes of it</h2><div class="pots"></div><div class="out" role="status"></div><p>The way from the first pot to the second:</p><div class="row" aria-hidden="true"></div></section>
<script>
{
  // How red, green and blue paint throw back light, in ten bands from violet to deep red, and how the eye reads them.
  const PAINT = [[.059, .01, .01, .01, .01, .01, .541, 1, 1, 1], [.01, .01, .372, .972, 1, .988, .422, .013, .01, .01], [.974, .955, .589, .113, .01, .01, .01, .01, .01, .01]];
  const EYE = [[.05, .003, -.077, -.161, -.125, .126, .416, .467, .24, .067], [-.058, -.025, .077, .248, .38, .305, .118, -.024, -.034, -.012], [.464, .462, .18, .017, -.038, -.043, -.028, -.012, -.004, -.002]];
  const linear = (h) => [1, 3, 5].map((i) => { const v = parseInt(h.slice(i, i + 2), 16) / 255; return v > .04045 ? ((v + .055) / 1.055) ** 2.4 : v / 12.92; }), light = (c) => .2126 * c[0] + .7152 * c[1] + .0722 * c[2];
  function mix(...pots) {                                    // [#rrggbb, parts, tint = 1]
    const ks = Array(10).fill(0); let all = 0;
    for (const [hex, parts, tint = 1] of pots) {
      const c = linear(hex), w = (parts * tint) ** 2 * (light(c) + 1e-4); all += w;
      for (let k = 0; k < 10; k++) { const r = Math.min(1, Math.max(1e-4, c[0] * PAINT[0][k] + c[1] * PAINT[1][k] + c[2] * PAINT[2][k])); ks[k] += w * (1 - r) ** 2 / (2 * r); }   // what it swallows against what it scatters
    }
    if (!all) return pots[0][0];
    const back = ks.map((v) => { v /= all; return 1 + v - Math.sqrt(v * v + 2 * v); });
    return '#' + EYE.map((e) => { const v = Math.min(1, Math.max(0, e.reduce((a, x, k) => a + x * back[k], 0))); return Math.round(255 * (v > .0031308 ? 1.055 * v ** (1 / 2.4) - .055 : v * 12.92)).toString(16).padStart(2, '0'); }).join('');
  }
  const steps = (a, b, n = 9) => Array.from({ length: n }, (_, i) => mix([a, n - 1 - i], [b, i]));
  const ink = (h) => light(linear(h)) > .18 ? '#14110f' : '#ffffff';     // whichever can be read on it

  const root = document.getElementById('mixer'), pots = [['Ultramarine', '#1f3a93', 3], ['Cadmium yellow', '#f7c815', 5], ['Chalk white', '#f4efe4', 1]];
  root.querySelector('.pots').innerHTML = pots.map(([n, h, v], i) => `<label><span class="pot" style="background:${h}"></span>${n}<input type="range" min="0" max="10" value="${v}" data-i="${i}"></label>`).join('');
  const show = () => { const used = pots.filter((p) => p[2] > 0), h = used.length ? mix(...used.map((p) => [p[1], p[2]])) : '#f6f1e6', out = root.querySelector('.out'); out.style.background = h; out.style.color = ink(h); out.textContent = used.length ? `${h.toUpperCase()}: ${used.map((p) => p[2] + ' ' + p[0].toLowerCase()).join(', ')}` : 'All pots are closed'; };
  root.oninput = (e) => { pots[e.target.dataset.i][2] = +e.target.value; show(); };
  root.querySelector('.row').innerHTML = steps(pots[0][1], pots[1][1]).map((h) => `<i style="background:${h}"></i>`).join(''); show();
}
</script>
```

For a CSS gradient: `` `linear-gradient(90deg, ${steps('#1f3a93', '#f7c815').join(', ')})` ``.

## In a Code session

`npm install spectral.js`. `const a = new spectral.Color('#002185')`, `spectral.mix([a, 1], [b, 1]).toString()`, `spectral.palette(a, b, 9)`, `spectral.gradient(t, [a, 0], [b, 1])`,
`a.tintingStrength = .35`. For painting on the graphics card the repository has the same thing as GLSL in `shader/`.
