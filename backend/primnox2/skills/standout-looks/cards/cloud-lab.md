---
triggers: cloudscape, cloudy sky, sky background, animated sky, animated clouds, drifting clouds, moving clouds, volumetric clouds, realistic clouds, clouds in the background, clouds behind, realistic sky, sunset sky, stormy sky, full of clouds, clouds that move, clouds moving, clouds drifting, sky behind, sky in the background, starry sky background, night sky background, sunset background, sky at the top
---
# cloud-lab: skies

After Cloud Lab by Lovis Odin, github.com/lovisdotio/cloud-lab (MIT). The kit's sky is Primnox's own and far smaller.

**Take it for** weather, flight, travel, sleep, calm, a title over a wide view. **Not for** filling a page that lacks an idea.

- **The light is the picture.** Decide where the sun stands first. The side towards it glows, the other is blue-grey, never black. Rims are
  bright only when the sun is behind.
- **One kind of cloud**, true to its weather: heaped for a fair day, a flat grey sheet for rain, thin streaks high up for change.
- **Flat undersides, round tops.** That alone tells a cloud from cotton wool.
- **Slow.** A cloud crosses in minutes. If you see it move at once, it is too fast.
- The words stand on clear sky, and are checked against the brightest cloud that passes.

## In an artifact

`Looks.sky('#box', { hour, sun, clouds, wind })` puts a sky behind the words of a box. `hour`: `day`, `dawn`, `evening`, `storm`, `night` (a moon and stars).
`sun`: where it stands, `[across, up]` from 0 to 1, away from the words. `clouds`: 0 to 1; they gather low, so the words go at the top.

```html
<style>
  body { margin: 0; background: #7fb2de; } #sky { min-height: 100vh; padding: 48px 32px; box-sizing: border-box; color: #fff; } #sky h1 { margin: 0; font: 500 clamp(36px, 7vw, 68px)/1.05 Charter, Georgia, serif; max-width: 14ch; }
  #sky p { margin: 12px 0 0; font: 17px/1.5 system-ui, sans-serif; max-width: 36ch; }
</style>
<section id="sky"><h1>Light wind until four</h1><p>Good for the balloon, and for hanging out the sheets.</p></section>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  Looks.sky('#sky', { hour: 'day', sun: [.78, .62], clouds: .5 });
</script>
```

## In a Code session

For clouds you can fly through: `git clone https://github.com/lovisdotio/cloud-lab`, copy `engine/` (no dependencies, WebGL2) and serve it over HTTP.

```js
import { createCloudRenderer, scene, frame } from './engine/index.mjs';
const sky = scene({ cloud: 'cumulus', lighting: 'gold', seed: 4 }), r = await createCloudRenderer(canvas);
r.draw(sky, frame('cumulus', canvas.width / canvas.height), seconds);   // r.still(...) for a sharp picture, r.dispose() when leaving
```

Clouds: `cumulus`, `cumulonimbus`, `cirrus`, `lenticular`, `mammatus`, `stratocumulus`, `supercell`, `sea`. Lights: `alpine`, `silver`, `dawn`, `gold`, `ember`, `storm`, `moon`.
It is heavy: for a page that only needs a backdrop, save one `still()` and show the picture.
