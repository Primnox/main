---
triggers: three.js, threejs, three js, react three fiber, r3f, 3d scene, 3d website, 3d site, 3d page, 3d model viewer, 3d viewer, 3d product, 3d object, 3d hero, 3d animation, in 3d, spin it round, rotate it with the mouse
---
# three-js: an object to turn round

three.js by Ricardo Cabello and others, github.com/mrdoob/three.js (MIT). The recipe is Primnox's own and does not need it.

**Take it for** a thing worth seeing from behind: a product, a part, a building, a molecule, a globe. **Not for** a spinning blob behind a
headline, or data (a flat chart reads better).

- **Light makes it real, not polygons.** One strong light from a side, a weak one from the other, a little from the sky, and a shadow where it
  stands. An object without a shadow floats.
- **A matt material with one shiny part** beats all chrome. Two or three colours from the real thing.
- **A long lens**: 25 to 35 degrees. Wide angles make it a toy.
- **It rests at its best angle**, a three-quarter view from a little above. Drag turns it, letting go lets it glide out. It doesn't spin for ever.
- Page scrolling is never taken: a finger moving up and down scrolls, sideways turns.

## In an artifact

three.js does not load there. This draws solids by formula (`map(p)` gives the distance to the nearest surface) with light, soft shadow and
ground. Build the object in `map` from rounded boxes, cylinders and rings, and give each part its colour in `paint`.

