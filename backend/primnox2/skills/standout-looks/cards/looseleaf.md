---
triggers: hand drawn, hand-drawn, handdrawn, drawn by hand, sketchy style, sketchy look, sketchbook, notebook look, notebook style, paper look, paper style, scrapbook, doodle style, pen and paper look, looseleaf, hand-made look, handmade look, crayon, pencil sketch, like a sketch, drawn with a pen
---
# looseleaf: paper and pen

After Looseleaf, github.com/kevintngo/looseleaf (MIT).

**Take it for** school, craft, food, children, notes, anything made by a person for people. **Not for** money, medicine, or a tool that
must look exact.

- **Every line is drawn, by one pen.** One weight for outlines, one thinner for detail, one ink colour. A straight CSS border beside a
  drawn one gives it away.
- **A hand is nearly right.** Corners miss by a pixel or two and lines bow; they don't tremble. Wobble grows with length, never past 2px.
- **The same seed, the same line.** It must not change when a value does. Hover may show a second drawing, made beforehand.
- **Paper is a colour, not a photo**: warm white, at most a faint grain. One thing may be crooked by 1 to 2 degrees, not all of them.
- The type is an ordinary, readable face. No comic font: let the lines do it. Under it all, real buttons and labels.

## In an artifact

Real elements, then a call for the lines. `Looks.ink(what, { as, fill, colour, width })` draws round them: `as` is `box`, `underline`, `circle`
or `line`; `fill` is a crayon colour for the one thing to press. `Looks.sketch('#pic', { of: 'bread', fill, accent })` **draws the page's subject,
large, near the top**: it is what people remember, boxes alone are not enough. `of` is a name or a list of `bread flour water dough kneading slice egg drop seed box gear hammer croissant cake cup teapot pot bottle apple fish cat dog bird flower leaf plant tree house shop bicycle boat car book pencil letter camera guitar lamp clock key scissors yarn mountain sun moon cloud heart star wheat bowl oven milk glass pizza bee rocket train plane shirt shoe gift umbrella laptop phone dumbbell paw`. If you draw well, or need another: a plain SVG of your own, then `Looks.sketch('svg')`.

```html
<style>
  body { margin: 0; background: #fbf7ec; color: #26334a; font: 17px/1.5 Charter, "Iowan Old Style", Georgia, serif; }
  main { max-width: 920px; margin: auto; padding: 48px 24px; } h1 { font-size: clamp(36px, 7vw, 64px); line-height: 1.05; margin: 0; }
  .top { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr)); gap: 32px; align-items: center; } .top button { justify-self: start; }
  ul { list-style: none; padding: 0; margin: 48px 0 0; display: grid; gap: 20px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr)); } li { padding: 20px; }
  button { font: inherit; font-weight: 600; color: inherit; background: none; border: 0; padding: 14px 28px; margin-top: 24px; cursor: pointer; } button:active { transform: scale(.97); }
</style>
<main><section class="top"><div><h1>Saturday is <span class="mark">jam day</span></h1><p>Bring a jar with a lid that still fits. We bring the plums and the big pot.</p><button>Keep me a jar</button></div><div id="pic"></div></section>
  <ul><li><strong>Plums</strong><br>Four kilos, still warm</li><li><strong>Sugar</strong><br>Half their weight</li><li><strong>Jars</strong><br>Eleven, one with a chip</li></ul></main>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  Looks.sketch('#pic', { of: 'pot', fill: '#7b4b75', accent: '#c9d3cf' });
  Looks.ink('li');
  Looks.ink('.mark', { as: 'underline', colour: '#c8452d', width: 3 });
  Looks.ink('button', { fill: '#f2c14e' });
</script>
```

## In a Code session

A shadcn project: put `"@looseleaf": "https://kevintngo.github.io/looseleaf/r/{name}.json"` under `registries` in `components.json`, then
`npx shadcn@latest add @looseleaf/button`. The parts keep shadcn's names and props; wrap the app in `InkProvider` from `@/lib/ink/react`.
`@looseleaf/looseleaf` brings everything and **overwrites the project's colour tokens**: ask before that one.
