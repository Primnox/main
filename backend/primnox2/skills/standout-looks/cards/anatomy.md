---
triggers: exploded view, exploded diagram, explain it as a machine, explained as a machine, shown as a machine, interactive explainer, interactive explanation, interactive diagram, visual explainer, explorable explanation, how it works page, cutaway, cut-away
---
# anatomy: the machine is the explanation

After Anatomy by Ryan, github.com/wheresryan22/anatomy (MIT). The recipe is Primnox's own.

**Take it for** how something works: a queue, a cache, a lock, a budget, a body, an engine. **Not for** a list of features with an icon each,
or a thing a sentence explains.

- **Find the machine whose working is the idea.** A cache is a counter with a store room behind it; rate limiting is a turnstile. Test: does
  the machine still teach it with every word taken away?
- **One model runs all of it.** The parts and the numbers read the same few variables. Nothing is animated for show.
- **Every part has a job.** Real machines have rails, bolts, gates and trays. Forty small useful parts look made; six look like icons.
- **People run it**: one control that matters, and they can make it fail. The failure is the lesson.
- **True numbers only**, with units. Invented ones are marked as an example.
- On the card: "Fig. 1", what it is in one line, the drawing, what to do, the reading. Nothing else.

## In an artifact

`state` is the model, `step(dt)` its rules, `draw()` only shows it. Here a queue is a chute of parcels and a stamping press.