```html
<style>
  .turn { position: relative; background: #e6ded0; color: #2a2622; } .turn canvas { display: block; width: 100%; height: min(70vh, 520px); touch-action: pan-y; cursor: grab; } .turn canvas:active { cursor: grabbing; }
  .turn div { position: absolute; left: 24px; bottom: 24px; max-width: 32ch; } .turn h2 { margin: 0; font: 600 24px/1.2 system-ui, sans-serif; } .turn p { margin: 4px 0 0; font: 15px/1.5 system-ui, sans-serif; } .turn canvas:focus-visible { outline: 3px solid #2a2622; outline-offset: -6px; }
</style>
<section class="turn" id="cup"><canvas tabindex="0" role="img" aria-label="A stoneware mug, seen from a little above. Drag or use the arrow keys to turn it."></canvas><div><h2>The office mug</h2><p>Stoneware, 330 ml. Turn it round.</p></div></section>
<script>
{
  const canvas = document.querySelector('#cup canvas'), gl = canvas.getContext('webgl2', { antialias: false });
  const frag = `#version 300 es
  precision highp float; uniform vec2 size; uniform vec2 turn; out vec4 o;
  float cyl(vec3 p, float r, float h, float e) { vec2 d = vec2(length(p.xz) - r, abs(p.y) - h) + e; return min(max(d.x, d.y), 0.) + length(max(d, 0.)) - e; }
  float ring(vec3 p, float R, float r) { return length(vec2(length(p.xy) - R, p.z)) - r; }
  float join(float a, float b, float k) { float h = max(k - abs(a - b), 0.) / k; return min(a, b) - h * h * k * .25; }
  vec2 map(vec3 p) {                                    // distance, and which part
    float wall = max(cyl(p, .62, .7, .05), -cyl(p - vec3(0, .12, 0), .54, .72, .06));
    float ear = max(ring((p - vec3(.66, .02, 0)) * vec3(1, .82, 1), .33, .075), -(length(p.xz) - .56));
    vec2 d = vec2(join(wall, ear, .1), 1.), c = vec2(cyl(p - vec3(0, .5, 0), .55, .02, .01), 2.);
    return c.x < d.x ? c : d;
  }
  vec3 paint(float part, vec3 p) { if (part > 1.5) return vec3(.12, .055, .03); return mix(vec3(.72, .27, .17), vec3(.86, .8, .7), smoothstep(-.30, -.29, p.y + .02 * sin(atan(p.z, p.x) * 5.))); }
  vec3 normal(vec3 p) { vec2 e = vec2(.0008, 0); return normalize(vec3(map(p + e.xyy).x - map(p - e.xyy).x, map(p + e.yxy).x - map(p - e.yxy).x, map(p + e.yyx).x - map(p - e.yyx).x)); }
  float shadow(vec3 p, vec3 l) { float s = 1., t = .03; for (int i = 0; i < 28; i++) { float d = map(p + l * t).x; s = min(s, 9. * d / t); t += clamp(d, .02, .2); if (s < .01 || t > 4.) break; } return clamp(s, 0., 1.); }
  void main() {
    vec2 uv = (gl_FragCoord.xy - .5 * size) / min(size.y, size.x); float a = turn.x, b = turn.y; vec3 col = vec3(0);
    vec3 eye = vec3(sin(a) * cos(b), sin(b), cos(a) * cos(b)) * 5.2, f = normalize(vec3(0, -.06, 0) - eye), r = normalize(cross(f, vec3(0, 1, 0))), u = cross(r, f);
    vec3 l1 = normalize(r * -.7 + u * .9 - f * .5), l2 = normalize(r * .9 + u * .15 - f * .2);          // the lights come with the camera
    for (int s = 0; s < 4; s++) {                       // four looks a pixel: smooth edges
      vec2 q = uv + (vec2(s & 1, s >> 1) - .5) * .5 / min(size.y, size.x); vec3 d = normalize(f * 2.35 + r * q.x + u * q.y), c = vec3(.79, .73, .63); float t = 3., part = 0.;
      for (int i = 0; i < 80; i++) { vec2 h = map(eye + d * t); if (h.x < .0008) { part = h.y; break; } t += h.x; if (t > 8.) break; }
      float g = (-.7 - eye.y) / d.y;                    // the table
      if (part > 0.) {
        vec3 p = eye + d * t, n = normal(p); float k = max(dot(n, l1), 0.) * shadow(p + n * .004, l1), near = clamp(map(p + n * .16).x / .16, .25, 1.), gloss = pow(max(dot(reflect(d, n), l1), 0.), part > 1.5 ? 60. : 34.);
        c = paint(part, p) * (k * vec3(1.18, 1.1, .98) + max(dot(n, l2), 0.) * vec3(.22, .25, .3) + (.3 + .22 * n.y) * near) + gloss * k * (part > 1.5 ? .5 : .2);
      } else if (g > 0.) { vec3 p = eye + d * g; float m = length(p.xz); c *= mix(1., .42 + .58 * shadow(p, l1), smoothstep(3.4, .8, m)) * mix(.62, 1., smoothstep(.5, .95, m)); }
      col += pow(clamp(c, 0., 1.), vec3(.4545)) * .25;
    }
    o = vec4(col, 1);
  }`;
  const make = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  if (gl) {
    const p = gl.createProgram(); gl.attachShader(p, make(gl.VERTEX_SHADER, '#version 300 es\nvoid main(){gl_Position=vec4(vec2(gl_VertexID<<1&2,gl_VertexID&2)*2.-1.,0,1);}')); gl.attachShader(p, make(gl.FRAGMENT_SHADER, frag)); gl.linkProgram(p); gl.useProgram(p);
    const at = { size: gl.getUniformLocation(p, 'size'), turn: gl.getUniformLocation(p, 'turn') }; let a = .62, b = .42, va = 0, held = 0, x0 = 0, id = 0;
    // Drawn only while it turns: a mug at rest costs nothing.
    const draw = () => { id = 0; const k = Math.min(devicePixelRatio || 1, 1.25), w = Math.round(canvas.clientWidth * k), h = Math.round(canvas.clientHeight * k); if (!w) return; if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      gl.viewport(0, 0, w, h); gl.uniform2f(at.size, w, h); gl.uniform2f(at.turn, a, b); gl.drawArrays(gl.TRIANGLES, 0, 3); if (!held && Math.abs(va) > .0004) { a += va; va *= .94; ask(); } };
    const ask = () => { if (!id) id = requestAnimationFrame(draw); }; new ResizeObserver(ask).observe(canvas);
    canvas.onpointerdown = (e) => { held = 1; va = 0; x0 = e.clientX; canvas.setPointerCapture(e.pointerId); };
    canvas.onpointermove = (e) => { if (held) { va = (x0 - e.clientX) * .009; a += va; x0 = e.clientX; ask(); } };
    canvas.onpointerup = canvas.onpointercancel = () => { held = 0; if (matchMedia('(prefers-reduced-motion: reduce)').matches) va = 0; ask(); };
    canvas.onkeydown = (e) => { const s = { ArrowLeft: -.2, ArrowRight: .2 }[e.key]; if (s) { e.preventDefault(); a += s; ask(); } };
  } else canvas.replaceWith(Object.assign(document.createElement('p'), { textContent: 'This view needs WebGL, which is switched off in this browser.', style: 'padding:24px 24px 140px' }));
}
</script>
```

## In a Code session

`npm install three` (0.188 at the time of writing). Docs written for models: threejs.org/docs/llms.txt. What goes wrong most:

- `import * as THREE from 'three'`, add-ons from `three/addons/controls/OrbitControls.js`. Never the old single-file scripts.
- `renderer.setAnimationLoop(frame)`, stopped with `null` when unseen; `setPixelRatio(Math.min(devicePixelRatio, 2))`. `THREE.Timer`, not `Clock`, which is deprecated.
- Real materials need surroundings: `scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment()).texture`, then one `DirectionalLight` with a
  shadow camera fitted to the object. Colour pictures are `SRGBColorSpace`; the rest are not.
- Many of one thing: `InstancedMesh`. Models: compressed `.glb`, under 3 MB, a still picture until it is there. Leaving: `dispose()` of geometry, material, texture, renderer.
