---
triggers: glassmorphism, frosted glass, glass effect, glass button, glass card, glass ui, glass look, glass tab bar, glass toolbar, glass navbar, refractive glass
---
# liquid-glass: controls of glass, over something worth seeing

After Liquid Glass UI by Bilal Abdullah Gürşen, github.com/bilalgursen/liquid-glass (MIT). The recipe is Primnox's own.

**Take it for** the few controls that float over a photo, a map, a video, a coloured world. **Not for** cards on a plain page: glass over
nothing is a grey box. Never behind text people read for longer than a label.

- **There is something behind it**, with colour and edges. That is what makes it glass.
- **It bends at the rim, not in the middle.** Blur alone is frost. The centre stays clear enough to read on.
- **A thin bright edge**, brighter towards the light, and a soft neutral shadow. No coloured glow, no white wash.
- **One layer.** Glass never lies on glass. One to three pieces on a screen.
- Its label holds 4.5:1 over the brightest and the darkest part that can pass behind: tint the glass until it does.

## In an artifact

`lens()` draws the map of how the rim bends light and hands it to an SVG filter. Chrome, Edge and Primnox bend; others show frost.

```html
<style>
  .view { position: relative; min-height: 440px; overflow: hidden; background: #d9e4e3; }
  .view > svg { position: absolute; inset: 0; width: 100%; height: 100%; }
  .glass { position: absolute; left: 50%; bottom: 32px; translate: -50% 0; display: flex; gap: 4px; padding: 8px; border-radius: 32px; color: #10201f;
    background: rgb(255 255 255 / .42); backdrop-filter: blur(14px) saturate(1.5); -webkit-backdrop-filter: blur(14px) saturate(1.5);
    box-shadow: inset 0 1px 0 rgb(255 255 255 / .85), inset 0 0 0 1px rgb(255 255 255 / .35), 0 10px 30px rgb(16 32 31 / .22); }
  .glass button { min-width: 72px; height: 48px; padding: 0 16px; border: 0; border-radius: 24px; background: none; color: inherit; font: 500 15px system-ui, sans-serif; cursor: pointer; transition: background .2s, transform .16s; }
  .glass button[aria-pressed="true"] { background: rgb(255 255 255 / .75); } .glass button:active { transform: scale(.97); }
  .glass button:focus-visible { outline: 2px solid #10201f; }
  @media (prefers-reduced-transparency: reduce) { .glass { background: #f4f8f7; backdrop-filter: none !important; } }
</style>
<div class="view" id="harbour">
  <svg viewBox="0 0 800 440" preserveAspectRatio="xMidYMid slice" role="img" aria-label="A harbour with coloured houses along the quay"></svg>
  <div class="glass" role="group" aria-label="Show"><button aria-pressed="true">Boats</button><button aria-pressed="false">Tides</button><button aria-pressed="false">Cafés</button></div>
</div>
<script>
{
  const NS = 'http://www.w3.org/2000/svg', view = document.getElementById('harbour'), bar = view.querySelector('.glass'), art = view.querySelector('svg'), r = rng(12);
  const put = (p, tag, at) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); p.append(e); return e; };
  // Something worth bending. Yours is the person's photo, a map, the album's cover.
  put(art, 'rect', { width: 800, height: 270, fill: '#cfe0df' }); put(art, 'rect', { y: 270, width: 800, height: 170, fill: '#2f6f77' });
  const wall = ['#d9573f', '#e9b44c', '#f1e3c4', '#3d6b8c', '#a8413b', '#7fa38a'];
  for (let x = 0, i = 0; x < 800; i++) { const w = 56 + r() * 40, h = 90 + r() * 90; put(art, 'path', { d: `M${x} 270V${270 - h}L${x + w / 2} ${244 - h}L${x + w} ${270 - h}V270Z`, fill: wall[i % 6] });
    for (let a = 0; a * 34 < h - 44; a++) for (let b = 0; b < 2; b++) put(art, 'rect', { x: x + 12 + b * (w - 38), y: 288 - h + a * 34, width: 14, height: 20, fill: '#1d2f36' }); x += w; }
  for (let i = 0; i < 46; i++) put(art, 'rect', { x: r() * 800, y: 282 + r() * 150, width: 20 + r() * 70, height: 3, rx: 1.5, fill: r() < .3 ? '#e9b44c' : '#7fb3b5', opacity: .7 });

  function lens(el, { rim = 18, bend = 34, frost = 2 } = {}) {
    if (!CSS.supports('backdrop-filter', 'url(#x)') || !('chrome' in window || /Chrom/.test(navigator.userAgent))) return;
    const w = el.offsetWidth, h = el.offsetHeight, R = Math.min(parseFloat(getComputedStyle(el).borderRadius) || 0, h / 2, w / 2), id = 'lens' + w + 'x' + h;
    const m = Object.assign(document.createElement('canvas'), { width: w, height: h }), c = m.getContext('2d'), px = c.createImageData(w, h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const qx = Math.abs(x + .5 - w / 2) - (w / 2 - R), qy = Math.abs(y + .5 - h / 2) - (h / 2 - R), ox = Math.max(qx, 0), oy = Math.max(qy, 0), len = Math.hypot(ox, oy);
      const deep = R - len - Math.min(Math.max(qx, qy), 0), e = Math.max(0, 1 - deep / rim), a = deep < 0 ? 0 : 1 - Math.sqrt(1 - e * e);   // how a round edge turns light
      const nx = len ? ox / len : +(qx > qy), ny = len ? oy / len : +(qy >= qx), i = (y * w + x) * 4;
      px.data[i] = 128 - 127 * a * nx * Math.sign(x + .5 - w / 2); px.data[i + 1] = 128 - 127 * a * ny * Math.sign(y + .5 - h / 2); px.data[i + 2] = 128; px.data[i + 3] = 255;
    }
    c.putImageData(px, 0, 0); document.getElementById(id)?.closest('svg').remove();
    const holder = put(document.body, 'svg', { width: 0, height: 0, style: 'position:absolute', 'aria-hidden': 'true' });
    const f = put(holder, 'filter', { id, x: 0, y: 0, width: w, height: h, filterUnits: 'userSpaceOnUse', primitiveUnits: 'userSpaceOnUse', 'color-interpolation-filters': 'sRGB' });
    put(f, 'feImage', { href: m.toDataURL(), x: 0, y: 0, width: w, height: h, result: 'map' });
    put(f, 'feGaussianBlur', { in: 'SourceGraphic', stdDeviation: frost, result: 'soft' });
    put(f, 'feDisplacementMap', { in: 'soft', in2: 'map', scale: bend * 2, xChannelSelector: 'R', yChannelSelector: 'G' });
    el.style.backdropFilter = `url(#${id}) saturate(1.35)`;
  }
  new ResizeObserver(() => lens(bar)).observe(bar);
  bar.onclick = (e) => { const b = e.target.closest('button'); if (b) for (const o of bar.children) o.setAttribute('aria-pressed', String(o === b)); };
}
</script>
```

## In a Code session

React 19, Tailwind 4 and an `@/` alias: `npx shadcn@4.24.1 add https://liquidglass.onemorethink.dev/r/button.json`. Items: `button`, `tabs`, `tab-bar`,
`card`, `button-group`, `slider`, `switch`, `select`, `menu`, `dialog`, `toast` and more, all in `liquid-glass`. Use its files as they are:
props, `className` and `--glass-tint` only. Most need `@ui-sdk/core`, a beta: keep the versions it installs. No React: the recipe above.
