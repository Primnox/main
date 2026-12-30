---
triggers: ascii art, ascii animation, ascii banner, ascii look, ascii style, ascii.rest, made of characters, made of text characters, terminal look, terminal style, terminal aesthetic, text-mode, text mode art, readme banner, cli splash, in ascii, ascii picture, ascii drawing, out of characters, out of text characters
---
# ascii: pictures out of characters

After ascii.rest by bas3line, github.com/bas3line/ascii (MIT).

**Take it for** developer tools, READMEs, plain quiet pages, a splash in a terminal. **Not for** a page whose type is not monospaced
anywhere: it looks pasted in.

- **Light picks the character.** From nothing to full: `` .:-=+*#%@`` on a dark ground, turned round on a light one. Better: characters from the subject's own world (digits for money, notes for
  music, `{ } / ;` for code), sorted from thin to dense.
- **It is lit from one side.** Shape comes from shade; an outline of slashes is clip art.
- **Cells are twice as tall as wide.** Squeeze by that or circles are eggs. `line-height: 1`, one mono stack, no letter spacing.
- **8 to 15 pictures a second.** At 60 it boils. Colour: one ink, one accent at most.
- 60 to 100 columns, fewer on a phone, never smaller than 7px. To a screen reader it is one picture with a name.

## In an artifact

`Looks.ascii('pre', (c, w, h, t) => { … })`: paint the picture on `c` with ordinary canvas commands, white on black, and light picks the
character. Fill whole shapes and shade them with gradients; thin lines vanish. A picture on the page works too: `Looks.ascii('pre', '#photo')`.
**Not sure of your drawing? Name one**: `Looks.ascii('pre', 'cat')`, of `bread cake cup teapot bottle fish cat dog bird flower leaf tree house shop bicycle boat car book camera
guitar clock key mountain moon heart star`.
Options: `cols` 92, `rows` 26, `fps` 12, `ramp` (thin to dense).

```html
<style>
  body { margin: 0; background: #0f1b1a; color: #e8dfc4; font: 15px/1.6 ui-monospace, "Cascadia Code", Menlo, Consolas, monospace; } main { max-width: 960px; margin: auto; padding: 32px 24px; } p { max-width: 58ch; }
</style>
<main><div><pre aria-label="A lighthouse at night in characters, its beam turning over the sea"></pre></div><h1>keeper 2.4</h1><p>Tells you when a job has stopped answering. Before your customers do.</p></main>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  Looks.ascii('pre', (c, w, h, t) => {
    const x = w * .7, lamp = h * .3, sea = h * .78, side = Math.cos(t * .7);            // the beam goes round
    const beam = c.createLinearGradient(x, 0, x + side * w * .7, 0); beam.addColorStop(0, '#ccc'); beam.addColorStop(1, '#000');
    c.fillStyle = beam; c.beginPath(); c.moveTo(x, lamp - 2); c.lineTo(x + side * w * .7, lamp - h * .14); c.lineTo(x + side * w * .7, lamp + h * .14); c.lineTo(x, lamp + 2); c.fill();
    for (let i = 0; i < 5; i++) { const y = lamp + h * .06 + i * h * .085, k = 1 + i * .12, g = c.createLinearGradient(x - 14 * k, 0, x + 14 * k, 0); g.addColorStop(0, i % 2 ? '#fff' : '#888'); g.addColorStop(1, i % 2 ? '#666' : '#222'); c.fillStyle = g; c.fillRect(x - 13 * k, y, 26 * k, h * .086); }   // lit from the left
    c.fillStyle = '#fff'; c.fillRect(x - 9, lamp - 8, 18, 18); c.fillStyle = '#999'; c.beginPath(); c.moveTo(x - 14, lamp - 8); c.lineTo(x, lamp - 26); c.lineTo(x + 14, lamp - 8); c.fill();
    c.fillStyle = '#777'; c.beginPath(); c.ellipse(x, sea + 4, w * .16, h * .07, 0, 0, 7); c.fill();                          // the rock
    for (let y = sea; y < h; y += 8) for (let a = 0; a < w; a += 6) { const v = Math.sin(a * .06 + t * 1.3 + y) * Math.sin(y * .5 - t); if (v > .1) { c.fillStyle = `rgb(${v * 200} ${v * 200} ${v * 200})`; c.fillRect(a, y, 6, 8); } }
  });
</script>
```

## In a Code session

`npm install ascii.rest`: 245 pieces. React: `import { Ascii, Banner } from 'ascii.rest/react'`, `<Ascii piece="night-coast" />`, `<Banner text="hello" font="slim" />`. Any
bundler: `import 'ascii.rest/element'`, then `<ascii-art piece="donut"></ascii-art>`. A Node CLI: `import { play, banner } from 'ascii.rest/terminal'`.
`npx ascii.rest list` prints every name: never make one up, an unknown one draws nothing. Colours are six-digit hex. **A GitHub README runs no
script**: write a light and a dark SVG into the repository with `svg()` from `ascii.rest/svg`, in a `<picture>`.
