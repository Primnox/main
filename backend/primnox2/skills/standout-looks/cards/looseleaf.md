---
triggers: hand drawn, hand-drawn, handdrawn, drawn by hand, sketchy style, sketchy look, sketchbook, notebook look, notebook style, paper look, paper style, scrapbook, doodle style, pen and paper look, looseleaf
---
# looseleaf: paper and pen

After Looseleaf, github.com/kevintngo/looseleaf (MIT). The recipe is Primnox's own.

**Take it for** school, craft, food, children, notes, anything made by a person for people. **Not for** money, medicine, or a tool that
must look exact.

- **Every line is drawn, by one pen.** One weight for outlines, one thinner for detail, one ink colour. A straight CSS border beside a
  drawn one gives it away.
- **A hand is nearly right.** Corners miss by a pixel or two and lines bow; they don't tremble. Wobble grows with length, never past 2px.
- **The same seed, the same line.** It must not change when a value does. Hover may show a second drawing, made beforehand.
- **Paper is a colour, not a photo**: warm white, at most a faint grain. One thing may be crooked by 1 to 2 degrees, not all of them.
- The type is an ordinary, readable face. No comic font: let the lines do it. Under it all, real buttons and labels.

## In an artifact

`ink(el)` draws an outline behind any element, again when it changes size. `scribble` fills like a crayon.

```html
<style>
  .paper { --ink: #26334a; background: #fbf7ec; color: var(--ink); padding: 32px 24px; font: 17px/1.5 Charter, "Iowan Old Style", Georgia, serif; }
  .paper h2 { font-size: clamp(30px, 5vw, 48px); line-height: 1.1; margin: 0 0 20px; font-weight: 600; }
  .paper ul { list-style: none; padding: 0; margin: 0; display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); }
  .drawn { position: relative; isolation: isolate; padding: 20px; } .drawn > svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; z-index: -1; pointer-events: none; }
  .drawn path { fill: none; stroke: var(--ink); stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; } .drawn path.fill { stroke: var(--crayon, #f2c14e); stroke-width: 9; opacity: .8; }
  .paper button { font: inherit; font-weight: 600; color: var(--ink); background: none; border: 0; padding: 12px 24px; margin-top: 24px; cursor: pointer; transition: transform .16s; }
  .paper button:active { transform: scale(.97) rotate(-.5deg); } .paper button:focus-visible { outline: 3px dashed var(--ink); outline-offset: 5px; }
</style>
<section class="paper" id="jam"><h2>Saturday is jam day</h2>
  <ul><li class="drawn"><strong>Plums</strong><br>Four kilos, still warm</li><li class="drawn"><strong>Sugar</strong><br>Half their weight</li><li class="drawn"><strong>Jars</strong><br>Eleven, one with a chip</li></ul>
  <button class="drawn" data-fill>Start the pot</button></section>
<script>
{
  const NS = 'http://www.w3.org/2000/svg';
  // A stroke from a to b: it bows, and ends a hair off.
  const stroke = (r, x1, y1, x2, y2) => {
    const n = Math.hypot(x2 - x1, y2 - y1) || 1, w = Math.min(2, .5 + n / 220), j = () => (r() - .5) * 2 * w, bow = j() * 1.6, px = -(y2 - y1) / n, py = (x2 - x1) / n;
    const mid = (f) => `${(x1 + (x2 - x1) * f + px * bow + j() * .4).toFixed(1)} ${(y1 + (y2 - y1) * f + py * bow + j() * .4).toFixed(1)}`;
    return `M${(x1 + j() * .7).toFixed(1)} ${(y1 + j() * .7).toFixed(1)}C${mid(.33)} ${mid(.66)} ${(x2 + j() * .7).toFixed(1)} ${(y2 + j() * .7).toFixed(1)}`;
  };
  const outline = (r, w, h, i = 3) => [[i, i, w - i, i], [w - i, i, w - i, h - i], [w - i, h - i, i, h - i], [i, h - i, i, i]].map((s) => stroke(r, ...s)).join('');
  function scribble(r, w, h) {                       // one crayon line, back and forth, never lifted
    let d = ''; for (let x = 8, up = false; x < w + h * .3; x += 7, up = !up) { const a = Math.min(w - 8, x), b = Math.max(8, Math.min(w - 8, x - h * .3)); d += `${d ? 'L' : 'M'}${(up ? a : b) + (r() - .5) * 4} ${up ? 8 + r() * 3 : h - 8 - r() * 3}`; }
    return d;
  }
  function ink(el, seed) {
    const svg = document.createElementNS(NS, 'svg'); svg.setAttribute('aria-hidden', 'true'); el.prepend(svg);
    new ResizeObserver(() => {
      const w = el.offsetWidth, h = el.offsetHeight, r = rng(seed); svg.replaceChildren();
      const add = (d, cls) => { const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); if (cls) p.setAttribute('class', cls); svg.append(p); };
      if ('fill' in el.dataset) add(scribble(r, w, h), 'fill');
      add(outline(r, w, h)); if (el.tagName === 'BUTTON') add(outline(r, w, h, 4));    // gone over twice: this one can be pressed
    }).observe(el);
  }
  document.querySelectorAll('#jam .drawn').forEach((el, i) => ink(el, 41 + i * 17));
}
</script>
```

## In a Code session

A shadcn project: put `"@looseleaf": "https://kevintngo.github.io/looseleaf/r/{name}.json"` under `registries` in `components.json`, then
`npx shadcn@latest add @looseleaf/button`. The parts keep shadcn's names and props; wrap the app in `InkProvider` from `@/lib/ink/react`.
`@looseleaf/looseleaf` brings everything and **overwrites the project's colour tokens**: ask before that one.
