---
triggers: cloudscape, cloudy sky, sky background, animated sky, animated clouds, drifting clouds, moving clouds, volumetric clouds, realistic clouds, clouds in the background, clouds behind, realistic sky, sunset sky, stormy sky
---
# cloud-lab: skies

After Cloud Lab by Lovis Odin, github.com/lovisdotio/cloud-lab (MIT). The recipe is Primnox's own and far smaller.

**Take it for** weather, flight, travel, sleep, calm, a title over a wide view. **Not for** filling a page that lacks an idea.

- **The light is the picture.** Decide where the sun stands first. The side towards it glows, the other is blue-grey, never black. Rims are
  bright only when the sun is behind.
- **One kind of cloud**, true to its weather: heaped for a fair day, a flat grey sheet for rain, thin streaks high up for change.
- **Flat undersides, round tops.** That alone tells a cloud from cotton wool.
- **Slow.** A cloud crosses in minutes. If you see it move at once, it is too fast.
- The words stand on clear sky, and are checked against the brightest cloud that passes.

## In an artifact

`sun` is where the light stands (0 to 1 across and up), `cover` how full the sky is, `deep`, `low` and `lit` the colours of the hour.

```html
<style>
  .sky { position: relative; isolation: isolate; min-height: 460px; display: grid; align-content: start; padding: 40px 32px; background: linear-gradient(#22518c, #86b1d6); color: #fff; overflow: hidden; } .sky canvas { position: absolute; inset: 0; width: 100%; height: 100%; z-index: -1; }
  .sky h2 { margin: 0; font: 500 clamp(32px, 6vw, 60px)/1.05 Charter, Georgia, serif; max-width: 14ch; } .sky p { margin: 12px 0 0; font: 17px/1.5 system-ui, sans-serif; max-width: 36ch; }
</style>
<section class="sky" id="sky"><canvas aria-hidden="true"></canvas><h2>Light wind until four</h2><p>Good for the balloon, and for hanging out the sheets.</p></section>
<script>
{
  const LOOK = { sun: [.78, .62], cover: .5, deep: [.07, .2, .42], low: [.5, .7, .87], lit: [1, .95, .86], shade: [.45, .54, .68] };
  // At evening: { sun: [.7, .18], cover: .46, deep: [.13, .14, .3], low: [.83, .47, .33], lit: [1, .74, .5], shade: [.36, .3, .43] }
  const canvas = document.querySelector('#sky canvas'), gl = canvas.getContext('webgl2', { antialias: false });
  const frag = `#version 300 es
  precision highp float; uniform vec2 size, sun; uniform float time, cover; uniform vec3 deep, low, lit, shade; out vec4 o;
  float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
  float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x), f.y); }
  float fbm(vec2 p) { float a = .5, s = 0.; for (int i = 0; i < 6; i++) { s += a * noise(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p + 7.; a *= .5; } return s; }
  // One bank of heaped cloud: its floor is flat, its top is made of bumps.
  float bank(vec2 p, float base, float big, float seed, float t) {
    float x = p.x * big + seed + t, h = (p.y - base) * big, mass = smoothstep(1. - cover - .22, 1. - cover + .3, noise(vec2(x * .55, seed)) * .7 + noise(vec2(x * 1.3, seed + 4.)) * .3);
    float top = mass * (.62 + .55 * noise(vec2(x * 1.9, seed + 9.))); if (mass < .03 || h < -.08 || h > top + .45) return 0.;      // clear sky costs nothing
    float puff = fbm(vec2(x * 2.6, h * 3.1 - t * .3) + seed);
    return smoothstep(-.02, .13, h + (puff - .5) * .1) * smoothstep(.0, .34, top - h + (puff - .52) * .85) * smoothstep(.03, .2, mass);
  }
  void main() {
    vec2 uv = gl_FragCoord.xy / size, p = vec2(uv.x * size.x / size.y, uv.y), s = vec2(sun.x * size.x / size.y, sun.y); float far = length(p - s);
    vec3 c = mix(low, deep, pow(uv.y, .8)); c += lit * (.34 * exp(-far * 3.2) + .5 * exp(-far * far * 260.));
    c = mix(c, lit, .2 * smoothstep(.52, .86, fbm(vec2(p.x * 1.1 - time * .004, p.y * 7.)))* smoothstep(.45, .9, uv.y));            // thin ice, high up
    for (int i = 0; i < 4; i++) {                       // far and small, to near and large
      float n = float(i) / 3., base = mix(.2, .02, n), big = mix(3.4, 1.15, n), seed = 13.7 * float(i) + 3., t = time * mix(.004, .012, n), d = bank(p, base, big, seed, t);
      if (d < .004) continue;
      vec2 to = normalize(s - p) * .05 / big * 2.; float thick = bank(p + to, base, big, seed, t) * .55 + bank(p + to * 2.4, base, big, seed, t) * .45, up = clamp((p.y - base) * big / .9, 0., 1.);
      vec3 body = mix(lit, shade, clamp(thick * .8 - up * .42 + .12, 0., 1.)); body += lit * (1. - d) * .5 * exp(-far * 2.2); body = mix(body, low, (1. - n) * .42);   // air between
      c = mix(c, body, d * mix(.86, .97, n));
    }
    o = vec4(pow(clamp(c, 0., 1.), vec3(.92)) + (hash(gl_FragCoord.xy) - .5) / 128., 1);
  }`;
  if (gl) {
    const make = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; }, p = gl.createProgram();
    gl.attachShader(p, make(gl.VERTEX_SHADER, '#version 300 es\nvoid main(){gl_Position=vec4(vec2(gl_VertexID<<1&2,gl_VertexID&2)*2.-1.,0,1);}')); gl.attachShader(p, make(gl.FRAGMENT_SHADER, frag)); gl.linkProgram(p); gl.useProgram(p);
    const u = (n) => gl.getUniformLocation(p, n), size = u('size'), time = u('time');
    gl.uniform2f(u('sun'), ...LOOK.sun); gl.uniform1f(u('cover'), LOOK.cover); for (const k of ['deep', 'low', 'lit', 'shade']) gl.uniform3f(u(k), ...LOOK[k]);
    play(canvas, (t, w, h) => { gl.viewport(0, 0, w, h); gl.uniform2f(size, w, h); gl.uniform1f(time, t); gl.drawArrays(gl.TRIANGLES, 0, 3); }, { fps: 20, dpr: .6, start: 40 });
  } else canvas.remove();                               // the gradient behind it stays
}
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
