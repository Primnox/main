---
triggers: map poster, city poster, map print, city map art, map art, street map poster, poster of my city, poster of the city, wedding map, route poster, run as a poster, gpx poster, strava poster
---
# maptoposter: a place as a poster

After City Map Poster Generator by Ankur Gupta, github.com/originalankur/maptoposter (MIT). The recipe is Primnox's own.

**Take it for** a city somebody loves, a wedding, a run, a move. **Not for** finding the way.

- **Only real lines.** Never draw streets from imagination and call them a city: people know theirs. With no map data, say so and offer
  a route file (GPX, GeoJSON), a Code session, or a plainly invented place with an invented name.
- **Roads by rank**: motorway thick to residential hair-thin, about 6 to 1, and each rank a step nearer the ground colour.
- **One ground, one ink, water and parks a step from the ground.** Five colours at most.
- **The words are small and sure**: the name in wide capitals, a thin rule, the country, the coordinates. The bottom sixth is theirs, the
  map fades out above it.
- **How far to look decides the picture**: 4 to 6 km for an old centre, 8 to 12 for a city, 15 to 20 for a very large one.
- Map data from OpenStreetMap needs "© OpenStreetMap contributors" on the print. Keep it.

## In an artifact: from the person's own data

`lines` are lists of `[longitude, latitude]` with a rank from 0 (thin) to 4. Fill them from their GPX or GeoJSON. `Save` makes a print of 2,400 by 3,200.

```html
<style>
  .poster { background: #e9e3d6; padding: 24px; display: grid; justify-items: center; gap: 16px; font: 15px/1.5 system-ui, sans-serif; color: #1c2a33; }
  .poster canvas { width: min(100%, 480px); aspect-ratio: 3 / 4; box-shadow: 0 12px 32px rgb(28 42 51 / .25); } .poster button { height: 44px; padding: 0 18px; border: 0; border-radius: 4px; background: #1c2a33; color: #fff; font: inherit; cursor: pointer; }
</style>
<section class="poster" id="run"><canvas role="img" aria-label="A route drawn as a poster"></canvas><button>Save for printing</button></section>
<script>
{
  // SAMPLE, not a real place: replace all three with the person's own.
  const name = 'Sample loop', under = 'Put your route here', lines = [
    { rank: 4, at: Array.from({ length: 121 }, (_, i) => { const a = i / 120 * Math.PI * 2, r = .012 + .004 * Math.sin(a * 3 + 1) + .002 * Math.cos(a * 7); return [-30 + Math.cos(a) * r * 1.3, 40 + Math.sin(a) * r]; }) },
    ...[-.010, -.004, .003, .009].map((d, k) => ({ rank: k % 2, at: Array.from({ length: 30 }, (_, i) => [-30.021 + i * .00145, 40 + d + Math.sin(i * .3 + k) * .0012]) })) ];
  const T = { ground: '#16323f', ink: '#f3e9d2', roads: ['#35525e', '#4d6b75', '#7f979b', '#b9c3bb', '#f2b134'], wide: [.8, 1.3, 2.2, 3.4, 5] };
  const root = document.getElementById('run'), canvas = root.querySelector('canvas');
  function paint(canvas, W, H) {
    canvas.width = W; canvas.height = H; const c = canvas.getContext('2d'), u = W / 480, all = lines.flatMap((l) => l.at);
    const lon = all.map((p) => p[0]), lat = all.map((p) => p[1]), min = (a) => a.reduce((x, y) => Math.min(x, y)), max = (a) => a.reduce((x, y) => Math.max(x, y));
    const cx = (min(lon) + max(lon)) / 2, cy = (min(lat) + max(lat)) / 2, squeeze = Math.cos(cy * Math.PI / 180);      // a degree east is shorter than a degree north
    const k = Math.min(W * .8 / ((max(lon) - min(lon)) * squeeze || 1e-6), H * .66 / (max(lat) - min(lat) || 1e-6)), at = ([a, b]) => [W / 2 + (a - cx) * squeeze * k, H * .43 - (b - cy) * k];
    c.fillStyle = T.ground; c.fillRect(0, 0, W, H); c.lineJoin = c.lineCap = 'round';
    for (const l of [...lines].sort((a, b) => a.rank - b.rank)) { c.beginPath(); l.at.forEach((p, i) => c[i ? 'lineTo' : 'moveTo'](...at(p))); c.strokeStyle = T.roads[l.rank]; c.lineWidth = T.wide[l.rank] * u; c.stroke(); }
    const fade = (y0, y1) => { const g = c.createLinearGradient(0, y0, 0, y1); g.addColorStop(0, T.ground + '00'); g.addColorStop(1, T.ground); c.fillStyle = g; c.fillRect(0, Math.min(y0, y1), W, Math.abs(y1 - y0)); };
    fade(H * .7, H * .83); c.fillStyle = T.ground; c.fillRect(0, H * .83 - 1, W, H); fade(H * .12, 0);
    c.fillStyle = T.ink; c.textAlign = 'center'; const say = (s, y, size, gap, weight = 400) => { c.letterSpacing = gap * u + 'px'; c.font = `${weight} ${size * u}px "Avenir Next", "Segoe UI", system-ui, sans-serif`; while (c.measureText(s).width > W * .86 && size > 9) c.font = `${weight} ${--size * u}px "Avenir Next", "Segoe UI", system-ui, sans-serif`; c.fillText(s, W / 2 + gap * u / 2, y); };
    say(name.toUpperCase(), H * .885, 30, 9, 600); c.fillRect(W * .42, H * .905, W * .16, 1 * u); say(under, H * .935, 13, 1.5);
    say(`${Math.abs(cy).toFixed(4)}° ${cy < 0 ? 'S' : 'N'}  /  ${Math.abs(cx).toFixed(4)}° ${cx < 0 ? 'W' : 'E'}`, H * .96, 10, 1.5);
  }
  paint(canvas, 960, 1280); canvas.setAttribute('aria-label', `${name}, ${under}: its route drawn as a poster`);
  root.querySelector('button').onclick = () => { const big = document.createElement('canvas'); paint(big, 2400, 3200); big.toBlob((b) => { const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = 'poster.png'; a.click(); }); };
}
</script>
```

## In a Code session: any city

It downloads the streets from OpenStreetMap, so it needs the network, and a minute or more for a large city:

```text
git clone https://github.com/originalankur/maptoposter && cd maptoposter
uv run ./create_map_poster.py --city "Lisbon" --country "Portugal" --theme terracotta --distance 12000
```

`--list-themes` prints the 17 (`noir`, `blueprint`, `japanese_ink`, `warm_beige`…), `--display-city "東京" --font-family "Noto Sans JP"` writes the name in its own
script, `-W 8.3 -H 11.7` is A4, `-lat -long` moves the middle. The poster is a PNG at 300 dpi in `posters/`. Same name, two cities? Give the coordinates.
