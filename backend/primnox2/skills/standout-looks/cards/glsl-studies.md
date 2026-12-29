---
triggers: shader, glsl, fragment shader, webgl, shadertoy, raymarching, raymarched, procedural texture, procedural background, animated background, living background, silk background, smoke effect
---
# glsl-studies: a material drawn by formula

After GLSL Studies by Gökay Aydoğan, github.com/gokayfem/glsl-studies (MIT). The recipe is Primnox's own.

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

Change `height()` and the three colours for another material. Here: heavy silk, for a tailor.

```html
<style>
  .cloth { position: relative; isolation: isolate; min-height: 460px; display: grid; align-content: end; background: #4a1220; color: #fbeee6; overflow: hidden; } .cloth canvas { position: absolute; inset: 0; width: 100%; height: 100%; z-index: -1; }
  .cloth div { padding: 96px 32px 32px; background: linear-gradient(transparent, #1d060ce0 60%); } .cloth h2 { margin: 0; font: 500 clamp(32px, 6vw, 60px)/1.05 Charter, Georgia, serif; } .cloth p { margin: 12px 0 0; font: 17px/1.5 system-ui, sans-serif; max-width: 40ch; }
</style>
<section class="cloth" id="silk"><canvas aria-hidden="true"></canvas><div><h2>Cut on the bias</h2><p>Mulberry silk, dyed in the piece, hemmed by hand in four evenings.</p></div></section>
<script>
{
  const canvas = document.querySelector('#silk canvas'), gl = canvas.getContext('webgl2', { antialias: false });
  const frag = `#version 300 es
  precision highp float; uniform vec2 size; uniform float time; out vec4 o;
  float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
  float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * f * (f * (f * 6. - 15.) + 10.); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x), f.y); }
  float height(vec2 p) {                                // the form, the folds, the small creases
    float t = time * .05; vec2 q = mat2(.82, .57, -.57, .82) * p;
    float drape = noise(q * vec2(.7, .5) + t) * 1.5, bend = noise(q * vec2(1.1, .7) + vec2(4. - t, 2.)) * 1.7;
    float fold = sin(q.x * 3.4 + bend * 3.6 + drape * 2.2 + t * 2.);
    return drape * .5 + (1. - pow(abs(fold), 1.5)) * .34 + noise(q * vec2(5.5, 1.3) + bend * 2.) * .11;
  }
  void main() {
    vec2 p = (gl_FragCoord.xy - .5 * size) / min(size.x, size.y) * 2.2, e = vec2(.012, 0); float h = height(p);
    vec3 n = normalize(vec3(h - height(p + e.xy), h - height(p + e.yx), .022)), light = normalize(vec3(-.5, .65, .6)), half_ = normalize(light + vec3(0, 0, 1));
    vec3 along = normalize(vec3(.57, .82, 0) - n * dot(n, vec3(.57, .82, 0)));       // the threads run this way: the sheen lies across them
    float lit = max(dot(n, light), 0.), th = dot(along, half_), sheen = pow(sqrt(max(1. - th * th, 0.)), 26.) * smoothstep(-.1, .6, dot(n, light));
    vec3 dark = vec3(.055, .008, .02), mid = vec3(.42, .035, .08), high = vec3(1., .62, .52);
    vec3 c = mix(dark, mid, smoothstep(.0, .85, lit) * smoothstep(-.1, .75, h)); c += mid * pow(lit, 3.) * .55 + high * sheen * .38 * smoothstep(.2, .9, h);
    c *= .96 + .08 * hash(floor(gl_FragCoord.xy));       // the grain of the threads
    o = vec4(pow(clamp(c / (1. + c * .25), 0., 1.), vec3(.4545)) + (hash(gl_FragCoord.xy) - .5) / 128., 1);
  }`;
  if (gl) {
    const make = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; }, p = gl.createProgram();
    gl.attachShader(p, make(gl.VERTEX_SHADER, '#version 300 es\nvoid main(){gl_Position=vec4(vec2(gl_VertexID<<1&2,gl_VertexID&2)*2.-1.,0,1);}')); gl.attachShader(p, make(gl.FRAGMENT_SHADER, frag)); gl.linkProgram(p); gl.useProgram(p);
    const size = gl.getUniformLocation(p, 'size'), time = gl.getUniformLocation(p, 'time');
    play(canvas, (t, w, h) => { gl.viewport(0, 0, w, h); gl.uniform2f(size, w, h); gl.uniform1f(time, t); gl.drawArrays(gl.TRIANGLES, 0, 3); }, { fps: 24, dpr: .7, start: 12 });
  } else canvas.remove();                               // the plain colour behind it stays
}
</script>
```

Nothing drawn? `gl.getShaderInfoLog(shader)` says which line. Usual reasons: `1` where `1.` is meant, a function used above where it is written.

## In a Code session

653 finished studies to learn from: `git clone https://github.com/gokayfem/glsl-studies`, then `python3 tools/studies.py source volumes/23 > study.frag`. They expect `uResolution`,
`uTime`, `uLoop`, `uLightMode` and `uCamMode`: set all of them, or the picture is black. Take one, read it, make your own; keep its MIT notice beside anything you copy.
