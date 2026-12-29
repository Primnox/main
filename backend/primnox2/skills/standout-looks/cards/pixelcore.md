---
triggers: pixel art, pixelart, pixel-art, pixel style, pixel look, 8-bit, 8 bit style, 8 bit look, 8 bit game, 16-bit, 16 bit style, 16 bit look, 16 bit game, retro game, game boy, gameboy, tilemap
---
# pixelcore: pixels, properly

After PixelCore by Shikhar, github.com/xikhar/pixelcore (MIT). The recipe is Primnox's own.

**Take it for** games, nostalgia, a tiny world, a mascot, a loading scene. **Not for** a whole business app in pixel type.

- **One grid.** Draw small (320 by 180 or less), enlarge by whole numbers only. One smooth line or one half pixel and it is a filter.
- **A named palette of 8 to 16 colours**, dark to light in a few ramps. Shadows turn towards blue, lights towards yellow. Snap to it at the end.
- **Groups, not dots.** Single stray pixels are dirt. Steps between shades are a checked pattern (dither), used in the sky and nowhere on faces.
- **Light has a place**, and everything is lit from there. One to three things glow.
- **Depth from layers**: back ones paler, bluer, slower.
- **It moves in whole pixels**, 8 to 12 steps a second, in a loop that closes.
- Words people must read are ordinary text beside it. Capitals of 5 by 7 are for signs in the picture.

## In an artifact

All of it is drawn by code into a small canvas and blown up with `image-rendering: pixelated`.

