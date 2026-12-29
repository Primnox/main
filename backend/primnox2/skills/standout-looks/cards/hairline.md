---
triggers: hairline figure, hairline illustration, hairline drawing, isometric line, isometric icon, isometric icons, isometric illustration, isometric illustrations, isometric drawing, line figure, line illustration, line art illustration, empty state illustration, empty state drawing
---
# hairline: a calm line figure that answers the pointer

After Hairline by Lucas Marques, github.com/lucasmarkes/hairline (MIT). The recipe is Primnox's own.

**Take it for** a quiet page with one drawing: a feature, an empty state, an interface for people who build things. **Not for**
photographs' work: food, faces, places.

- **One object, one idea, one variable.** Something you could put on a desk. "What does the pointer do to it?" has a one-line answer.
- **Rest is the picture.** Before anyone touches it, it is already uneven, whole and composed, with one bright mark for the eye.
- **The stroke is the only highlight.** No fill, glow or shadow: what is chosen goes from the quiet line colour to the bright one.
- **Solids hide what is behind them.** Faces are filled with the ground colour and drawn back to front. Outline and one crease, not twelve edges.
- **The answer has an end.** Lifts and leans are clamped, so the far pose still fits its frame.
- Choosing is a long ease-out (700ms); following the pointer is a spring. Neighbours follow by their distance from it.
- Name the two features that make the thing itself. A part without any is a rounded box.
- An empty state shows a real thing holding nothing (a bare rail, an empty tray), not a sad face.

## In an artifact

`block()` draws one solid on the isometric floor. Here a rack of drawers is a week: how far each stands out is a true number.

```html
<style>
  .hair { --bg: #101211; --line: #5b625e; --hi: #f4f1e6; background: var(--bg); color: var(--hi); padding: 24px; display: grid; justify-items: center; font: 15px/1.5 system-ui, sans-serif; }
  .hair svg { width: min(100%, 560px); height: auto; touch-action: pan-y; cursor: crosshair; } .hair p { margin: 0; color: #a7ada8; font-variant-numeric: tabular-nums; }
  .hair path { fill: var(--bg); stroke: var(--line); stroke-width: 1.25; stroke-linejoin: round; stroke-linecap: round; vector-effect: non-scaling-stroke; } .hair .on path { stroke: var(--hi); }
</style>
<figure class="hair" id="week" style="margin:0"><svg viewBox="0 90 400 210" role="img" aria-label="Seven drawers, one a day; the longer a drawer, the more was read that day"></svg><p aria-live="polite"></p></figure>
<script>
{
  const fig = document.getElementById('week'), svg = fig.querySelector('svg'), said = fig.querySelector('p'), NS = 'http://www.w3.org/2000/svg';
  const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'], pages = [22, 35, 8, 41, 17, 64, 50], REST = 5;
  const C = Math.cos(Math.PI / 6), at = (x, y, z) => `${(200 + (x - y) * C).toFixed(1)} ${(196 + (x + y) * .5 - z).toFixed(1)}`;
  // One solid from (x, y, z), w along x, d along y, h up: its outline, then three creases, each a line of its own so that none cuts a hole in the fill.
  const block = (x, y, z, w, d, h) => `M${at(x, y, z + h)}L${at(x + w, y, z + h)}L${at(x + w, y, z)}L${at(x + w, y + d, z)}L${at(x, y + d, z)}L${at(x, y + d, z + h)}Z` + [[x, y + d, z + h], [x + w, y, z + h], [x + w, y + d, z]].map((p) => `M${at(x + w, y + d, z + h)}L${at(...p)}`).join('');
  const path = (g) => { const p = document.createElementNS(NS, 'path'); g.append(p); return p; }, group = () => { const g = document.createElementNS(NS, 'g'); svg.append(g); return g; };
  path(group()).setAttribute('d', block(-104, -56, -14, 208, 112, 10));                                                  // the base it stands on
  const rows = pages.map((n, i) => { const g = group(), x = -92 + i * 27; return { g, x, body: path(g), knob: path(g), out: n, v: 0, n }; });
  let chosen = REST, over = false, id = 0, last = 0;
  const draw = (r) => { const y = -44, d = 10 + r.out * 1.25; r.body.setAttribute('d', block(r.x, y, -4, 21, d, 24)); r.knob.setAttribute('d', block(r.x + 7, y + d, 5, 7, 4, 6)); };
  const say = () => { rows.forEach((r, i) => r.g.classList.toggle('on', i === chosen)); said.textContent = `${days[chosen]}: ${pages[chosen]} pages`; };
  function step(now) {
    const dt = Math.min(.032, (now - last) / 1000 || .016); last = now; let busy = false;
    rows.forEach((r, i) => { const lift = over ? Math.max(0, 1 - Math.abs(i - chosen) / 3) * 16 : 0, to = r.n + lift; r.v += ((to - r.out) * 100 - r.v * 18) * dt; r.out += r.v * dt; if (Math.abs(to - r.out) + Math.abs(r.v) > .05) busy = true; draw(r); });
    id = busy ? requestAnimationFrame(step) : 0;
  }
  const wake = () => { say(); if (matchMedia('(prefers-reduced-motion: reduce)').matches) return; if (!id) { last = performance.now(); id = requestAnimationFrame(step); } };
  // Aim at where a drawer rests, never at where it is just now, or it flickers at the edge.
  const pick = (e) => { const b = svg.getBoundingClientRect(), x = (e.clientX - b.left) / b.width * 400, y = 90 + (e.clientY - b.top) / b.height * 210, u = (x - 200) / (2 * C) + (y - 176); chosen = Math.max(0, Math.min(6, Math.floor((u + 92) / 27))); over = true; wake(); };
  svg.addEventListener('pointermove', pick); svg.addEventListener('pointerdown', pick); svg.addEventListener('pointerleave', () => { over = false; chosen = REST; wake(); });
  svg.tabIndex = 0; svg.addEventListener('keydown', (e) => { const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (by) { e.preventDefault(); chosen = (chosen + by + 7) % 7; over = true; wake(); } });
  rows.forEach(draw); say();
}
</script>
```

## In a Code session

`npm i @lucasmarkes/hairline`: 33 figures with no dependencies. React: `import { Terrain } from '@lucasmarkes/hairline/react'`, `<Terrain />`. Elsewhere:
`const f = terrain(el, { play: true }); f.update({ intensity: .8 }); f.destroy()`. Among them `riffle`, `exploded`, `keyboard`, `elevator`, `laptop`, `terminal`,
`cabinet`, `branches`, `vault`, `padlock`, `router`, `query`, `drawer`, `basket`, `sieve`, `rail`. Take one because it is the subject, else draw your own.
