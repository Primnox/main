---
triggers: canvas ui, canvas-ui, fluid effect, fluid simulation, liquid effect, ripple effect, cursor effect, mouse effect, follows the cursor, reacts to the cursor, reacts to the mouse, interactive background, particle effect, particle background, particles background
---
# canvas-ui: a surface that answers the pointer

The idea is Canvas UI's, github.com/DavidHDev/canvas-ui. The recipe is Primnox's own and holds none of its code.

**Take it for** one surface where touching is the point: a hero, a cover, an empty page, a music or water thing. **Not for** a whole
app, or behind text people read.

- **The page under it stays a page**: words can be selected, links clicked. The canvas has `pointer-events: none` and hears the pointer
  from its parent.
- **It is composed before anyone touches it**, and settles again within two seconds after.
- **It means something**: ripples for water, a field of grass, iron filings round a magnet, a crowd that makes way. Dots that flee
  the cursor for no reason are the template.
- A finger works like a mouse, and does not stop the page from scrolling.

## In an artifact: a field with springs

Each mark has a home and a spring; the pointer pushes, a press sends a ring. Change what a mark **is** (a blade, a grain, a letter, a
boat) and what the push does.

```html
<style>
  .field { position: relative; isolation: isolate; min-height: 520px; display: grid; align-content: end; padding: 32px; background: #12302b; color: #f3efe2; overflow: hidden; touch-action: pan-y; }
  .field canvas { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; z-index: -1; }
  .field h2 { font: 500 clamp(32px, 6vw, 64px)/1.05 Charter, Georgia, serif; margin: 0; max-width: 12ch; }
  .field p { margin: 12px 0 0; max-width: 40ch; text-wrap: balance; }
</style>
<section class="field" id="meadow"><canvas aria-hidden="true"></canvas><h2>The long grass is back</h2><p>Forty acres, open from first light. Walk through it.</p></section>
<script>
{
  const host = document.getElementById('meadow'), canvas = host.querySelector('canvas'), c = canvas.getContext('2d'), hand = { x: -1e4, y: 0, vx: 0 }, rings = [];
  let marks = [], made = '', was = 0;
  const at = (e) => { const b = canvas.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
  host.addEventListener('pointermove', (e) => { const [x, y] = at(e); hand.vx = x - hand.x; hand.x = x; hand.y = y; });
  host.addEventListener('pointerleave', () => { hand.x = -1e4; });
  host.addEventListener('pointerdown', (e) => { const [x, y] = at(e); rings.push({ x, y, r: 0 }); });
  function sow(w, h) {
    const r = rng(7); marks = [];
    const end = host.querySelector('h2').offsetTop - 12;     // the grass stops where the words begin
    for (let row = 0; row < 16; row++) for (let x = -8; x < w + 8; x += 9) {   // back to front, so near blades cover far ones
      const near = row / 15, y = end * (.34 + near * .66) + r() * 12;
      marks.push({ x: x + r() * 9, y, tall: 20 + near * 46 + r() * 16, near, lean: 0, v: 0, tone: r() });
    }
  }
  play(canvas, (t, W, H, k) => {
    const w = W / k, h = H / k, dt = Math.min(.05, Math.max(0, t - was)); was = t;
    if (made !== w + 'x' + h) { sow(w, h); made = w + 'x' + h; }
    c.setTransform(k, 0, 0, k, 0, 0); c.clearRect(0, 0, w, h); c.lineCap = 'round';
    for (const o of rings) o.r += 340 * dt;
    while (rings[0]?.r > w) rings.shift();
    for (const m of marks) {
      const wind = .16 * Math.sin(t * 1.1 + m.x * .012 + m.near * 2) + .05 * Math.sin(t * 2.7 + m.x * .05);
      const dx = m.x - hand.x, dy = m.y - hand.y, d = Math.hypot(dx, dy * 1.6);
      let push = d < 110 ? (1 - d / 110) * (dx < 0 ? -1.5 : 1.5) : 0;
      for (const o of rings) { const e = Math.abs(Math.hypot(m.x - o.x, (m.y - o.y) * 1.6) - o.r); if (e < 40) push += (1 - e / 40) * Math.sign(m.x - o.x) * Math.max(0, 1 - o.r / w); }
      m.v += ((wind + push - m.lean) * 90 - m.v * 11) * dt; m.lean += m.v * dt;
      const a = m.lean, tx = m.x + Math.sin(a) * m.tall, ty = m.y - Math.cos(a) * m.tall;
      c.strokeStyle = `hsl(${88 + m.tone * 34} ${34 + m.near * 12}% ${17 + m.near * 22 + m.tone * 9}%)`; c.lineWidth = 1 + m.near * 1.8;
      c.beginPath(); c.moveTo(m.x, m.y + 6); c.quadraticCurveTo(m.x, m.y - m.tall * .55, tx, ty); c.stroke();
    }
    const to = host.querySelector('h2').offsetTop, g = c.createLinearGradient(0, to - 90, 0, to); g.addColorStop(0, '#12302b00'); g.addColorStop(1, '#12302b');   // quiet ground for the words
    c.fillStyle = g; c.fillRect(0, to - 90, w, h);
  });
}
</script>
```

## In a Code session

`npx shadcn@latest add @canvas-ui/liquid-react`: 38 effects (`liquid`, `ripple`, `cloth`, `droplets`…) for `react`, `solid`, `preact`, `vue`,
`svelte` or `vanilla`; the source lands in `components/canvasui/`. Some wrap live HTML, which needs Chrome 157 or later and falls back
elsewhere: check the fallback too. **Licence: MIT with the Commons Clause.** Fine inside a site or app. Components may not be sold or
passed on by themselves, so not in a template, a UI kit or a library: say this before adding it.
