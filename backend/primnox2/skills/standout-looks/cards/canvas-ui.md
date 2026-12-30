---
triggers: canvas ui, canvas-ui, fluid effect, fluid simulation, liquid effect, ripple effect, cursor effect, mouse effect, follows the cursor, reacts to the cursor, reacts to the mouse, interactive background, particle effect, particle background, particles background, moves when you touch, moves when touched, moves when i touch, reacts to touch, moves in the wind, grass in the wind, swaying grass, moving grass, field of grass, meadow that moves
---
# canvas-ui: a surface that answers the pointer

The idea is Canvas UI's, github.com/DavidHDev/canvas-ui. The kit's field is Primnox's own and holds none of its code.

**Take it for** one surface where touching is the point: a hero, a cover, an empty page, a music or water thing. **Not for** a whole
app, or behind text people read.

- **The page under it stays a page**: words can be selected, links clicked. The canvas has `pointer-events: none` and hears the pointer
  from its parent.
- **It is composed before anyone touches it**, and settles again within two seconds after.
- **It means something**: ripples for water, a field of grass, iron filings round a magnet, a crowd that makes way. Dots that flee
  the cursor for no reason are the template.
- A finger works like a mouse, and does not stop the page from scrolling.

## In an artifact: a field with springs

`Looks.field('#box', { mark, colours: [far, near], tall, petals })` puts a field behind the words of a box, with wind, a pointer that parts it and
rings where it is pressed. `mark`: `grass`, `wheat`, `flowers`, or your own thing: `(c, m, x, y) => …` draws one that stands at `m.x, m.y` with its
top at `x, y` (`m.near` 0 to 1, `m.tone` its own chance): reeds, flags, candles, boats, iron filings. The box needs its own dark or light `background`.

```html
<style>
  #meadow { min-height: 88vh; display: grid; align-content: end; padding: 32px; box-sizing: border-box; background: #12302b; color: #f3efe2; } body { margin: 0; background: #12302b; }
  h1 { font: 500 clamp(36px, 7vw, 72px)/1.05 Charter, Georgia, serif; margin: 0; max-width: 12ch; } p { font: 17px/1.5 system-ui, sans-serif; margin: 12px 0 0; max-width: 40ch; }
</style>
<section id="meadow"><h1>The long grass is back</h1><p>Forty acres, open from first light. Walk through it.</p></section>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  Looks.field('#meadow', { mark: 'grass', colours: ['#1d3a20', '#8fae4a'] });
</script>
```

## In a Code session

`npx shadcn@latest add @canvas-ui/liquid-react`: 38 effects (`liquid`, `ripple`, `cloth`, `droplets`…) for `react`, `solid`, `preact`, `vue`,
`svelte` or `vanilla`; the source lands in `components/canvasui/`. Some wrap live HTML, which needs Chrome 157 or later and falls back
elsewhere: check the fallback too. **Licence: MIT with the Commons Clause.** Fine inside a site or app. Components may not be sold or
passed on by themselves, so not in a template, a UI kit or a library: say this before adding it.
