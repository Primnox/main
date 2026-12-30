---
triggers: map poster, city poster, map print, city map art, map art, street map poster, poster of my city, poster of the city, wedding map, route poster, run as a poster, gpx poster, strava poster, map of my run, map of my ride, map of my route, my route as a poster, map as a poster, poster of our route
---
# maptoposter: a place as a poster

After City Map Poster Generator by Ankur Gupta, github.com/originalankur/maptoposter (MIT).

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

`Looks.poster('#box', { title, under, lines, ground, ink, route })` gives a poster and `save(name)` for a PNG that prints. `lines` are `{ at: [[longitude, latitude], …], rank }`: rank 4 is the route,
0 to 3 the roads and rivers round it. **Longitude first.** The points come from the person's file (a GPX, a GeoJSON). Never draw a real place from memory: without points, ask for the file.

```html
<style>
  body { margin: 0; background: #e9e3d6; color: #1c2a33; font: 16px/1.5 system-ui, sans-serif; } main { padding: 24px; display: grid; justify-items: center; gap: 16px; } button { height: 44px; padding: 0 18px; border: 0; border-radius: 4px; background: #1c2a33; color: #fff; font: inherit; cursor: pointer; }
</style>
<main><div id="run"></div><button>Save for printing</button></main>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  // SAMPLE, not a real place: put the person's own points in.
  const loop = Array.from({ length: 121 }, (_, i) => { const a = i / 60 * Math.PI, r = .012 + .004 * Math.sin(a * 3 + 1) + .002 * Math.cos(a * 7); return [-30 + Math.cos(a) * r * 1.3, 40 + Math.sin(a) * r]; });
  const map = Looks.poster('#run', { title: 'Sample loop', under: 'Your route here', lines: [{ at: loop, rank: 4 }], ground: '#16323f', ink: '#f3e9d2', route: '#f2b134' });
  document.querySelector('button').onclick = () => map.save('sample-loop.png');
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