```html
<style>
  .pix { background: #14162b; color: #f2e9d0; padding: 24px; display: grid; gap: 16px; justify-items: center; font: 16px/1.5 ui-monospace, Menlo, Consolas, monospace; } .pix .frame { width: 100%; display: grid; justify-items: center; }
  .pix canvas { image-rendering: pixelated; display: block; } .pix p { margin: 0; max-width: 46ch; text-align: center; }
</style>
<section class="pix" id="shop"><div class="frame"><canvas width="160" height="100" role="img" aria-label="A small noodle shop at night in pixel art, steam rising, the sign lit, a cat on the roof"></canvas></div><p>Open until the last train. Then one more bowl.</p></section>
<script>
{
  const cv = document.querySelector('#shop canvas'), c = cv.getContext('2d', { willReadFrequently: true }), W = 160, H = 100;
  // Night to lamp light, in order. Everything drawn is snapped to these.
  const PAL = ['#14162b', '#1f2345', '#2f3566', '#4a4f8a', '#6b4a6e', '#3a2235', '#5e3040', '#8c4a45', '#c9713f', '#f2a541', '#ffd97a', '#fff3cf', '#2f6b5e', '#e0524d'].map((h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)));
  const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5], box = (x, y, w, h, i) => { c.fillStyle = `rgb(${PAL[i]})`; c.fillRect(x | 0, y | 0, w | 0, h | 0); };
  const art = (rows, x, y, ink) => rows.forEach((row, j) => [...row].forEach((ch, i) => { if (ch !== '.') box(x + i, y + j, 1, 1, ink[ch]); }));
  const CAT = ['a...a......', 'aaaaa......', 'abaab......', 'aaaaa......', '.aaaaaaa...', '.aaaaaaaa..', '.aaaaaaaa..', '.aa.aa.aa..'], r = rng(3), stars = Array.from({ length: 34 }, () => [r() * W, r() * 46, r()]), town = Array.from({ length: 15 }, (_, i) => [i * 11 - 3, 20 + r() * 24, r()]);
  function scene(f) {                                   // f counts steps, 96 to a loop
    const turn = f / 96 * Math.PI * 2;
    for (let y = 0; y < 78; y++) for (let x = 0; x < W; x++) { const v = y / 30 + BAYER[(y & 3) * 4 + (x & 3)] / 16 - .5; box(x, y, 1, 1, Math.max(0, Math.min(2, Math.floor(v)))); }      // dithered sky
    for (const [x, y, s] of stars) if (Math.sin(turn * 2 + s * 40) > -.7) box(x, y, 1, 1, s > .8 ? 11 : 3);
    art(['..aaaa..', '.aaaaaa.', 'aaabaaaa', 'aaaaaaba', 'abaaaaaa', 'aaaaaaaa', '.aabaaa.', '..aaaa..'], 128, 9, { a: 11, b: 10 });
    for (const [x, h, s] of town) { box(x, 78 - h, 10, h, 1); for (let y = 82 - h; y < 72; y += 5) for (let k = 2; k < 8; k += 4) if ((s * 997 + y * 7 + k * 13) % 5 < 1.3) box(x + k, y, 2, 2, 8); }
    box(0, 78, W, 22, 0); for (let x = 0; x < W; x += 2) box(x, 78 + (x >> 1 & 1), 1, 1, 2);
    box(42, 44, 76, 36, 5); box(42, 44, 76, 1, 7); box(38, 38, 84, 6, 6); box(38, 38, 84, 1, 7); box(38, 43, 84, 1, 0);          // the shop and its roof
    box(48, 52, 46, 20, 9); box(49, 53, 44, 18, 10); box(48, 52, 46, 1, 8); for (const x of [59, 71, 83]) box(x, 53, 1, 18, 8);    // the lit window
    for (let i = 0; i < 6; i++) { box(46 + i * 8, 46, 8, 6, i % 2 ? 11 : 13); box(47 + i * 8, 52, 6, 1, i % 2 ? 11 : 13); }                // the awning
    const lift = Math.sin(turn * 2) > .5 ? 1 : 0; box(64, 59 + lift, 5, 5, 6); box(63, 64 + lift, 7, 7, 5); box(63, 57 + lift, 7, 2, 11); box(77, 65, 9, 1, 11); box(78, 66, 7, 3, 13); box(48, 70, 46, 3, 7);     // the cook, and a bowl
    box(98, 52, 14, 28, 6); box(99, 53, 12, 27, 7); box(100, 55, 10, 9, 9); box(108, 68, 1, 2, 10);                      // the door
    box(58, 28, 44, 11, 5); box(59, 29, 42, 9, 13); ['aa...a..a...a.aaa.a..a', 'a.a.a.a.aa.aa.a...aa.a', 'aa..aaa.a.a.a.aa..a.aa', 'a.a.a.a.a...a.a...a..a', 'a.a.a.a.a...a.aaa.a..a'].forEach((row, j) => [...row].forEach((ch, i) => { if (ch === 'a' && !(f % 48 === 40 && i > 17)) box(69 + i, 31 + j, 1, 1, 11); }));   // RAMEN, and the N flickers
    for (let i = 0; i < 9; i++) { const k = (f / 96 * 2 + i / 9) % 1, x = 81 + Math.sin(k * 7 + i) * 2.4; if (k < .8) box(x, 64 - k * 14, k < .4 ? 2 : 1, 1, 11); }                                       // steam closes with the loop
    art(CAT, 44, 30, { a: 8, b: 0 }); const tail = Math.round(Math.sin(turn * 3) * 1.4); box(53, 35, 2, 1, 8); box(55, 33 + tail, 1, 3, 8); box(56, 31 + tail, 1, 2, 9);
    for (let y = 80; y < 98; y++) for (let x = 40; x < 120; x++) { const d = Math.hypot((x - 76) / 40, (y - 79) / 17); if (d < 1 - BAYER[(y & 3) * 4 + (x & 3)] / 24 && (y + (x >> 2) + (f >> 3)) % 3) box(x, y, 1, 1, d < .45 ? 8 : 6); }       // its light on the wet street
  }
  function snap() { const d = c.getImageData(0, 0, W, H), a = d.data; for (let i = 0; i < a.length; i += 4) { let best = 1e9, k = 0; PAL.forEach((p, n) => { const q = (a[i] - p[0]) ** 2 + (a[i + 1] - p[1]) ** 2 + (a[i + 2] - p[2]) ** 2; if (q < best) { best = q; k = n; } }); [a[i], a[i + 1], a[i + 2]] = PAL[k]; } c.putImageData(d, 0, 0); }
  // Whole numbers of real pixels, whatever the screen: a blown-up pixel is never 3.4 wide.
  const fit = () => { const k = devicePixelRatio || 1, n = Math.max(1, Math.floor(Math.min(cv.parentElement.clientWidth, 960) * k / W)); cv.style.width = W * n / k + 'px'; cv.style.height = H * n / k + 'px'; };
  new ResizeObserver(fit).observe(cv.parentElement); fit();
  let f = 6, seen = true; const show = () => { scene(f); snap(); }; show(); new IntersectionObserver(([e]) => { seen = e.isIntersecting; }).observe(cv);
  const calm = matchMedia('(prefers-reduced-motion: reduce)'); setInterval(() => { if (seen && !calm.matches && !document.hidden) { f = (f + 1) % 96; show(); } }, 100);
}
</script>
```

## In a Code session

The same canvas in the project. For a game: a fixed step of 1/60 second, positions kept as fractions and rounded only when drawn, collisions on
tiles and never on pictures. `npx skills add xikhar/pixelcore` adds its longer guide and helpers (palette, dithering, normal-mapped light).
