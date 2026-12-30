---
triggers: exploded view, exploded diagram, explain it as a machine, explained as a machine, shown as a machine, interactive explainer, interactive explanation, interactive diagram, visual explainer, explorable explanation, how it works page, cutaway, cut-away, cross-section of a, cross section of a, cut open, cutaway drawing, animated diagram of how, how my machine works, shows how it works inside
---
# anatomy: the machine is the explanation

After Anatomy by Ryan, github.com/wheresryan22/anatomy (MIT).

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

**These machines are ready** and run on their real numbers, each with labels, one control and its readings under it. Name one, and take the nearest as it is:

- `coffee`: Water tank, Heater, Hot water rises, Ground coffee, Jug, Hot plate
- `engine`: Air and fuel in, Smoke out, Spark, Piston, Rod, Crank
- `lock`: Springs, Upper pins, Lower pins, The line, Key, From the front
- `fridge`: Cold coil takes heat up, Valve: the pressure drops, Warm coil gives it off, Pump, Food
- `tank`: Supply, Valve, Float, Tap

Another language or other words: `names: […]` in that order. Write a heading, the drawing, and one or two sentences on what to try and what it shows.

```html
<style>
  body { margin: 0; background: #f1ede2; color: #24302b; font: 16px/1.5 system-ui, sans-serif; } main { max-width: 860px; margin: auto; padding: 24px; } h1 { margin: 0 0 12px; font-size: 26px; } figure { margin: 0; }
</style>
<main><h1>Why only one key fits</h1><figure id="lock"></figure><p>Push the key in. Every pin has to stop exactly at the red line, or the lock stays shut.</p></main>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>Looks.machine('#lock', { of: 'lock' });</script>
```

## Another machine

Is built from parts. `Looks.machine('#box', { w, h, accent, label })` gives them: `box(x, y, w, h, { fill, r, cut })`, `plate`, `disc(x, y, r)`, `line`, `part(pathData)`, `floor(y)`, `pipe([[x, y], …], width)`, `flow(points, { colour, speed })`, `tank(x, y, w, h, full)`,
`gear(x, y, r, teeth)`, `spring(x, y1, y2)`, `label(words, [x, y], [toX, toY])` and `group()`. `fill` is `paper`, `shade`, `accent` or a colour; `cut` hatches what the saw went through. What moves gives back what moves it: `flow.rate(speed)`, `tank.level(0 to 1)`, `gear.turn(degrees)`, `spring.to(y)`, `group.move(x, y, degrees)`.
`Looks.run('#box', step, draw)` calls `step(seconds)` and then `draw()` for as long as it is seen. Later things lie on top. **Four to eight labels, in a column at the side, none crossing.** One control changes one number, and the numbers under it are the ones the model really has.

```html
<style>
  body { margin: 0; background: #f1ede2; color: #24302b; font: 16px/1.5 system-ui, sans-serif; } main { max-width: 860px; margin: auto; padding: 24px; } h1 { margin: 0 0 12px; font-size: 26px; } label { display: grid; gap: 4px; max-width: 360px; } input { accent-color: #b5431f; }
</style>
<main><h1>The tank fills until the float says stop</h1><figure id="tank" style="margin:0"></figure><label>Water let out: <output id="much"></output><input id="tap" type="range" min="0" max="10" value="4"></label><p id="reads"></p></main>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  const $ = (id) => document.getElementById(id);
  const tap = $('tap'), m = Looks.machine('#tank', { w: 640, h: 320, label: 'A water tank cut open: a pipe fills it, a float on an arm shuts the valve, a tap lets water out' });
  m.floor(296); m.box(210, 90, 12, 190, { cut: true }); m.box(418, 90, 12, 190, { cut: true }); m.box(210, 268, 220, 12, { cut: true });          // the walls, sawn through
  const water = m.tank(222, 90, 196, 178, .5), supply = [[40, 60], [250, 60], [250, 96]], out = [[430, 250], [520, 250], [520, 290]];
  m.pipe(supply, 14); const runs = m.flow(supply, { colour: '#3f7f8c' }); m.pipe(out, 14); const leaves = m.flow(out, { colour: '#3f7f8c' });
  const valve = m.group((g) => g.box(236, 44, 28, 12, { fill: 'accent' })), arm = m.group((g) => { g.line(250, 100, 350, 100); g.disc(362, 100, 13, { fill: 'accent' }); });
  m.label('Supply', [40, 36], [90, 54]); m.label('Valve', [290, 40], [264, 50]); m.label('Float', [470, 110], [373, 128], { bold: true }); m.label('Tap', [560, 236], [516, 246]);
  let level = .5, fill = 0;
  Looks.run('#tank', (dt) => { fill = Math.max(0, Math.min(1, (.8 - level) * 6)); level += (fill * .16 - tap.value * .012 * (level > .02)) * dt; }, () => {
    water.level(level); runs.rate(fill * 60); leaves.rate(level > .02 ? tap.value * 8 : 0); valve.move(0, fill * -6);
    arm.move(0, 0, Math.max(-6, Math.min(56, (.92 - level) * 62)), 250, 100); $('much').textContent = `${tap.value} litres a minute`; $('reads').textContent = `The tank is ${Math.round(level * 100)}% full. The valve is ${Math.round(fill * 100)}% open.`;
  });
</script>
```

## In a Code session

`npx skills add wheresryan22/anatomy` adds its own guide, with a harness for many figures on one page. Put each figure in its own file with `step` and
`draw` apart, and test `step` without a browser: does the queue really overflow above 6 a second?
