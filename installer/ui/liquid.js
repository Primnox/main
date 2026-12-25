/* The liquid. Three drops hang in the window: Primnox, and joined to it whatever comes with it. A part that is
 * left out lets go and goes grey. Installing lets them fall, and the window fills: how high it stands is how much
 * has come, each part a layer of its own colour, as thick as it is large. What comes in from above is the download
 * itself: the stream is as thick as the line is fast, and thins away when nothing arrives. At the end the layers run
 * together into Primnox's own colour, and its mark comes up.
 *
 * Drawn by the graphics card (one shader, like the app's own in frontend/src/app/liquid/); flat, on a plain canvas,
 * where there is none. With less motion wanted it stands still and only the level changes. */
window.liquid = (() => {
  const canvas = document.getElementById('liquid');
  const mark = document.getElementById('mark');
  const ink = document.getElementById('ink');
  const still = window.matchMedia('(prefers-reduced-motion: reduce)');
  const COLOURS = { app: [142, 149, 225], mirror: [63, 184, 174], memory: [185, 140, 240], none: [92, 92, 110] };

  /* Where a drop hangs: joined to Primnox, or by itself. x, y, radius, in a window of 900 by 580. */
  const HANGS = {
    app: { on: [676, 276, 134] },
    mirror: { on: [806, 154, 70], off: [838, 98, 15] },
    memory: { on: [566, 414, 54], off: [534, 484, 13] },
  };

  const FRAGMENT = `precision highp float;
uniform vec2 size; uniform float scale, t, level, swell;
uniform vec3 drop[3]; uniform vec3 tint[3]; uniform vec2 seam; uniform vec3 layer[3];
uniform vec2 stream; uniform vec3 pours; uniform float air;                       // stream: where, how thick

float surface(float x, float at, float s) {
  float off = abs(x - stream.x);
  return at + swell * (5.0 * sin(x * .0092 + t * 1.15 + s) + 3.0 * sin(x * .0211 - t * 1.6 + s * 2.0) + 1.4 * sin(x * .041 + t * 2.3))
    + stream.y * .30 * exp(-off / 130.0) * sin(off * .062 - t * 8.0);
}
float falling(vec2 p) {
  float down = max(p.y, 0.0), w = stream.y * (.42 + .58 / sqrt(1.0 + down / 90.0));
  float x = stream.x + sin(p.y * .017 - t * 5.0) * 2.2;
  return abs(p.x - x) - w * (1.0 + .10 * sin(p.y * .045 - t * 11.0));
}
float hash(float n) { return fract(sin(n * 127.1) * 43758.5453); }
float join(float a, float b, float k) { float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - h * h * k * .25; }

float field(vec2 p) {
  float d = 1e4;
  for (int i = 0; i < 3; i++) {
    vec2 q = p - drop[i].xy; float r = drop[i].z, a = atan(q.y, q.x), f = float(i);
    float wob = r * .028 * (sin(a * 2.0 + t * .9 + f * 2.0) + .7 * sin(a * 3.0 - t * 1.2 + f));
    d = join(d, length(q) - r - wob, 58.0);
  }
  float top = surface(p.x, level, 0.0) - p.y;
  if (stream.y > .3) top = join(top, max(falling(p), p.y - level - 30.0), 46.0);
  return join(d, top, 70.0);
}

void main() {
  vec2 p = vec2(gl_FragCoord.x, size.y * scale - gl_FragCoord.y) / scale;
  float d = field(p);
  if (d > 1.0) { gl_FragColor = vec4(0.0); return; }

  // Its colour: the drops' by nearness, the pool's by layer.
  vec3 c = vec3(0.0); float sum = 0.0, round_ = 0.0;
  for (int i = 0; i < 3; i++) { float w = exp(-(length(p - drop[i].xy) - drop[i].z) / 15.0); w = min(w, 1e6); c += tint[i] * w; round_ += min(64.0, drop[i].z * .62) * w; sum += w; }
  float sea = min(exp((p.y - surface(p.x, level, 0.0)) / 12.0), 1e6);
  float a1 = smoothstep(-1.5, 1.5, surface(p.x, seam.x, 1.7) - p.y), a2 = smoothstep(-1.5, 1.5, surface(p.x, seam.y, 3.9) - p.y);
  vec3 pool = mix(mix(layer[0], layer[1], a1), layer[2], a2);
  float under = p.y - surface(p.x, level, 0.0);
  if (stream.y > .3) pool = mix(pours, pool, smoothstep(-26.0, 10.0, under));
  else under = max(under, 0.0);
  if (stream.y > .3 && under < 0.0) sea = max(sea, exp(clamp(-falling(p) / 6.0, -20.0, 10.0)));
  under = max(under, 0.0);
  // Deeper is darker, and the light that comes through the surface plays in it.
  pool *= mix(1.03, .89, smoothstep(0.0, 520.0, under));
  float x_ = p.x + under * .42;
  float shafts = .5 + .5 * sin(x_ * .011 + t * .22 + 1.3 * sin(x_ * .0047 - t * .13));
  pool *= 1.0 + .085 * shafts * shafts * exp(-under / 260.0);
  // Air that was carried under, while something is coming in.
  if (air > .01) for (int i = 0; i < 11; i++) {
    float f = float(i), r = 2.0 + 5.0 * hash(f + 3.0), life = fract(t * (.10 + .09 * hash(f)) + hash(f + 9.0));
    vec2 at = vec2(stream.x + (hash(f + 21.0) - .5) * 260.0 + 9.0 * sin(t * 1.7 + f * 2.4), mix(level + 60.0 + 210.0 * hash(f + 5.0), level, life));
    float b = length(p - at) - r * (.7 + .5 * life), here = air * smoothstep(0.0, .15, life) * (1.0 - smoothstep(.9, 1.0, life)) * step(6.0, under);
    pool = mix(pool, pool * 1.32 + .05, here * (1.0 - smoothstep(-.4, 1.2, abs(b + 1.0))) * .8);
    pool += .5 * here * (1.0 - smoothstep(0.0, 1.6, length(p - at + r * .38)));
  }
  c = (c + pool * sea) / (sum + sea);

  // Its shape: it rises from the edge and is flat further in. A small drop is round all over.
  float R = (round_ + 64.0 * sea) / (sum + sea), e = 1.5;
  if (stream.y > .3) R = mix(min(R, stream.y * .62), R, smoothstep(-34.0, 6.0, p.y - surface(p.x, level, 0.0)));   // a thread is round too
  vec2 g = vec2(field(p + vec2(e, 0.0)) - field(p - vec2(e, 0.0)), field(p + vec2(0.0, e)) - field(p - vec2(0.0, e))) / (2.0 * e);
  float in_ = clamp(-d / R, 0.0, 1.0), slope = (1.0 - in_) * (1.0 - in_);
  vec3 n = normalize(vec3(g * slope * 1.5, .34 + in_));
  // Right where the stream lands the two sides of it meet in a crease: smooth water there.
  float landing = stream.y > .3 ? max(smoothstep(16.0, 110.0, abs(p.x - stream.x)), 1.0 - smoothstep(-95.0, -25.0, p.y - level)) : 1.0;
  n = normalize(mix(vec3(0.0, 0.0, 1.0), n, landing));
  vec3 l = normalize(vec3(-.48, -.74, .55));
  float lit = dot(n, l);
  vec3 out_ = c * mix(.52, 1.0, smoothstep(-.45, .50, lit));
  float edge = 1.0 - n.z;
  // Light that went through it and gathers on the far side, the way it does in a glass.
  out_ += c * .55 * pow(max(0.0, dot(n, normalize(vec3(.52, .78, .28)))), 2.8);
  // One lamp to the upper left, soft at its edge, and a thin rim opposite it: what makes it wet and not plastic.
  vec3 e_ = reflect(vec3(0.0, 0.0, -1.0), n);
  float shine = pow(max(0.0, dot(e_, l)), 30.0);
  float calmer = mix(1.0, .45, clamp(sea / (sum + sea), 0.0, 1.0));                  // on open water less of it
  out_ += vec3(1.0) * (shine * .45 + smoothstep(.34, .66, shine) * .50) * calmer * landing;
  out_ += mix(c, vec3(1.0), .55) * pow(edge, 2.6) * .30 * smoothstep(.1, .9, dot(normalize(n.xy + 1e-4), vec2(.55, .83)));
  float alpha = 1.0 - smoothstep(-.75, .75, d);
  gl_FragColor = vec4(min(out_, 1.0) * alpha, alpha);
}`;

  let gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: true, antialias: false });
  let at = null;
  function build() {
    const shader = (kind, code) => {
      const s = gl.createShader(kind);
      gl.shaderSource(s, code);
      gl.compileShader(s);
      return s;
    };
    const p = gl.createProgram();
    gl.attachShader(p, shader(gl.VERTEX_SHADER, 'attribute vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }'));
    gl.attachShader(p, shader(gl.FRAGMENT_SHADER, FRAGMENT));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return null;
    gl.useProgram(p);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.bindAttribLocation(p, 0, 'a');
    gl.vertexAttribPointer(gl.getAttribLocation(p, 'a'), 2, gl.FLOAT, false, 0, 0);
    return Object.fromEntries(['size', 'scale', 't', 'level', 'swell', 'drop', 'tint', 'seam', 'layer', 'stream', 'pours', 'air'].map((n) => [n, gl.getUniformLocation(p, n)]));
  }
  if (gl) at = build();
  // The card can be taken away, by a driver that restarts: build it again when it is back.
  canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); at = null; });
  canvas.addEventListener('webglcontextrestored', () => { at = build(); });
  const pen = gl && at ? null : (gl ? document.createElement('canvas') : canvas).getContext('2d');

  const names = ['app', 'mirror', 'memory'];
  const has = { app: true, mirror: true, memory: true };
  let pouring = false;
  let full = 0;                                                             // how much of the window is full, 0 to 1
  let layers = [{ part: 'app', to: 1 }];                                    // from the floor up, each to a share of the height
  // They come in from above as one, and the parts grow out of it.
  const now = Object.fromEntries(names.map((n) => [n, { p: [676, -190, n === 'app' ? 96 : 30], v: [0, 0, 0], c: COLOURS[n].slice() }]));
  const GROWS = { app: 0, mirror: .62, memory: .82 };
  let age = 0;
  let near = null;                                                          // the part that is pointed at
  let rate = 0;                                                             // how fast it comes, 0 to 1
  let flow = 0;
  let calm = 0;                                                             // 1: all there, in one colour
  let ready = false;
  let pours = COLOURS.app.slice();
  const POURS_AT = 700;
  let level = 1.12;                                                         // the surface, as a share of the height from the top
  let seams = [2, 2];
  let pointer = [0, 0];
  addEventListener('pointermove', (e) => { pointer = [e.clientX / innerWidth - .5, e.clientY / innerHeight - .5]; });

  const surface = (x, y, s, t, swell) => {
    const off = Math.abs(x - POURS_AT);
    return y + swell * (5 * Math.sin(x * .0092 + t * 1.15 + s) + 3 * Math.sin(x * .0211 - t * 1.6 + s * 2) + 1.4 * Math.sin(x * .041 + t * 2.3))
      + flow * .3 * Math.exp(-off / 130) * Math.sin(off * .062 - t * 8);
  };

  function step(dt, W, H) {
    const jump = still.matches;
    age += dt;
    names.forEach((n, i) => {
      const d = now[n];
      const [x, y, r] = has[n] ? HANGS[n].on : HANGS[n].off;
      const lean = jump || pouring ? 0 : has[n] ? 7 : 12;
      const unborn = !jump && !pouring && age < GROWS[n];
      const large = near === n && has[n] ? 1.09 : near === n ? 1.5 : 1;
      // Poured, they fall below the floor and are the first of what fills it.
      const to = unborn ? [now.app.p[0], now.app.p[1], 40] : pouring ? [d.p[0], H + 190 + i * 30, r] : [x * W / 900 + pointer[0] * lean, y * H / 580 + pointer[1] * lean, r * large];
      const c = has[n] ? COLOURS[n] : COLOURS.none;
      for (let k = 0; k < 3; k++) {
        if (jump) { d.p[k] = to[k]; d.v[k] = 0; d.c[k] = c[k]; continue; }
        const [stiff, damp] = pouring ? [15 - i * 3, 5.2] : [70, 11];
        d.v[k] += ((to[k] - d.p[k]) * stiff - d.v[k] * damp) * dt;
        d.p[k] += d.v[k] * dt;
        d.c[k] += (c[k] - d.c[k]) * (1 - Math.exp(-dt * 9));
      }
    });
    const want = pouring ? 1 - full : 1.14;
    const ease = jump ? 1 : 1 - Math.exp(-dt * 2.6);
    level += (want - level) * ease;
    const slow = (k) => (jump ? 1 : 1 - Math.exp(-dt * k));
    flow += ((pouring && !ready && !jump ? rate * 17 : 0) - flow) * slow(3);
    calm += ((ready ? 1 : 0) - calm) * slow(ready && level > .02 ? .4 : 1.9);
    // The stream has the colour of what is coming: the layer that is being filled.
    const filling = layers.find((l) => full < l.to - 1e-6) ?? layers[layers.length - 1];
    pours = pours.map((v, k) => v + (COLOURS[filling.part][k] - v) * slow(5));
    // A seam above the surface isn't seen; where there is no such layer it stays there.
    seams = [0, 1].map((i) => (layers[i + 1] ? 1 - layers[i].to : -1));
  }

  function draw(t, W, H) {
    const scale = Math.min(2, devicePixelRatio || 1);
    const [w, h] = [Math.round(W * scale), Math.round(H * scale)];
    if (canvas.width !== w || canvas.height !== h) [canvas.width, canvas.height] = [w, h];
    // Full to the brim it is still: nothing should move behind words that are being read.
    const swell = still.matches ? .8 : 1 + Math.min(.6, Math.abs((pouring ? 1 - full : 1.14) - level) * 4);
    const y = level < .004 ? -40 : level * H;
    const paint = layers.map((l) => COLOURS[l.part].map((v, k) => v + (COLOURS.app[k] - v) * calm));
    if (at) {
      gl.viewport(0, 0, w, h);
      gl.uniform2f(at.size, W, H);
      gl.uniform1f(at.scale, scale);
      gl.uniform1f(at.t, t);
      gl.uniform1f(at.level, y);
      gl.uniform1f(at.swell, swell);
      gl.uniform3fv(at.drop, names.flatMap((n) => now[n].p));
      gl.uniform3fv(at.tint, names.flatMap((n) => now[n].c.map((v) => v / 255)));
      gl.uniform2f(at.seam, seams[0] < 0 ? -9999 : seams[0] * H, seams[1] < 0 ? -9999 : seams[1] * H);
      gl.uniform2f(at.stream, POURS_AT * W / 900, flow);
      gl.uniform3fv(at.pours, pours.map((v) => v / 255));
      gl.uniform1f(at.air, Math.min(1, flow / 9));
      gl.uniform3fv(at.layer, [0, 1, 2].flatMap((i) => (paint[i] ?? paint[0]).map((v) => v / 255)));
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    } else if (pen) {
      pen.setTransform(scale, 0, 0, scale, 0, 0);
      pen.clearRect(0, 0, W, H);
      if (flow > .3) { pen.fillStyle = `rgb(${pours.map(Math.round).join()})`; pen.fillRect(POURS_AT * W / 900 - flow / 2, 0, flow, Math.max(0, y + 10)); }
      const rgb = (c) => `rgb(${c.map(Math.round).join()})`;
      for (const n of names) { pen.fillStyle = rgb(now[n].c); pen.beginPath(); pen.arc(...now[n].p.slice(0, 2), Math.max(0, now[n].p[2]), 0, 7); pen.fill(); }
      [[y, 0], [seams[0] * H, 1.7], [seams[1] * H, 3.9]].forEach(([top, s], i) => {
        if (i && (seams[i - 1] < 0 || !paint[i])) return;
        pen.fillStyle = rgb(paint[paint.length - 1]);
        if (i === 0) wave(Math.max(top, -40), s);
      });
      // From the top layer down, each over the one above it.
      for (let i = paint.length - 2; i >= 0; i--) { pen.fillStyle = rgb(paint[i]); wave(seams[i] * H, [1.7, 3.9][i]); }
      function wave(top, s) {
        pen.beginPath(); pen.moveTo(0, H);
        for (let x = 0; x <= W; x += 12) pen.lineTo(x, Math.max(surface(x, top, s, t, swell), surface(x, y, 0, t, swell)));   // none stands above the surface
        pen.lineTo(W, H); pen.fill();
      }
    }
    // The mark rides on Primnox's drop, and goes under with it.
    if (calm > .02 && ready) {
      // All there: it comes up from the deep, large, and rests.
      const up = (1 - calm) * (1 - calm) * 150;
      mark.style.transform = `translate(${W * .755 - 115}px, ${H * .47 - 134 + up + (still.matches ? 0 : 4 * Math.sin(t * .9))}px)`;
      mark.style.opacity = Math.max(0, (calm - .25) / .75);
    } else {
      const [mx, my, mr] = now.app.p;
      mark.style.transform = `translate(${mx - 115}px, ${my - 134}px) scale(${Math.max(0, mr / 134) * .4})`;
      mark.style.opacity = pouring && level < .6 ? 0 : Math.max(0, Math.min(1, (H - 40 - my) / 120));
    }
    // What can be pressed goes where its drop goes.
    for (const [n, el] of Object.entries(touch)) {
      const [x, y2, r] = now[n].p;
      const size = Math.max(44, r * 1.7);
      el.style.transform = `translate(${x - size / 2}px, ${y2 - size / 2}px)`;
      el.style.width = el.style.height = `${size}px`;
      el.style.visibility = pouring ? 'hidden' : 'visible';
    }
    // The words in ink show only where they are under the surface.
    if (!ink.hidden) {
      const edge = [];
      for (let x = 0; x <= W; x += 20) edge.push(`${x}px ${surface(x, y, 0, t, swell).toFixed(1)}px`);
      ink.style.clipPath = `polygon(${edge.join()}, ${W}px ${H}px, 0 ${H}px)`;
    }
    document.body.classList.toggle('under', y < 14);
  }

  const touch = Object.fromEntries([...document.querySelectorAll('.touch')].map((el) => [el.htmlFor, el]));
  for (const el of document.querySelectorAll('.touch, .part')) {
    const part = el.htmlFor || el.querySelector('input').id;
    el.addEventListener('pointerenter', () => { near = part; });
    el.addEventListener('pointerleave', () => { if (near === part) near = null; });
  }

  let last = 0;
  function frame(ms) {
    const dt = Math.min(.04, (ms - last) / 1000 || 0);
    last = ms;
    const [W, H] = [innerWidth, innerHeight];
    if (W && H) {
      step(dt / 2, W, H);
      step(dt / 2, W, H);
      draw(still.matches ? 1.3 : ms / 1000, W, H);
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);

  return {
    /** A part comes with Primnox, or doesn't. */
    choose(part, wanted) { has[part] = wanted; },
    /** The window holds this much, 0 to 1, in these layers from the floor up. */
    pour(share, inLayers) { pouring = true; ready = false; full = share; if (inLayers) layers = inLayers; },
    /** How fast it is coming, 0 (not at all) to 1. */
    stream(speed) { rate = speed; },
    /** All there: full to the brim, and one. */
    done() { pouring = true; ready = true; full = 1; rate = 0; },
    /** Back to drops. */
    drain() { pouring = false; ready = false; full = 0; rate = 0; },
  };
})();
