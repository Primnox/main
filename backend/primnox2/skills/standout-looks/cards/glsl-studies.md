---
triggers: shader, glsl, fragment shader, webgl, shadertoy, raymarching, raymarched, procedural texture, procedural background, animated background, living background, silk background, smoke effect, marble background, water background, smoke background, fabric background, flowing fabric, flowing silk, marble texture, silk texture, water texture, glowing embers, fire background
---
# glsl-studies: a material drawn by formula

After GLSL Studies by Gökay Aydoğan, github.com/gokayfem/glsl-studies (MIT).

**Take it for** one material or natural thing: silk, water, smoke, stone, embers, frost, wood. **Not for** a purple gradient that wobbles
behind a headline: that is the sign of a generated page.

- **Name the thing first**, then what makes it itself: silk has long folds and a sheen across them, embers glow in their cracks. "Abstract
  flow" is not a thing.
- **Three sizes of detail**: the large form, the folds, the grain. One size of noise is fog.
- **Light it.** Take the slope of your height, one light, one highlight. Flat colour bands from noise look like oil on a puddle.
- **Colours from a photo of the real thing**: two or three, one of them nearly black or nearly white.
- **The first frame is a finished picture.** Slow: a cycle of 20 seconds or more, and nothing that flashes.
- A little noise against bands. Half resolution is enough for soft things.

## In an artifact

`Looks.material('#box', { kind, colour })` puts a real material behind the words of a box: `silk`, `water`, `smoke`, `marble`, `embers`. `colour` is what it is dyed
in. For another thing write `Looks.shader('#box', code)`, where code holds `vec3 colour(vec2 uv, vec2 p, float t)`: `uv` 0 to 1, `p` with 0 in the middle, `t` seconds;
`noise(vec2)`, `fbm(vec2)` and `hash(vec2)` are there. The words need a quiet, darker ground: the gradient on `div` below.

```html
<style>
  body { margin: 0; background: #1d060c; } #silk { min-height: 100vh; display: grid; align-content: end; color: #fbeee6; } #silk div { padding: 120px 32px 32px; background: linear-gradient(transparent, #1d060ce0 60%); }
  h1 { margin: 0; font: 500 clamp(36px, 7vw, 68px)/1.05 Charter, Georgia, serif; } p { margin: 12px 0 0; font: 17px/1.5 system-ui, sans-serif; max-width: 40ch; }
</style>
<section id="silk"><div><h1>Cut on the bias</h1><p>Mulberry silk, dyed in the piece, hemmed by hand in four evenings.</p></div></section>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  Looks.material('#silk', { kind: 'silk', colour: '#a5293f' });
</script>
```

## In a Code session

653 finished studies to learn from: `git clone https://github.com/gokayfem/glsl-studies`, then `python3 tools/studies.py source volumes/23 > study.frag`. They expect `uResolution`,
`uTime`, `uLoop`, `uLightMode` and `uCamMode`: set all of them, or the picture is black. Take one, read it, make your own; keep its MIT notice beside anything you copy.
