---
triggers: three.js, threejs, three js, react three fiber, r3f, 3d scene, 3d website, 3d site, 3d page, 3d model viewer, 3d viewer, 3d product, 3d object, 3d hero, 3d animation, in 3d, spin it round, rotate it with the mouse, 3d model, 3d version, 3d look, can turn it round, can turn it around, can rotate it, can spin it
---
# three-js: an object to turn round

three.js by Ricardo Cabello and others, github.com/mrdoob/three.js (MIT). The kit's object is Primnox's own and does not need it.

**Take it for** a thing worth seeing from behind: a product, a part, a building, a molecule, a globe. **Not for** a spinning blob behind a
headline, or data (a flat chart reads better).

- **Light makes it real, not polygons.** One strong light from a side, a weak one from the other, a little from the sky, and a shadow where it
  stands. An object without a shadow floats.
- **A matt material with one shiny part** beats all chrome. Two or three colours from the real thing.
- **A long lens**: 25 to 35 degrees. Wide angles make it a toy.
- **It rests at its best angle**, a three-quarter view from a little above. Drag turns it, letting go lets it glide out. It doesn't spin for ever.
- Page scrolling is never taken: a finger moving up and down scrolls, sideways turns.

## In an artifact

`Looks.object('#box', { of: 'mug', colour, second })` shows a thing people turn by hand or arrow keys, lit and on a table, on the colour of the page behind it. Ready: `mug teapot vase bowl bottle candle lamp chair table camera
speaker house lighthouse ring mushroom`, in two colours of yours. Use those as they are; build only what is not there.

**Another thing** is `Looks.object('#box', { label, parts: […] })`, out of simple solids: about 2 across in all, y up, 0 in the middle. Every part has `colour`, `shine` (0 to 1), and may have `at: [x, y, z]`, `turn: [degrees round x, y, z]`, `join: .1` (melts into the parts before it), `cut: true` (is taken away from them), `dip: [glaze, up to which height]`.

| `is` | needs | |
|---|---|---|
| `can` | `r`, `h`, `round` | a cylinder that stands |
| `cup` | `r`, `h`, `wall` | the same, hollow and open |
| `ball` | `r`, `squash: [x, y, z]` | |
| `box` | `size: [w, h, d]`, `round` | |
| `cone` | `r`, `h`, `top` | `top` is its radius up there |
| `ring` | `R`, `r` | stands upright: an ear, a handle |
| `rod` | `from`, `to`, `r`, `end` | a leg, a spout; `end` is its radius at `to` |
| `vase` | `outline: [[radius, height], …]` from the foot up, `wall` | whatever is turned on a wheel: a teapot, a lamp, a bottle |

Six to twelve parts. Look at the real thing and get its proportions right: that is the likeness, not the detail.

```html
<style>
  body { margin: 0; background: #e6ded0; color: #2a2622; font: 17px/1.5 system-ui, sans-serif; } main { max-width: 960px; margin: auto; padding: 24px; } h1 { margin: 0; font-size: 28px; } p { margin: 4px 0 0; }
</style>
<main><div id="mug"></div><h1>The office mug</h1><p>Stoneware, 330 ml. Turn it round.</p></main>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  Looks.object('#mug', { of: 'mug', colour: '#e2dac9', second: '#b9553a', label: 'A stoneware mug' });
  // The same from parts, for a thing that is not ready:
  // Looks.object('#mug', { label: 'A stoneware mug', parts: [
  //   { is: 'cup', r: .62, h: 1.4, wall: .08, colour: '#e2dac9', shine: .4, dip: ['#b9553a', -.3] },
  //   { is: 'ring', R: .33, r: .075, at: [.68, .02, 0], join: .1 },          // the ear melts into the cup
  //   { is: 'can', r: .54, h: 1.3, at: [0, .06, 0], cut: true } ] });         // and is cleared out of the inside
</script>
```

## In a Code session

`npm install three` (0.188 at the time of writing). Docs written for models: threejs.org/docs/llms.txt. What goes wrong most:

- `import * as THREE from 'three'`, add-ons from `three/addons/controls/OrbitControls.js`. Never the old single-file scripts.
- `renderer.setAnimationLoop(frame)`, stopped with `null` when unseen; `setPixelRatio(Math.min(devicePixelRatio, 2))`. `THREE.Timer`, not `Clock`, which is deprecated.
- Real materials need surroundings: `scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment()).texture`, then one `DirectionalLight` with a
  shadow camera fitted to the object. Colour pictures are `SRGBColorSpace`; the rest are not.
- Many of one thing: `InstancedMesh`. Models: compressed `.glb`, under 3 MB, a still picture until it is there. Leaving: `dispose()` of geometry, material, texture, renderer.
