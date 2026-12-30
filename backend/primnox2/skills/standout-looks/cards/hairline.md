---
triggers: hairline figure, hairline illustration, hairline drawing, isometric line, isometric icon, isometric icons, isometric illustration, isometric illustrations, isometric drawing, line figure, line illustration, line art illustration, empty state illustration, empty state drawing, isometric view, isometric room, isometric office, isometric city, isometric house, isometric scene, isometric style, isometric look, isometric figure, thin line drawing
---
# hairline: a calm line figure that answers the pointer

After Hairline by Lucas Marques, github.com/lucasmarkes/hairline (MIT).

**Take it for** a quiet page with one drawing: a feature, an empty state, an interface for people who build things. **Not for**
photographs' work: food, faces, places.

- **One object, one idea, one variable.** Something you could put on a desk. "What does the pointer do to it?" has a one-line answer.
- **Rest is the picture.** Before anyone touches it, it is already uneven, whole and composed, with one bright mark for the eye.
- **The stroke is the only highlight.** No fill, glow or shadow: what is chosen goes from the quiet line colour to the bright one.
- **Solids hide what is behind them.** Faces are filled with the ground colour and drawn back to front. Outline and one crease, not twelve edges.
- **The answer has an end.** Lifts and leans are clamped, so the far pose still fits its frame.
- Choosing is a long ease-out (700ms); following the pointer is a spring. Neighbours follow by their distance from it.
- Name the two features that make the thing itself. A part without any is a rounded box.
- An empty state shows a real thing holding nothing (a bare rail, an empty tray), not a sad face.

## In an artifact

`Looks.figure('#box', { of: 'library', names: […], say: […] })` draws a place in thin lines whose parts light up and lift under the pointer or the arrow keys. Ready, with their parts in order:

- `library`: Novels, Poetry, Travel, Reading table, Armchair, Lamp
- `house`: Garden, Downstairs, Front door, Upstairs, Roof, Garage
- `office`: Window, Desk, Screen, Coffee, Chair, Books, Plant, Drawers
- `city`: Library, Park, Station, Tower, Town hall
- `warehouse`: Goods in, In stock, Goods out, Lorry, Pallet

`names` calls the parts what this page calls them, `say` adds a fact to each; both in that order, and only true ones. **Take the nearest place as it is.**

```html
<style>
  body { margin: 0; background: #101211; color: #f4f1e6; font: 16px/1.5 system-ui, sans-serif; } main { max-width: 720px; margin: auto; padding: 32px 24px; } h1 { font-size: 28px; margin: 0; } p { color: #a7ada8; }
</style>
<main><h1>The new office</h1><p>Point at a thing to see whose it is.</p><figure id="room" style="margin:0"></figure></main>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  Looks.figure('#room', { of: 'office', rest: 'Desk', names: ['Window', 'Desk', 'Screen', 'Coffee'], say: ['faces the yard', 'oak, second hand', 'shared on Fridays', 'please rinse it'] });
</script>
```

**Another subject**, or numbers as heights: `Looks.figure('#box', { blocks, rest, label })`. A block is `{ at: [x, y, z], size: [wide, deep, high], name, say }`: x runs to the lower right, y to the lower left, z up;
`at` is its lowest, farthest corner. Blocks may touch and never overlap; those with one name are one thing. 8 to 30 of them: a floor, walls, then what stands on it, and a name only for what carries a fact.

```html
<style>
  body { margin: 0; background: #101211; color: #f4f1e6; font: 16px/1.5 system-ui, sans-serif; } main { max-width: 640px; margin: auto; padding: 32px 24px; } h1 { font-size: 24px; margin: 0; } p { color: #a7ada8; }
</style>
<main><h1>What we read this week</h1><p>The longer the drawer, the more pages.</p><figure id="week" style="margin:0"></figure></main>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  const pages = { Monday: 22, Tuesday: 35, Wednesday: 8, Thursday: 41, Friday: 17, Saturday: 64, Sunday: 50 };
  Looks.figure('#week', { label: 'Seven drawers, one a day', rest: 'Saturday', blocks: [
    { at: [0, 0, 0], size: [208, 112, 8] },                                                     // the base
    ...Object.entries(pages).map(([name, n], i) => ({ at: [12 + i * 27, 8, 8], size: [21, 12 + n * 1.3, 24], name, say: `${n} pages` })) ] });
</script>
```

## In a Code session

`npm i @lucasmarkes/hairline`: 33 figures with no dependencies. React: `import { Terrain } from '@lucasmarkes/hairline/react'`, `<Terrain />`. Elsewhere:
`const f = terrain(el, { play: true }); f.update({ intensity: .8 }); f.destroy()`. Among them `riffle`, `exploded`, `keyboard`, `elevator`, `laptop`, `terminal`,
`cabinet`, `branches`, `vault`, `padlock`, `router`, `query`, `drawer`, `basket`, `sieve`, `rail`. Take one because it is the subject, else draw your own.