```html
<style>
  .fig { margin: 0; background: #f1ede2; color: #24302b; padding: 24px; font: 15px/1.5 system-ui, sans-serif; display: grid; gap: 12px; } .fig svg { width: 100%; height: auto; display: block; } .fig h2 { margin: 0; font-size: 20px; } .fig p { margin: 0; } .fig .tag { color: #5a655f; }
  .fig label { display: grid; gap: 4px; max-width: 360px; } .fig input { accent-color: #b5431f; width: 100%; } .fig output { font-weight: 600; font-variant-numeric: tabular-nums; }
  .fig svg * { vector-effect: non-scaling-stroke; } .fig .p { fill: #fbf9f2; stroke: #24302b; stroke-width: 1.5; stroke-linejoin: round; } .fig .q { fill: #dcd5c3; } .fig .h { fill: #b5431f; } .fig .l { fill: none; stroke: #24302b; stroke-width: 1.5; stroke-linecap: round; } .fig .t { stroke-width: .8; }
</style>
<figure class="fig" id="queue"><p class="tag">Fig. 1</p><h2>A queue holds until arrivals outrun the press</h2>
  <svg viewBox="0 0 640 300" role="img" aria-label="Parcels slide down a chute to a press that stamps them one at a time; when too many come the chute fills and the rest fall in a bin"></svg>
  <label><span>Parcels arriving: <output id="rate"></output></span><input type="range" min="1" max="12" step=".5" value="4"></label><p id="reads"></p></figure>
<script>
{
  const root = document.getElementById('queue'), svg = root.querySelector('svg'), NS = 'http://www.w3.org/2000/svg', PRESS = 1 / 6, ROOM = 9, slider = root.querySelector('input');      // one stamp takes a sixth of a second: 6 a second
  const add = (tag, at, cls, to = svg) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); e.setAttribute('class', cls); to.append(e); return e; };
  const path = (d, cls = 'p', to) => add('path', { d }, cls, to), dot = (cx, cy, r, cls = 'p', to) => add('circle', { cx, cy, r }, cls, to);
  // The chute slopes: spot(i) is where parcel i waits, counted from the press.
  const spot = (i) => { const x = 372 - i * 32; return [x, 188 - (372 - x) * .28]; };
  path('M20 268H620', 'l'); for (let x = 28; x < 620; x += 14) path(`M${x} 268l-7 8`, 'l t');
  for (const x of [120, 220, 320]) { const y = 200 - (372 - x) * .28; path(`M${x - 5} ${y + 6}V268H${x + 5}V${y + 6}Z`, 'p q'); path(`M${x - 13} 268v-5h26v5Z`); dot(x, y + 16, 2.5); if (x < 320) path(`M${x + 5} 256L${x + 95} ${y + 58}`, 'l t'); }
  path('M52 116L392 211V221L52 126Z'); path('M52 108L392 203', 'l t'); for (let i = 0; i < 17; i++) dot(66 + i * 20, 124.8 + i * 5.6, 2.2, 'l t');
  path('M34 26H96L82 62V92H50V62Z', 'p q'); path('M34 26H96M50 62H82M42 34H88', 'l t'); for (const x of [40, 90]) dot(x, 30, 1.8, 'l t');                // where they come in
  path('M22 236L28 268H78L84 236Z', 'p q'); path('M40 236l3 32M53 236v32M66 236l-3 32', 'l t');                                                       // the bin
  path('M400 84H520V108H400Z'); path('M408 108H420V230H408ZM500 108H512V230H500Z', 'p q'); path('M396 230H524V268H396Z'); path('M404 238H516M404 260H516', 'l t'); for (const [x, y] of [[406, 90], [514, 90], [406, 102], [514, 102], [403, 249], [517, 249]]) dot(x, y, 2, 'l t');
  const wheel = add('g', {}, ''); dot(460, 62, 24, 'p', wheel); dot(460, 62, 17, 'l t', wheel); for (let i = 0; i < 6; i++) path(`M460 62L${460 + Math.cos(i * 1.0472) * 17} ${62 + Math.sin(i * 1.0472) * 17}`, 'l t', wheel); dot(460, 62, 4, 'p h', wheel); dot(460, 45, 3, 'p', wheel);
  const rod = path('', 'l'), ram = add('g', {}, ''); path('M438 108H482V150H438Z', 'p q', ram); path('M432 150H488V160H432Z', 'p', ram); path('M446 160H474V166H446Z', 'p h', ram); path('M446 116v26M454 116v26M466 116v26M474 116v26', 'l t', ram);
  path('M524 236H606V244H524Z'); for (const x of [532, 552, 572, 592]) dot(x, 240, 3, 'l t'); path('M590 244V268M536 244V268', 'l');                       // the way out
  const lamp = dot(410, 79, 5), live = add('g', {}, ''), state = { rate: 4, next: 0, wait: [], busy: 0, done: 0, lost: [], out: [], lostAll: 0, t: 0, log: [] };
  function step(dt) {
    state.t += dt; state.next -= dt * state.rate;
    if (state.next <= 0) { state.next += 1; if (state.wait.length < ROOM) state.wait.push({ at: 11, born: state.t }); else { state.lost.push(0); state.lostAll++; } }
    state.wait.forEach((p, i) => { p.at = Math.max(i, p.at - dt * 16); });
    if (state.hold && (state.busy -= dt) <= 0) { state.out.push(0); state.done++; state.log.push(state.t - state.hold.born); if (state.log.length > 12) state.log.shift(); state.hold = null; }
    if (!state.hold) { if (state.wait[0]?.at === 0) { state.busy += PRESS; state.hold = state.wait.shift(); } else state.busy = 0; }      // time left over counts for the next: 6 a second stays 6
    state.out = state.out.map((v) => v + dt * 1.6).filter((v) => v < 1); state.lost = state.lost.map((v) => v + dt * 1.8).filter((v) => v < 1);
  }
  function draw() {
    const k = state.hold ? 1 - state.busy / PRESS : 0, down = Math.sin(k * Math.PI) * 42; ram.setAttribute('transform', `translate(0 ${down})`); wheel.setAttribute('transform', `rotate(${k * 360} 460 62)`);
    const a = (k * 360 - 90) * Math.PI / 180; rod.setAttribute('d', `M${460 + Math.cos(a) * 17} ${62 + Math.sin(a) * 17}L460 ${112 + down}`); lamp.setAttribute('class', state.wait.length >= ROOM ? 'p h' : 'p'); live.replaceChildren();
    const parcel = (x, y, turn = 0, stamped) => { const g = add('g', { transform: `translate(${x} ${y}) rotate(${turn})` }, '', live); path('M-11 -20H11V0H-11Z', 'p', g); path('M-11 -13H11M0 -20V-13', 'l t', g); if (stamped) path('M-5 -10H5V-3H-5Z', 'p h', g); };
    state.wait.forEach((p) => { const [x, y] = spot(p.at); parcel(x, y + 12, 15.6); }); if (state.hold) parcel(460, 230, 0, k > .5);
    state.out.forEach((v) => parcel(490 + v * 104, 236 - Math.max(0, .15 - v) * 40, 0, true)); state.lost.forEach((v) => parcel(52 - v * 4, 118 + v * v * 140, v * -80));
    const wait = state.log.length ? state.log.reduce((x, y) => x + y) / state.log.length : 0;
    root.querySelector('#rate').textContent = `${state.rate} a second`; root.querySelector('#reads').textContent = `The press stamps 6 a second. Waiting: ${state.wait.length} of ${ROOM}. A parcel takes ${wait.toFixed(1)} s. Turned away: ${state.lostAll}.`;
  }
  slider.oninput = () => { state.rate = +slider.value; state.lostAll = 0; state.log = []; if (calm.matches) settle(); };
  const calm = matchMedia('(prefers-reduced-motion: reduce)'), settle = () => { for (let i = 0; i < 1200; i++) step(1 / 60); draw(); };       // less motion: straight to where it ends up
  settle(); let last = 0, seen = true; new IntersectionObserver(([e]) => { seen = e.isIntersecting; }).observe(svg);
  requestAnimationFrame(function run(now) { if (seen && !calm.matches) { step(Math.min(.05, (now - last) / 1000 || .016)); draw(); } last = now; requestAnimationFrame(run); });
}
</script>
```

Several figures share the ink, the line weights, the tray and the bolts: draw those once as functions.

## In a Code session

`npx skills add wheresryan22/anatomy` adds its own guide, with a harness for many figures on one page. Put each figure in its own file with `step` and
`draw` apart, and test `step` without a browser: does the queue really overflow above 6 a second?
