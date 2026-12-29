---
triggers: ascii art, ascii animation, ascii banner, ascii look, ascii style, ascii.rest, made of characters, made of text characters, terminal look, terminal style, terminal aesthetic, text-mode, text mode art, readme banner, cli splash
---
# ascii: pictures out of characters

After ascii.rest by bas3line, github.com/bas3line/ascii (MIT). The recipe is Primnox's own.

**Take it for** developer tools, READMEs, plain quiet pages, a splash in a terminal. **Not for** a page whose type is not monospaced
anywhere: it looks pasted in.

- **Light picks the character.** From nothing to full: `` .:-=+*#%@`` on a dark ground, turned round on a light one. Better: characters from the subject's own world (digits for money, notes for
  music, `{ } / ;` for code), sorted from thin to dense.
- **It is lit from one side.** Shape comes from shade; an outline of slashes is clip art.
- **Cells are twice as tall as wide.** Squeeze by that or circles are eggs. `line-height: 1`, one mono stack, no letter spacing.
- **8 to 15 pictures a second.** At 60 it boils. Colour: one ink, one accent at most.
- 60 to 100 columns, fewer on a phone, never smaller than 7px. To a screen reader it is one picture with a name.

## In an artifact

`shade(x, y, t)` gives light from 0 to 1 at a point, y up, the middle at 0. Change the shape there, and the ramp.

```html
<style>
  .tty { background: #0f1b1a; color: #e8dfc4; padding: 24px; font: 14px/1.5 ui-monospace, "Cascadia Code", Menlo, Consolas, monospace; overflow: hidden; }
  .tty pre { margin: 0; width: max-content; line-height: 1; font-family: inherit; user-select: none; } .tty p { margin: 16px 0 0; max-width: 60ch; }
</style>
<section class="tty" id="light"><pre role="img" aria-label="A lighthouse at night in characters, its beam turning over the sea"></pre><p>keeper 2.4: tells you when a job has stopped answering. Before your customers do.</p></section>
<script>
{
  const pre = document.querySelector('#light pre'), RAMP = ' .:-=+*#%@', COLS = innerWidth < 600 ? 60 : 92, ROWS = 26, calm = matchMedia('(prefers-reduced-motion: reduce)');
  const r = rng(5), stars = Array.from({ length: 26 }, () => [Math.floor(r() * COLS), Math.floor(r() * ROWS * .6), r() * 6]), clamp = (v) => Math.max(0, Math.min(1, v));
  function shade(x, y, t) {                                   // x from -1.8 to 1.8, y from -1 to 1
    const tx = x - (COLS < 92 ? .5 : .75), wide = .09 + (.35 - y) * .045;         // the tower, wider at the foot
    if (y < .42 && y > -.52 && Math.abs(tx) < wide) return clamp(.35 + .6 * (1 - Math.abs(tx / wide + .45))) * (Math.floor((y + 2) * 5.4) % 2 ? 1 : .45);
    if (y >= .42 && y < .62 && Math.abs(tx) < .1) return 1;                 // the lamp
    if (y >= .62 && y < .8 && Math.abs(tx) < .13 - (y - .62) * .7) return .62;    // its roof
    if (y < -.42 - .16 * (tx * 1.7) ** 2 && y > -.62 && Math.abs(tx) < .55) return .5 + .2 * Math.sin(x * 40 + y * 30);   // the rock
    const a = t * .7, dx = -tx, dy = y - .52, beam = Math.cos(a), len = Math.abs(beam) * 2.7, along = dx * Math.sign(beam);
    const ray = along > 0 && along < len ? clamp(1 - Math.abs(dy - .06 * Math.sin(a) * along) / (.03 + along * .13)) * (1 - along / len) * .75 : 0;
    if (y < -.55) { const near = (-.55 - y) / .45, w = Math.sin(x * (15 - near * 8) + t * 1.3 + Math.sin(y * 19 + t) * 1.4) * Math.sin(y * 38 - t * 1.2); return clamp(w * .5 + .1 + clamp(1 - Math.abs(tx) * 1.5) * .3 + ray); }
    return ray;
  }
  function draw(t) {
    let s = '';
    for (let j = 0; j < ROWS; j++) { for (let i = 0; i < COLS; i++) {
      const v = shade((i / (COLS - 1) * 2 - 1) * 1.8, 1 - j / (ROWS - 1) * 2, t), star = v < .05 && stars.find((q) => q[0] === i && q[1] === j);
      s += star ? (Math.sin(t + star[2]) > -.6 ? '.' : ' ') : RAMP[Math.min(9, Math.floor(v * 10))]; } s += '\n'; }
    pre.textContent = s;
  }
  const fit = () => { pre.style.fontSize = '10px'; pre.style.fontSize = Math.max(6, Math.min(18, (pre.parentElement.clientWidth - 48) / pre.offsetWidth * 10)) + 'px'; };
  let t = 1.1, seen = true; new IntersectionObserver(([e]) => { seen = e.isIntersecting; }).observe(pre);
  draw(t); fit(); addEventListener('resize', fit); setInterval(() => { if (seen && !calm.matches && !document.hidden) draw(t += 1 / 12); }, 1000 / 12);
}
</script>
```

A photo works the same way: draw it small on a hidden canvas (`COLS` by `ROWS`), read each pixel's brightness, look it up in the ramp.

## In a Code session

`npm install ascii.rest`: 245 pieces. React: `import { Ascii, Banner } from 'ascii.rest/react'`, `<Ascii piece="night-coast" />`, `<Banner text="hello" font="slim" />`. Any
bundler: `import 'ascii.rest/element'`, then `<ascii-art piece="donut"></ascii-art>`. A Node CLI: `import { play, banner } from 'ascii.rest/terminal'`.
`npx ascii.rest list` prints every name: never make one up, an unknown one draws nothing. Colours are six-digit hex. **A GitHub README runs no
script**: write a light and a dark SVG into the repository with `svg()` from `ascii.rest/svg`, in a `<picture>`.
