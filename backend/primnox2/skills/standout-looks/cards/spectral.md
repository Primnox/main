---
triggers: spectral.js, mix colors, mix colours, mixes colors, mixes colours, color mixer, colour mixer, mix like paint, mixes like paint, paint mixing, mix paint, mixes paint, pigment mixing, kubelka, muddy gradient, watercolor look, watercolour look, watercolor effect, watercolour effect, watercolor palette, watercolour palette, real paint, mixing paint, paint mixer, mixing colors, mixing colours, mix pigments
---
# spectral: colours that mix like paint

After Spectral.js by Ronald van Wijnen, github.com/rvanwijnen/spectral.js (MIT). The kit's mixing is Primnox's own, worked out afresh from the
Kubelka-Munk formula; it comes within a hair of the results that library prints.

**Take it for** paint, ink, dye, food, printing, a palette that should feel mixed by hand, gradients that go grey in the middle. **Not for**
light on a screen (glows, spotlights) or a scale of data, which wants even steps.

- **Blue and yellow give green, red and white give pink.** On a screen blue and yellow give grey: that is the point of this.
- **Build a palette by mixing**: two parents and what lies between them. All of them are related, which picked colours never are.
- Darks from two opposite colours, not from black. Tints with the paper's white, not `#fff`.
- A strong pigment drowns a weak one: the third number (`tint`, under 1) holds it back.
- A gradient needs 7 to 9 mixed stops. Check text on the **mixed** colour, not on the parents.

## In an artifact

`Looks.mix([colour, parts], [colour, parts], …)` is the colour the brush makes. `Looks.blend(a, b, 9)` is the way from one to the other: use it for scales, charts and shades in place of a
CSS gradient. `Looks.inkOn(colour)` is black or white, whichever can be read on it.

```html
<style>
  body { margin: 0; background: #f6f1e6; color: #2a2521; font: 16px/1.5 system-ui, sans-serif; } main { max-width: 640px; margin: auto; padding: 32px 24px; display: grid; gap: 20px; } h1 { margin: 0; font-size: 26px; } p { margin: 0; }
  #pots { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; } label { display: grid; gap: 6px; } input { width: 100%; accent-color: #2a2521; } .pot { height: 56px; border-radius: 8px; box-shadow: inset 0 0 0 1px #2a252126; }
  #out { height: 140px; border-radius: 12px; display: grid; place-items: end start; padding: 16px; font-weight: 600; } #way { display: grid; grid-template-columns: repeat(9, 1fr); height: 48px; border-radius: 8px; overflow: hidden; }
</style>
<main><h1>What the brush makes of it</h1><div id="pots"></div><div id="out" role="status"></div><p>From the first pot to the second:</p><div id="way" aria-hidden="true"></div></main>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  const $ = (id) => document.getElementById(id);
  const paints = [['Ultramarine', '#1f3a93', 3], ['Cadmium yellow', '#f7c815', 5], ['Chalk white', '#f4efe4', 1]];
  $('pots').innerHTML = paints.map(([n, c, v], i) => `<label><span class="pot" style="background:${c}"></span>${n}<input type="range" min="0" max="10" value="${v}" data-i="${i}"></label>`).join('');
  $('way').innerHTML = Looks.blend(paints[0][1], paints[1][1], 9).map((c) => `<i style="background:${c}"></i>`).join('');
  const show = () => { const used = paints.filter((p) => p[2] > 0), c = Looks.mix(...used.map((p) => [p[1], p[2]])); $('out').style.background = c; $('out').style.color = Looks.inkOn(c); $('out').textContent = used.length ? used.map((p) => `${p[2]} ${p[0].toLowerCase()}`).join(', ') : 'All pots are closed'; };
  $('pots').oninput = (e) => { paints[e.target.dataset.i][2] = +e.target.value; show(); }; show();
</script>
```

## In a Code session

`npm install spectral.js`. `const a = new spectral.Color('#002185')`, `spectral.mix([a, 1], [b, 1]).toString()`, `spectral.palette(a, b, 9)`, `spectral.gradient(t, [a, 0], [b, 1])`,
`a.tintingStrength = .35`. For painting on the graphics card the repository has the same thing as GLSL in `shader/`.
