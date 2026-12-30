---
triggers: glassmorphism, frosted glass, glass effect, glass button, glass card, glass ui, glass look, glass tab bar, glass toolbar, glass navbar, refractive glass, glass bar, see-through buttons
---
# liquid-glass: controls of glass, over something worth seeing

After Liquid Glass UI by Bilal Abdullah Gürşen, github.com/bilalgursen/liquid-glass (MIT).

**Take it for** the few controls that float over a photo, a map, a video, a coloured world. **Not for** cards on a plain page: glass over
nothing is a grey box. Never behind text people read for longer than a label.

- **There is something behind it**, with colour and edges. That is what makes it glass.
- **It bends at the rim, not in the middle.** Blur alone is frost. The centre stays clear enough to read on.
- **A thin bright edge**, brighter towards the light, and a soft neutral shadow. No coloured glow, no white wash.
- **One layer.** Glass never lies on glass. One to three pieces on a screen.
- Its label holds 4.5:1 over the brightest and the darkest part that can pass behind: tint the glass until it does.

## In an artifact

`Looks.glass('.bar', { bend, frost, tint, ink })` turns a small control into glass that bends what is behind it (where a browser can't, it is frosted). It needs a
picture under it, `position: absolute` over it, and a round corner. The picture is the page's own: a scene in SVG, a map, a cover.

```html
<style>
  body { margin: 0; font-family: system-ui, sans-serif; color: #10201f; } #harbour { position: relative; min-height: 100vh; overflow: hidden; } #harbour svg { position: absolute; inset: 0; width: 100%; height: 100%; }
  h1 { position: relative; margin: 0; padding: 32px; font: 600 clamp(34px, 6vw, 64px)/1.05 Charter, Georgia, serif; }
  .bar { position: absolute; left: 50%; bottom: 32px; translate: -50% 0; display: flex; gap: 4px; padding: 8px; border-radius: 32px; }
  .bar button { min-width: 72px; height: 48px; padding: 0 16px; border: 0; border-radius: 24px; background: none; color: inherit; font: 500 15px system-ui, sans-serif; cursor: pointer; } .bar [aria-pressed="true"] { background: rgb(255 255 255 / .75); } .bar button:focus-visible { outline: 2px solid; }
</style>
<div id="harbour"><svg viewBox="0 0 800 440" preserveAspectRatio="xMidYMid slice" role="img" aria-label="A harbour with coloured houses along the quay"><rect width="800" height="270" fill="#cfe0df"/><rect y="270" width="800" height="170" fill="#2f6f77"/><g id="quay"></g></svg>
  <h1>High water at ten</h1><div class="bar" role="group" aria-label="Show"><button aria-pressed="true">Boats</button><button aria-pressed="false">Tides</button><button aria-pressed="false">Cafés</button></div></div>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  const r = Looks.rng(12), wall = ['#d9573f', '#e9b44c', '#f1e3c4', '#3d6b8c', '#a8413b', '#7fa38a']; let art = '';
  for (let x = 0, i = 0; x < 800; i++) { const w = 56 + r() * 40, h = 60 + r() * 80; art += `<path d="M${x} 270V${270 - h}L${x + w / 2} ${244 - h}L${x + w} ${270 - h}V270Z" fill="${wall[i % 6]}"/>`; for (let a = 0; a * 34 < h - 44; a++) for (const b of [12, w - 26]) art += `<rect x="${x + b}" y="${288 - h + a * 34}" width="14" height="20" fill="#1d2f36"/>`; x += w; }
  for (let i = 0; i < 46; i++) art += `<rect x="${r() * 800}" y="${282 + r() * 150}" width="${20 + r() * 70}" height="3" fill="${i % 3 ? '#7fb3b5' : '#e9b44c'}"/>`;
  document.getElementById('quay').innerHTML = art;
  Looks.glass('.bar');
  document.querySelector('.bar').onclick = (e) => { const b = e.target.closest('button'); if (b) for (const o of b.parentElement.children) o.setAttribute('aria-pressed', String(o === b)); };
</script>
```

## In a Code session

React 19, Tailwind 4 and an `@/` alias: `npx shadcn@4.24.1 add https://liquidglass.onemorethink.dev/r/button.json`. Items: `button`, `tabs`, `tab-bar`,
`card`, `button-group`, `slider`, `switch`, `select`, `menu`, `dialog`, `toast` and more, all in `liquid-glass`. Use its files as they are:
props, `className` and `--glass-tint` only. Most need `@ui-sdk/core`, a beta: keep the versions it installs. No React: the kit.
