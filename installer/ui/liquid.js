/* The liquid. Three drops hang in the window: Primnox, and joined to it whatever comes with it. A part that is
 * left out lets go and goes grey. Installing lets them fall, and the window fills: how high it stands is how much
 * has come, each part a layer of its own colour, as thick as it is large.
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

float surface(float x, float at, float s) {
  return at + swell * (5.0 * sin(x * .0092 + t * 1.15 + s) + 3.0 * sin(x * .0211 - t * 1.6 + s * 2.0) + 1.4 * sin(x * .041 + t * 2.3));
}
float join(float a, float b, float k) { float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - h * h * k * .25; }

float field(vec2 p) {
  float d = 1e4;
  for (int i = 0; i < 3; i++) {
    vec2 q = p - drop[i].xy; float r = drop[i].z, a = atan(q.y, q.x), f = float(i);
    float wob = r * .028 * (sin(a * 2.0 + t * .9 + f * 2.0) + .7 * sin(a * 3.0 - t * 1.2 + f));
    d = join(d, length(q) - r - wob, 58.0);
  }
  return join(d, surface(p.x, level, 0.0) - p.y, 70.0);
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
  c = (c + mix(mix(layer[0], layer[1], a1), layer[2], a2) * sea) / (sum + sea);

  // Its shape: it rises from the edge and is flat further in. A small drop is round all over.
  float R = (round_ + 64.0 * sea) / (sum + sea), e = 1.5;
  vec2 g = vec2(field(p + vec2(e, 0.0)) - field(p - vec2(e, 0.0)), field(p + vec2(0.0, e)) - field(p - vec2(0.0, e))) / (2.0 * e);
  float in_ = clamp(-d / R, 0.0, 1.0), slope = (1.0 - in_) * (1.0 - in_);
  vec3 n = normalize(vec3(g * slope * 1.5, .34 + in_));
  vec3 l = normalize(vec3(-.48, -.74, .55));
  float lit = dot(n, l);
  vec3 out_ = c * mix(.56, 1.06, smoothstep(-.35, .75, lit));
  out_ += c * .35 * pow(max(0.0, dot(n, normalize(vec3(.5, .8, .3)))), 3.0);          // light that went through it
  float shine = pow(max(0.0, dot(reflect(vec3(0.0, 0.0, -1.0), n), l)), 26.0);
  out_ += vec3(1.0) * (shine * .62 + smoothstep(.52, .60, shine) * .30);
  float alpha = smoothstep(.75, -.75, d);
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
    return Object.fromEntries(['size', 'scale', 't', 'level', 'swell', 'drop', 'tint', 'seam', 'layer'].map((n) => [n, gl.getUniformLocation(p, n)]));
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
  const now = Object.fromEntries(names.map((n) => [n, { p: HANGS[n].on.slice(), v: [0, 0, 0], c: COLOURS[n].slice() }]));
  let level = 1.12;                                                         // the surface, as a share of the height from the top
  let seams = [2, 2];
  let pointer = [0, 0];
  addEventListener('pointermove', (e) => { pointer = [e.clientX / innerWidth - .5, e.clientY / innerHeight - .5]; });

  const surface = (x, y, s, t, swell) =>
    y + swell * (5 * Math.sin(x * .0092 + t * 1.15 + s) + 3 * Math.sin(x * .0211 - t * 1.6 + s * 2) + 1.4 * Math.sin(x * .041 + t * 2.3));

  function step(dt, W, H) {
    const jump = still.matches;
    names.forEach((n, i) => {
      const d = now[n];
      const [x, y, r] = has[n] ? HANGS[n].on : HANGS[n].off;
      const lean = jump || pouring ? 0 : has[n] ? 7 : 12;
      // Poured, they fall below the floor and are the first of what fills it.
      const to = pouring ? [d.p[0], H + 190 + i * 30, r] : [x * W / 900 + pointer[0] * lean, y * H / 580 + pointer[1] * lean, r];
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
    const paint = layers.map((l) => COLOURS[l.part]);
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
      gl.uniform3fv(at.layer, [0, 1, 2].flatMap((i) => (paint[i] ?? paint[0]).map((v) => v / 255)));
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    } else if (pen) {
      pen.setTransform(scale, 0, 0, scale, 0, 0);
      pen.clearRect(0, 0, W, H);
      const rgb = (c) => `rgb(${c.map(Math.round).join()})`;
      for (const n of names) { pen.fillStyle = rgb(now[n].c); pen.beginPath(); pen.arc(...now[n].p.slice(0, 2), Math.max(0, now[n].p[2]), 0, 7); pen.fill(); }
      [[y, 0], [seams[0] * H, 1.7], [seams[1] * H, 3.9]].forEach(([top, s], i) => {
        if (i && (seams[i - 1] < 0 || !paint[i])) return;
        pen.fillStyle = rgb(paint[paint.length - 1]);
        if (i === 0) wave(Math.max(top, -40), s);
      });
      // From the top layer down, each over the one above it.
      for (let i = paint.length - 2; i >= 0; i--) { pen.fillStyle = rgb(paint[i]); wave(Math.max(seams[i] * H, y), [1.7, 3.9][i]); }
      function wave(top, s) {
        pen.beginPath(); pen.moveTo(0, H);
        for (let x = 0; x <= W; x += 12) pen.lineTo(x, surface(x, top, s, t, swell));
        pen.lineTo(W, H); pen.fill();
      }
    }
    // The mark rides on Primnox's drop, and goes under with it.
    const [mx, my, mr] = now.app.p;
    mark.style.transform = `translate(${mx - 46}px, ${my - 52}px) scale(${Math.max(0, mr / 134)})`;
    mark.style.opacity = Math.max(0, Math.min(1, (H - 40 - my) / 120));
    // The words in ink show only where they are under the surface.
    if (!ink.hidden) {
      const edge = [];
      for (let x = 0; x <= W; x += 20) edge.push(`${x}px ${surface(x, y, 0, t, swell).toFixed(1)}px`);
      ink.style.clipPath = `polygon(${edge.join()}, ${W}px ${H}px, 0 ${H}px)`;
    }
    document.body.classList.toggle('under', y < 14);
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
    pour(share, inLayers) { pouring = true; full = share; if (inLayers) layers = inLayers; },
    /** Back to drops. */
    drain() { pouring = false; full = 0; },
  };
})();
