---
triggers: pixel art, pixelart, pixel-art, pixel style, pixel look, 8-bit, 8 bit style, 8 bit look, 8 bit game, 16-bit, 16 bit style, 16 bit look, 16 bit game, retro game, game boy, gameboy, tilemap, 8bit, 16bit, pixel graphics, pixel game, retro pixel
---
# pixelcore: pixels, properly

After PixelCore by Shikhar, github.com/xikhar/pixelcore (MIT).

**Take it for** games, nostalgia, a tiny world, a mascot, a loading scene. **Not for** a whole business app in pixel type.

- **One grid.** Draw small (320 by 180 or less), enlarge by whole numbers only. One smooth line or one half pixel and it is a filter.
- **A named palette of 8 to 16 colours**, dark to light in a few ramps. Shadows turn towards blue, lights towards yellow. Snap to it at the end.
- **Groups, not dots.** Single stray pixels are dirt. Steps between shades are a checked pattern (dither), used in the sky and nowhere on faces.
- **Light has a place**, and everything is lit from there. One to three things glow.
- **Depth from layers**: back ones paler, bluer, slower.
- **It moves in whole pixels**, 8 to 12 steps a second, in a loop that closes.
- Words people must read are ordinary text beside it. Capitals of 5 by 7 are for signs in the picture.

## In an artifact

`Looks.pixels('#box', { of: 'shop', time, sign, sells, weather, colour, second })` shows a whole scene that moves. Ready: `shop house camp sea room city`.
`time` is `day`, `evening` or `night`; `weather` is `rain` or `snow`, or leave it out; `sign` is the name over the shop or in the city; `sells` is `flowers`, `bread`, `books` or `cups`;
`colour` and `second` are the page's two colours. **Take the nearest one as it is**: do not draw what is ready.

```html
<style>
  body { margin: 0; background: #14162b; color: #f2e9d0; font: 16px/1.5 ui-monospace, Menlo, Consolas, monospace; } main { padding: 32px 24px; display: grid; gap: 16px; text-align: center; } h1, p { margin: 0 auto; max-width: 46ch; }
</style>
<main><div id="shop"></div><!-- then an h1 and a sentence about this place, in ordinary text --></main>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  Looks.pixels('#shop', { of: 'shop', time: 'night', sign: 'RAMEN', sells: 'cups', colour: '#e0524d', second: '#5a8fd0' });
</script>
```

**Something else** is a drawing of yours, `Looks.pixels('#box', { w, h, colours, steps, fps }, (p, f, steps) => { … })`: step `f` of a loop, from back to front, twenty lines at most. A colour is its place in
`colours`. `p` has `box(x, y, w, h, colour)`, `art(rows, x, y, { a: colour })` (a picture in letters, `.` is empty), `text(words, x, y, colour)` (letters 3 by 5; `p.wide(words)` is how wide), `disc(x, y, r, colour)`, `line`,
`sky([top, …, bottom], from, to)`, `stars(n, colour, to, f)` and `glow(x, y, rx, ry, inner, outer)`. What moves is back where it began at the last step: use `turn`. With `of` as well, it is drawn over the scene.

```js
//                0 deep     1          2 light    3 sand     4 dark sand 5 weed    6 weed     7 orange   8 paper    9 ink
const colours = ['#12304f', '#1d5578', '#2f86a0', '#e3c88f', '#b8935a', '#1f6b52', '#4fa36b', '#f28a3c', '#fff3dc', '#14202e'];
const FISH = ['....ooo.....', 'o.ooowooo...', 'oooowooooeo.', 'oooowooooooo', 'o.ooowoooo..', '....oo......'];
Looks.pixels('#tank', { w: 160, h: 100, colours, steps: 160, fps: 10 }, (p, f, steps) => {
  const turn = f / steps * Math.PI * 2, r = Looks.rng(3);
  p.sky([2, 1, 0], 0, 86); p.box(0, 86, 160, 14, 3); for (let i = 0; i < 40; i++) p.box(r() * 160, 87 + r() * 12, 2, 1, 4);          // water, sand
  for (let i = 0; i < 9; i++) for (let y = 0; y < 14 + i * 5 % 17; y++) p.box(8 + i * 18 + Math.sin(turn * 2 + y * .3 + i) * y * .12, 87 - y, 2, 1, i % 2 ? 5 : 6);          // weed
  for (const [y, s, k] of [[22, 1, 0], [46, 1, .4], [64, 2, .7]]) p.art(FISH, (f / steps * s + k) % 1 * 190 - 20, y + Math.sin(turn * 3 + k * 9) * 3, { o: 7, w: 8, e: 9 });          // once or twice across in a loop
  for (let i = 0; i < 12; i++) { const k = (f / steps * 2 + i / 12) % 1; p.box(118 + Math.sin(k * 9 + i) * 3, 84 - k * 84, 2, 2, 8); }          // bubbles
});
```

## In a Code session

The same canvas in the project. For a game: a fixed step of 1/60 second, positions kept as fractions and rounded only when drawn, collisions on
tiles and never on pictures. `npx skills add xikhar/pixelcore` adds its longer guide and helpers (palette, dithering, normal-mapped light).
