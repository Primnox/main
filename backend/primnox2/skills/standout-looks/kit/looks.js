/* Primnox looks kit: the drawing behind the cards of the standout-looks skill.
 *
 * A page asks for it by the script address https://primnox.tech/kit/looks.js and Primnox writes this file into the page
 * (packages/ui artifactLibs.ts), so it works offline under the artifact CSP. A page that calls Looks and forgot the tag gets it too.
 *
 * Why a kit: the cards used to carry their drawing code, to be copied. Asked for "a page for my bakery that looks drawn by hand" on
 * 2026-12-29, a 30-billion model on a PC wrote its own page of white cards, and was still copying when it had drawn nothing at all.
 * With the drawing here, a look is a call and a few words, and the model's work goes into the subject.
 *
 * What holds for all of it: a target is a selector or an element. Less motion shows one composed still. Off the screen it sleeps.
 * A machine that can't keep up gets a coarser picture, then a still one. The same seed gives the same picture. What is wrong is
 * said in a sentence, as an error, because Primnox shows those and can mend them.
 */
(function () {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg', TAU = Math.PI * 2;
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v)), lerp = (a, b, t) => a + (b - a) * t;
  const rng = (s) => () => { s = s + 0x6D2B79F5 | 0; let x = Math.imul(s ^ s >>> 15, 1 | s); x = x + Math.imul(x ^ x >>> 7, 61 | x) ^ x; return ((x ^ x >>> 14) >>> 0) / 4294967296; };
  const el = (tag, at = {}, to, words) => { const e = document.createElementNS(NS, tag); for (const k in at) if (at[k] != null) e.setAttribute(k, at[k]); if (words != null) e.textContent = words; if (to) to.append(e); return e; };
  const round = (v) => Math.round(v * 10) / 10;

  // One mistake must not take the rest of the page with it: said out loud, and the page goes on.
  const wrong = (words) => setTimeout(() => { throw new Error(words); });
  const find = (what) => (typeof what === 'string' ? [...document.querySelectorAll(what)] : what instanceof Element ? [what] : what && what.length ? [...what] : []);
  /** Runs `go` on every element `what` names, once the page is there: a script in the head comes before what it draws on. */
  // What draws into a box. A page gives it `width: 400px` and forgets the phone, where it then ran over the edge.
  const HOLDS = new Set(['sky', 'material', 'shader', 'field', 'sketch', 'figure', 'pattern', 'poster', 'pixels', 'machine', 'drawing', 'object']);
  function on(name, what, go) {
    const run = () => { const got = find(what); if (!got.length) wrong(`Looks.${name}: nothing on the page matches ${typeof what === 'string' ? `"${what}"` : 'what it was given'}.`); got.forEach((e, i) => { try { if (HOLDS.has(name) && e !== document.body && getComputedStyle(e).maxWidth === 'none') e.style.maxWidth = '100%'; go(e, i); } catch (x) { wrong(`Looks.${name}: ${x.message}`); } }); };
    if (document.readyState === 'loading' && !find(what).length) document.addEventListener('DOMContentLoaded', run, { once: true }); else run();
  }
  /** The height a box has by the page's own rules, 0 if only what is in it makes it one. */
  const boxHeight = (e) => { const had = [...e.children]; for (const c of had) c.hidden = true; const h = e.clientHeight; for (const c of had) c.hidden = false; return h; };
  let sheet = null;
  /** The kit's own rules go before the page's, so the page's win. */
  function css(rules) { if (!sheet) { sheet = document.createElement('style'); (document.head || document.documentElement).prepend(sheet); } if (!sheet.textContent.includes(rules)) sheet.append(rules); }

  // ── Colours ────────────────────────────────────────────────────────────────
  const pen = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  /** Any CSS colour as [r, g, b], 0 to 1. */
  function rgb(c) {
    if (Array.isArray(c)) return c.some((v) => v > 1) ? c.map((v) => v / 255) : c;
    pen.fillStyle = '#010203'; pen.fillStyle = String(c); if (pen.fillStyle === '#010203') throw new Error(`"${c}" is not a colour.`);
    pen.clearRect(0, 0, 1, 1); pen.fillRect(0, 0, 1, 1); return [...pen.getImageData(0, 0, 1, 1).data].slice(0, 3).map((v) => v / 255);
  }
  const hex = (c) => '#' + rgb(c).map((v) => Math.round(clamp(v) * 255).toString(16).padStart(2, '0')).join('');
  const between = (a, b, t) => hex(rgb(a).map((v, i) => lerp(v, rgb(b)[i], t)));
  const linear = (c) => rgb(c).map((v) => (v > .04045 ? ((v + .055) / 1.055) ** 2.4 : v / 12.92));
  const light = (c) => { const [r, g, b] = linear(c); return .2126 * r + .7152 * g + .0722 * b; };
  /** Black or white, whichever can be read on it. */
  const inkOn = (c) => (light(c) > .18 ? '#14110f' : '#ffffff');
  const groundOf = (e) => { for (let n = e; n; n = n.parentElement) { const b = getComputedStyle(n).backgroundColor; if (b && !/^rgba\(.*, 0\)$|transparent/.test(b)) return hex(b); } return '#ffffff'; };

  // How red, green and blue paint throw back light, in ten bands from violet to deep red, and how the eye reads them.
  const PAINT = [[.059, .01, .01, .01, .01, .01, .541, 1, 1, 1], [.01, .01, .372, .972, 1, .988, .422, .013, .01, .01], [.974, .955, .589, .113, .01, .01, .01, .01, .01, .01]];
  const EYE = [[.05, .003, -.077, -.161, -.125, .126, .416, .467, .24, .067], [-.058, -.025, .077, .248, .38, .305, .118, -.024, -.034, -.012], [.464, .462, .18, .017, -.038, -.043, -.028, -.012, -.004, -.002]];
  /** Paint mixed on a palette: mix(['#1f3a93', 3], ['#f7c815', 5]) is a green. A colour, its parts, and how strong the pigment is. */
  function mix(...pots) {
    if (pots.length === 1 && Array.isArray(pots[0]) && Array.isArray(pots[0][0])) pots = pots[0];
    const seen = (ks) => { const back = ks.map((v) => 1 + v - Math.sqrt(v * v + 2 * v)); return EYE.map((e) => e.reduce((a, x, k) => a + x * back[k], 0)); };
    const all = pots.map((p) => (Array.isArray(p) ? p : [p])).map(([colour, parts = 1, tint = 1]) => {
      const c = linear(colour), ks = PAINT[0].map((_, k) => { const r = clamp(c[0] * PAINT[0][k] + c[1] * PAINT[1][k] + c[2] * PAINT[2][k], 1e-4); return (1 - r) ** 2 / (2 * r); });   // what it swallows against what it scatters
      return { colour, ks, off: seen(ks).map((v, i) => c[i] - v), w: (parts * tint) ** 2 * (.2126 * c[0] + .7152 * c[1] + .0722 * c[2] + 1e-4) };
    }), sum = all.reduce((n, p) => n + p.w, 0);
    if (!sum) return hex(all[0] ? all[0].colour : '#ffffff');
    const part = (of) => all.reduce((n, p) => n + of(p) * p.w / sum, 0), got = seen(PAINT[0].map((_, k) => part((p) => p.ks[k])));
    // Ten bands lose a hair of each colour. Given back, so that a paint alone is itself.
    return hex(got.map((v, i) => { v = clamp(v + part((p) => p.off[i])); return v > .0031308 ? 1.055 * v ** (1 / 2.4) - .055 : v * 12.92; }));
  }
  /** The way from one paint to another, `n` steps, both ends included. */
  const blend = (a, b, n = 9) => Array.from({ length: n }, (_, i) => mix([a, n - 1 - i], [b, i]));

  // ── The clock and the canvas ───────────────────────────────────────────────
  /** One clock for every drawing: sharp, asleep when unseen, still for less motion. draw(t, w, h, k): seconds, size in pixels, pixels per pixel. */
  function play(canvas, draw, { fps = 60, dpr = 2, start = 2 } = {}) {
    let seen = false, id = 0, last = 0, t = start, q = dpr, was = 0, late = 0, still = false;
    const paint = () => {
      const k = Math.min(devicePixelRatio || 1, q), w = Math.round(canvas.clientWidth * k), h = Math.round(canvas.clientHeight * k);
      if (!w || !h) return;
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      draw(t, w, h, k);
    };
    const tick = (now) => {
      id = 0;
      if (!seen || document.hidden || calm.matches || still) return;
      late = was && now - was > 70 ? late + 1 : Math.max(0, late - .25); was = now;
      if (late > 4) { late = 0; q *= .6; if (q < dpr * .3) { still = true; q = dpr; paint(); return; } }
      if (now - last >= 1000 / fps - 2) { t += Math.min(.1, (now - last) / 1000); last = now; paint(); }
      id = requestAnimationFrame(tick);
    };
    const wake = () => { paint(); if (!id) { last = performance.now(); was = 0; id = requestAnimationFrame(tick); } };
    new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) wake(); }).observe(canvas);
    new ResizeObserver(wake).observe(canvas);
    document.addEventListener('visibilitychange', wake); calm.addEventListener('change', wake);
    return wake;
  }
  /** Steps a model of something at a steady rate while it is seen; for less motion it runs ahead `settle` seconds and stands. */
  function run(host, step, draw, { settle = 20 } = {}) {
    const go = () => { const e = find(host)[0]; if (!e) return wrong(`Looks.run: nothing on the page matches "${host}".`); let last = 0, seen = true;
      new IntersectionObserver(([x]) => { seen = x.isIntersecting; }).observe(e); const ahead = () => { for (let i = 0; i < settle * 60; i++) step(1 / 60); draw(); }; if (calm.matches) ahead(); else draw();
      again = () => { if (calm.matches) ahead(); };
      requestAnimationFrame(function next(now) { if (seen && !calm.matches && !document.hidden) { step(Math.min(.05, (now - last) / 1000 || .016)); draw(); } last = now; requestAnimationFrame(next); }); };
    let again = () => {}; if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go, { once: true }); else go();
    return { changed: () => again() };             // call it after a control changed something, so a still figure moves on too
  }
  /** The canvas under what `host` holds, or `host` itself when it is one. */
  function under(host, tall = 440) {
    if (host instanceof HTMLCanvasElement) { host.style.display ||= 'block'; if (!host.style.width) host.style.width = '100%'; if (host.clientHeight < 160 && !host.style.height) host.style.height = tall + 'px'; return host; }
    const page = host === document.body || host === document.documentElement, c = document.createElement('canvas'), s = getComputedStyle(host);
    c.setAttribute('aria-hidden', 'true'); c.style.cssText = `position:${page ? 'fixed' : 'absolute'};inset:0;width:100%;height:100%;z-index:-1;pointer-events:none;border-radius:inherit`;
    if (s.position === 'static') host.style.position = 'relative'; host.style.isolation = 'isolate'; if (!page && host.offsetHeight < 200) host.style.minHeight = tall + 'px';
    host.prepend(c); return c;
  }

  // ── Pictures by formula ────────────────────────────────────────────────────
  const GLSL = `
  float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
  float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * f * (f * (f * 6. - 15.) + 10.); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.), f.x), f.y); }
  float fbm(vec2 p) { float a = .5, s = 0.; for (int i = 0; i < 6; i++) { s += a * noise(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p + 7.; a *= .5; } return s; }`;
  function program(canvas, frag) {
    const gl = canvas.getContext('webgl2', { antialias: false }); if (!gl) return null;
    const make = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(`the shader has a mistake: ${gl.getShaderInfoLog(s)}`); return s; };
    const p = gl.createProgram(); gl.attachShader(p, make(gl.VERTEX_SHADER, '#version 300 es\nvoid main(){gl_Position=vec4(vec2(gl_VertexID<<1&2,gl_VertexID&2)*2.-1.,0,1);}')); gl.attachShader(p, make(gl.FRAGMENT_SHADER, frag)); gl.linkProgram(p); gl.useProgram(p);
    const at = {}, u = (n) => (n in at ? at[n] : at[n] = gl.getUniformLocation(p, n));
    return { gl, set(n, v) { const l = u(n); if (l) Array.isArray(v) ? gl['uniform' + v.length + 'f'](l, ...v) : gl.uniform1f(l, v); }, draw(w, h) { gl.viewport(0, 0, w, h); this.set('size', [w, h]); gl.drawArrays(gl.TRIANGLES, 0, 3); } };
  }
  /** A picture of your own behind `host`. `code` holds `vec3 colour(vec2 uv, vec2 p, float t)`: uv from 0 to 1, p with 0 in the middle and
   *  the short side 2 long, t in seconds. hash(), noise() and fbm() are there. `values` become uniforms. */
  function shader(host, code, { values = {}, fps = 24, dpr = .8, start = 12, ground } = {}) {
    on('shader', host, (e) => {
      const canvas = under(e), names = Object.entries(values).map(([k, v]) => `uniform ${typeof v === 'number' ? 'float' : 'vec' + (typeof v === 'string' ? 3 : v.length)} ${k};`).join(' ');
      const p = program(canvas, `#version 300 es\nprecision highp float; uniform vec2 size; uniform float time; ${names} out vec4 o;${GLSL}\n${code}\nvoid main() { vec2 uv = gl_FragCoord.xy / size, p = (gl_FragCoord.xy - .5 * size) / min(size.x, size.y) * 2.; o = vec4(clamp(colour(uv, p, time), 0., 1.) + (hash(gl_FragCoord.xy) - .5) / 128., 1); }`);
      if (!p) { if (ground) e.style.background = ground; if (canvas !== e) canvas.remove(); return; }
      for (const [k, v] of Object.entries(values)) p.set(k, typeof v === 'string' ? rgb(v) : v);
      play(canvas, (t, w, h) => { p.set('time', t); p.draw(w, h); }, { fps, dpr, start });
    });
  }

  const LIT = `
  float height(vec2 p);
  vec3 slope(vec2 p, float h, float deep) { vec2 e = vec2(.012, 0); return normalize(vec3(h - height(p + e.xy), h - height(p + e.yx), deep)); }`;
  const MATERIALS = {
    silk: { mid: '#a5293f', code: `${LIT}
  float height(vec2 p) { float t = time * .05; vec2 q = mat2(.82, .57, -.57, .82) * p; float drape = noise(q * vec2(.7, .5) + t) * 1.5, bend = noise(q * vec2(1.1, .7) + vec2(4. - t, 2.)) * 1.7;
    float fold = sin(q.x * 3.4 + bend * 3.6 + drape * 2.2 + t * 2.); return drape * .5 + (1. - pow(abs(fold), 1.5)) * .34 + noise(q * vec2(5.5, 1.3) + bend * 2.) * .11; }
  vec3 colour(vec2 uv, vec2 p, float t) { p = p * 1.05 + vec2(7., 12.); float h = height(p); vec3 n = slope(p, h, .022), l = normalize(vec3(-.5, .65, .6)), half_ = normalize(l + vec3(0, 0, 1)), along = normalize(vec3(.57, .82, 0) - n * dot(n, vec3(.57, .82, 0)));
    float lit = max(dot(n, l), 0.), th = dot(along, half_), sheen = pow(sqrt(max(1. - th * th, 0.)), 26.) * smoothstep(.08, .7, dot(n, l));      // the threads run one way: the sheen lies across them
    vec3 c = mix(dark, mid, smoothstep(.0, .85, lit) * smoothstep(-.1, .75, h)); c += mid * pow(lit, 3.) * .55 + high * sheen * .3 * smoothstep(.2, .9, h);
    c *= .96 + .08 * hash(floor(gl_FragCoord.xy)); return pow(clamp(c / (1. + c * .25), 0., 1.), vec3(.4545)); }` },
    water: { mid: '#1f6f86', code: `${LIT}
  float height(vec2 p) { float t = time * .32; vec2 w = vec2(noise(p * .9 + t * .4), noise(p * .9 - t * .3 + 5.)); return .55 * noise(p * vec2(1.5, 2.6) + w * 1.6 + vec2(t, 0)) + .28 * noise(p * vec2(3.4, 6.) - w * 1.8 - vec2(t * 1.2, t * .3)) + .1 * noise(p * vec2(8., 13.) + w * 3. + t * 1.6); }
  vec3 colour(vec2 uv, vec2 p, float t) { vec2 q = vec2(p.x, p.y) * (1.25 + .9 * uv.y); float h = height(q); vec3 n = slope(q, h, .05), l = normalize(vec3(.25, .75, .55));       // the far water is finer
    float up = clamp(n.y * .5 + .5, 0., 1.), glint = pow(max(dot(n, normalize(l + vec3(0, 0, 1))), 0.), 70.);
    vec3 c = mix(dark, mid, smoothstep(.15, .85, up) * .8 + .25 * h); c += mid * smoothstep(.55, .95, up) * .5 + high * glint * .85; return pow(clamp(c / (1. + c * .2), 0., 1.), vec3(.4545)); }` },
    smoke: { mid: '#6f7785', code: `
  vec3 colour(vec2 uv, vec2 p, float t) { t *= .06; vec2 q = p * vec2(.9, .7) + vec2(0, -t * 2.2), a = vec2(fbm(q + t), fbm(q + vec2(5.2, 1.3) - t)), b = vec2(fbm(q + 2.6 * a + 1.7), fbm(q + 2.6 * a + vec2(8.3, 2.8)));
    float d = fbm(q + 2.8 * b), thick = smoothstep(.3, .62, d) * smoothstep(1.35, .25, uv.y + (a.x - .5) * .7), edge = smoothstep(-.12, .2, b.x - a.y + .06);
    vec3 c = mix(dark * .55, mid, thick * (.3 + .7 * edge)) + high * thick * thick * .3 * edge; return pow(clamp(c, 0., 1.), vec3(.4545)); }` },
    marble: { mid: '#8b8680', dark: '#3c3a39', high: '#f1ede6', code: `
  float vein(vec2 p, float w) { vec2 q = p + 1.5 * vec2(fbm(p * .8 + 3.), fbm(p * .8 + 11.)); float v = abs(noise(q * 1.15) - .5) * 2.; return smoothstep(w, 0., v) * smoothstep(.2, .75, noise(q * .7 + 9.)); }
  vec3 colour(vec2 uv, vec2 p, float t) { p = mat2(.86, .5, -.5, .86) * p; float cloud = fbm(p * 1.3 + 2.); vec2 q = p * vec2(.42, 1.15); float v = vein(q + 1.3, .085) * .9 + vein(q * 1.9 + 7., .06) * .5 + vein(q * vec2(4.2, 3.) + 15., .05) * .22; vec3 c = mix(high, mid, smoothstep(.42, .85, cloud) * .45); c = mix(c, dark, clamp(v, 0., 1.) * .8);
    float shine = smoothstep(.16, 0., abs(uv.x * .8 + uv.y * .5 - .3 - .05 * sin(t * .15))) * .035; return pow(clamp(c + shine, 0., 1.), vec3(.4545)); }` },
    embers: { mid: '#c23b12', dark: '#0d0807', high: '#ffc14a', code: `
  vec2 cells(vec2 p) { vec2 i = floor(p), f = fract(p); float a = 9., b = 9.; for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { vec2 g = vec2(x, y), o = vec2(hash(i + g), hash(i + g + 31.7)); float d = length(g + o - f); if (d < a) { b = a; a = d; } else b = min(b, d); } return vec2(b - a, a); }
  vec3 colour(vec2 uv, vec2 p, float t) { vec2 q = p * 2.4 + .45 * vec2(noise(p * 3.), noise(p * 3. + 8.)); vec2 c1 = cells(q), c2 = cells(q * 2.7 + 4.); float breath = .55 + .45 * noise(p * 1.4 + vec2(0, -t * .16)) + .12 * sin(t * .9 + noise(p * 2.) * 9.);
    float crack = smoothstep(.17, .0, c1.x) + .45 * smoothstep(.16, .0, c2.x) * smoothstep(.5, .1, c1.x), heat = clamp(crack * breath, 0., 1.4); vec3 coal = dark * (1.4 + 3.2 * fbm(q * 3.)) * (.6 + .6 * c1.y);
    vec3 c = coal + mid * pow(heat, 1.5) * 1.15 + high * pow(heat, 5.) * .8; c += mid * .1 * breath * smoothstep(.7, .1, c1.x); return pow(clamp(c, 0., 1.), vec3(.4545)); }` },
  };
  /** One real material behind `host`: silk, water, smoke, marble or embers. `colour` is what it is dyed in; the dark and the light come from it. */
  function material(host, { kind = 'silk', colour, dark, high, start = 12 } = {}) {
    const m = MATERIALS[kind]; if (!m) return wrong(`Looks.material: there is no "${kind}". There are ${Object.keys(MATERIALS).join(', ')}. For another, write a Looks.shader.`);
    try {
      const mid = linear(colour || m.mid), low = dark ? linear(dark) : !colour && m.dark ? linear(m.dark) : mid.map((v) => v * .13), top = high ? linear(high) : !colour && m.high ? linear(m.high) : mid.map((v) => lerp(v, 1, .68));
      shader(host, `uniform vec3 dark, mid, high;\n${m.code}`.replace('uniform vec3 dark, mid, high;', ''), { values: { dark: low, mid, high: top }, dpr: .7, start, ground: colour || m.mid });
    } catch (x) { wrong(`Looks.material: ${x.message}`); }
  }

  const HOURS = {
    day: { sun: [.78, .62], clouds: .5, deep: [.07, .2, .42], low: [.5, .7, .87], lit: [1, .95, .86], shade: [.45, .54, .68] },
    dawn: { sun: [.22, .2], clouds: .42, deep: [.2, .29, .48], low: [.96, .74, .62], lit: [1, .87, .74], shade: [.5, .45, .56] },
    evening: { sun: [.7, .18], clouds: .46, deep: [.13, .14, .3], low: [.83, .47, .33], lit: [1, .74, .5], shade: [.36, .3, .43] },
    storm: { sun: [.4, .95], clouds: .8, deep: [.13, .16, .2], low: [.4, .45, .48], lit: [.72, .76, .78], shade: [.17, .2, .25] },
    night: { sun: [.76, .7], clouds: .34, deep: [.012, .02, .06], low: [.06, .09, .18], lit: [.5, .57, .72], shade: [.05, .07, .13], stars: 1 },
  };
  const SKY = `
  // One bank of heaped cloud: its floor is flat, its top is made of bumps.
  float bank(vec2 p, float base, float big, float seed, float t) {
    float x = p.x * big + seed + t, h = (p.y - base) * big, mass = smoothstep(1. - clouds - .22, 1. - clouds + .3, noise(vec2(x * .55, seed)) * .7 + noise(vec2(x * 1.3, seed + 4.)) * .3);
    float top = mass * (.62 + .55 * noise(vec2(x * 1.9, seed + 9.))); if (mass < .03 || h < -.08 || h > top + .45) return 0.;      // clear sky costs nothing
    float puff = fbm(vec2(x * 2.6, h * 3.1 - t * .3) + seed);
    return smoothstep(-.02, .13, h + (puff - .5) * .1) * smoothstep(.0, .34, top - h + (puff - .52) * .85) * smoothstep(.03, .2, mass);
  }
  vec3 colour(vec2 uv, vec2 mid, float tm) {
    vec2 p = vec2(uv.x * size.x / size.y, uv.y), s = vec2(sun.x * size.x / size.y, sun.y); float far = length(p - s);
    vec3 c = mix(low, deep, pow(uv.y, .8)); c += lit * (.34 * exp(-far * 3.2) + .5 * exp(-far * far * 260.)) * mix(1., .55, stars); c += lit * smoothstep(.034, .03, far) * stars * .8;
    if (stars > 0.) { vec2 g = p * 46.; float h = hash(floor(g)); c += stars * step(.955, h) * smoothstep(.16, .0, length(fract(g) - .5 - .3 * vec2(hash(floor(g) + 3.) - .5, h - .97))) * (.5 + .5 * sin(tm * (.4 + h) + h * 90.)) * smoothstep(.1, .5, uv.y); }
    c = mix(c, lit, .2 * (1. - stars) * smoothstep(.52, .86, fbm(vec2(p.x * 1.1 - tm * .004 * wind, p.y * 7.))) * smoothstep(.45, .9, uv.y));            // thin ice, high up
    for (int i = 0; i < 4; i++) {                       // far and small, to near and large
      float n = float(i) / 3., base = mix(.2, .02, n), big = mix(3.4, 1.15, n), seed = 13.7 * float(i) + 3., t = tm * wind * mix(.004, .012, n), d = bank(p, base, big, seed, t);
      if (d < .004) continue;
      vec2 to = normalize(s - p) * .05 / big * 2.; float thick = bank(p + to, base, big, seed, t) * .55 + bank(p + to * 2.4, base, big, seed, t) * .45, up = clamp((p.y - base) * big / .9, 0., 1.);
      vec3 body = mix(lit, shade, clamp(thick * .8 - up * .42 + .12, 0., 1.)); body += lit * (1. - d) * .5 * exp(-far * 2.2); body = mix(body, low, (1. - n) * .42);   // air between
      c = mix(c, body, d * mix(.86, .97, n));
    }
    return pow(clamp(c, 0., 1.), vec3(.92));
  }`;
  /** Sky behind `host`. hour: day, dawn, evening, storm, night. sun: where it stands, [across, up] from 0 to 1. clouds: 0 to 1. */
  function sky(host, { hour = 'day', sun, clouds, wind = 1, start = 40 } = {}) {
    const h = HOURS[hour]; if (!h) return wrong(`Looks.sky: there is no hour "${hour}". There are ${Object.keys(HOURS).join(', ')}.`);
    const flat = (c) => hex(c);
    on('sky', host, (e) => { if (!(e instanceof HTMLCanvasElement)) e.style.background = `linear-gradient(${flat(h.deep)}, ${flat(h.low)})`; });
    shader(host, SKY, { values: { sun: sun || h.sun, clouds: clamp(clouds ?? h.clouds, .02, .95), wind, stars: h.stars || 0, deep: h.deep, low: h.low, lit: h.lit, shade: h.shade }, fps: 20, dpr: .6, start });
  }

  // ── A field of things with springs ─────────────────────────────────────────
  const MARKS = {
    grass(c, m, x, y) { c.lineWidth = 1 + m.near * 1.8; c.beginPath(); c.moveTo(m.x, m.y + 6); c.quadraticCurveTo(m.x, m.y - m.tall * .55, x, y); c.stroke(); },
    wheat(c, m, x, y) { MARKS.grass(c, m, x, y); const a = m.lean; for (let i = 0; i < 4; i++) { const k = 1 - i * .07; c.beginPath(); c.ellipse(lerp(m.x, x, k) + (i % 2 ? 1.6 : -1.6) * (1 + m.near), lerp(m.y, y, k), 1.1 + m.near * 1.6, 2.4 + m.near * 3, a + (i % 2 ? .4 : -.4), 0, TAU); c.fill(); } },
    flowers(c, m, x, y) { MARKS.grass(c, m, x, y); if (m.tone > .62) { c.fillStyle = m.petal; for (let i = 0; i < 5; i++) { const b = i / 5 * TAU + m.tone * 9, s = 1.2 + m.near * 3; c.beginPath(); c.arc(x + Math.cos(b) * s, y + Math.sin(b) * s, s, 0, TAU); c.fill(); } c.fillStyle = '#f6d76b'; c.beginPath(); c.arc(x, y, 1 + m.near * 1.6, 0, TAU); c.fill(); } },
  };
  /** Things that stand behind `host`'s words, lean with the wind and make way for the pointer. mark: grass, wheat, flowers, or
   *  (c, m, x, y) => … that draws one standing at m.x, m.y with its tip at x, y (m.near from 0, far, to 1; m.tone its own chance). */
  function field(host, { mark = 'grass', colours = ['#1d3a20', '#8fae4a'], petals = ['#e4572e', '#f3efe2', '#f2b134'], tall = 1, gap = 9, seed = 7 } = {}) {
    const one = typeof mark === 'function' ? mark : MARKS[mark]; if (!one) return wrong(`Looks.field: there is no "${mark}". There are ${Object.keys(MARKS).join(', ')}, or give a function.`);
    on('field', host, (e) => {
      const canvas = under(e, 520), c = canvas.getContext('2d'), hand = { x: -1e4, y: 0 }, rings = [], ground = groundOf(e), from = rgb(colours[0]), to = rgb(colours[1] || colours[0]);
      let marks = [], made = '', was = 0, end = 0, fade = false;
      const at = (v) => { const b = canvas.getBoundingClientRect(); return [v.clientX - b.left, v.clientY - b.top]; };
      e.style.touchAction ||= 'pan-y'; e.addEventListener('pointermove', (v) => { [hand.x, hand.y] = at(v); }); e.addEventListener('pointerleave', () => { hand.x = -1e4; });
      e.addEventListener('pointerdown', (v) => { const [x, y] = at(v); rings.push({ x, y, r: 0 }); });
      function sow(w, h) {
        // The words stand on quiet ground: below the field when they are low in the box, above it when they are high.
        const kids = [...e.children].filter((k) => k !== canvas && k.offsetHeight), first = Math.min(h, ...kids.map((k) => k.offsetTop)), last = Math.max(0, ...kids.map((k) => k.offsetTop + k.offsetHeight));
        fade = kids.length > 0 && first > h * .4; end = fade ? first - 12 : h; const top = fade ? end * .34 : Math.min(h * .8, Math.max(h * .4, kids.length ? last + 60 : 0)), r = rng(seed); marks = [];
        for (let row = 0; row < 16; row++) for (let x = -8; x < w + 8; x += gap) {   // back to front, so near ones cover far ones
          const near = row / 15, tone = r(), k = clamp(.12 + near * .5 + (tone - .5) * .34);
          marks.push({ x: x + r() * gap, y: lerp(top, end, near) + r() * 12, tall: (20 + near * 46 + r() * 16) * tall, near, lean: 0, v: 0, tone, ink: hex(from.map((v, i) => lerp(v, to[i], k))), petal: petals[Math.floor(r() * petals.length)] });
        }
      }
      play(canvas, (t, W, H, k) => {
        const w = W / k, h = H / k, dt = clamp(t - was, 0, .05); was = t;
        if (made !== w + 'x' + h) { sow(w, h); made = w + 'x' + h; }
        c.setTransform(k, 0, 0, k, 0, 0); c.clearRect(0, 0, w, h); c.lineCap = 'round';
        for (const o of rings) o.r += 340 * dt; while (rings[0] && rings[0].r > w) rings.shift();
        for (const m of marks) {
          const wind = .16 * Math.sin(t * 1.1 + m.x * .012 + m.near * 2) + .05 * Math.sin(t * 2.7 + m.x * .05), dx = m.x - hand.x, d = Math.hypot(dx, (m.y - hand.y) * 1.6);
          let push = d < 110 ? (1 - d / 110) * (dx < 0 ? -1.5 : 1.5) : 0;
          for (const o of rings) { const g = Math.abs(Math.hypot(m.x - o.x, (m.y - o.y) * 1.6) - o.r); if (g < 40) push += (1 - g / 40) * Math.sign(m.x - o.x) * Math.max(0, 1 - o.r / w); }
          m.v += ((wind + push - m.lean) * 90 - m.v * 11) * dt; m.lean += m.v * dt;
          c.strokeStyle = c.fillStyle = m.ink; one(c, m, m.x + Math.sin(m.lean) * m.tall, m.y - Math.cos(m.lean) * m.tall);
        }
        if (fade) { const g = c.createLinearGradient(0, end - 78, 0, end + 12); g.addColorStop(0, ground + '00'); g.addColorStop(1, ground); c.fillStyle = g; c.fillRect(0, end - 78, w, h); }
      });
    });
  }

  // ── Pen and paper ──────────────────────────────────────────────────────────
  // A stroke from a to b: it bows, and ends a hair off.
  const stroke = (r, x1, y1, x2, y2) => {
    const n = Math.hypot(x2 - x1, y2 - y1) || 1, w = Math.min(2, .5 + n / 220), j = () => (r() - .5) * 2 * w, bow = j() * 1.6, px = -(y2 - y1) / n, py = (x2 - x1) / n;
    const mid = (f) => `${round(x1 + (x2 - x1) * f + px * bow + j() * .4)} ${round(y1 + (y2 - y1) * f + py * bow + j() * .4)}`;
    return `M${round(x1 + j() * .7)} ${round(y1 + j() * .7)}C${mid(.33)} ${mid(.66)} ${round(x2 + j() * .7)} ${round(y2 + j() * .7)}`;
  };
  const outline = (r, w, h, i = 3) => [[i, i, w - i, i], [w - i, i, w - i, h - i], [w - i, h - i, i, h - i], [i, h - i, i, i]].map((s) => stroke(r, ...s)).join('');
  // One crayon line, back and forth, never lifted.
  function scribble(r, w, h) { let d = ''; for (let x = 8, up = false; x < w + h * .3; x += 7, up = !up) { const a = Math.min(w - 8, x), b = clamp(x - h * .3, 8, w - 8); d += `${d ? 'L' : 'M'}${round((up ? a : b) + (r() - .5) * 4)} ${round(up ? 8 + r() * 3 : h - 8 - r() * 3)}`; } return d; }
  // Round it nearly twice, and not meeting where it began.
  function loop(r, w, h) { const p = []; for (let i = 0; i <= 26; i++) { const a = -2.2 + i / 26 * TAU * 1.12, k = 1 + (i / 26 - .5) * .07; p.push([w / 2 + Math.cos(a) * (w / 2 + 6) * k, h / 2 + Math.sin(a) * (h / 2 + 5) * k + (r() - .5)]); } return smooth(p); }
  /** A line through points, without corners. */
  function smooth(p) { let d = `M${round(p[0][0])} ${round(p[0][1])}`; for (let i = 0; i < p.length - 1; i++) { const a = p[i - 1] || p[i], b = p[i], c = p[i + 1], e = p[i + 2] || c; d += `C${round(b[0] + (c[0] - a[0]) / 6)} ${round(b[1] + (c[1] - a[1]) / 6)} ${round(c[0] - (e[0] - b[0]) / 6)} ${round(c[1] - (e[1] - b[1]) / 6)} ${round(c[0])} ${round(c[1])}`; } return d; }
  /** Draws round, under or through what is there, by hand. as: box, underline, circle, line. fill: a crayon colour, for one or two things. */
  function ink(what, { as = 'box', colour, width = 2, fill, seed = 41 } = {}) {
    if (!['box', 'underline', 'circle', 'line'].includes(as)) return wrong(`Looks.ink: as can be box, underline, circle or line, not "${as}".`);
    css('.looks-ink{position:relative;isolation:isolate}.looks-ink>svg.looks-pen{position:absolute;inset:0;width:100%;height:100%;overflow:visible;z-index:-1;pointer-events:none}.looks-pen path{fill:none;stroke-linecap:round;stroke-linejoin:round}');
    on('ink', what, (e, i) => {
      const inline = getComputedStyle(e).display === 'inline'; e.classList.add('looks-ink'); if (e.tagName === 'HR') e.style.cssText += ';overflow:visible;border:0;height:2px'; if (inline) e.style.display = 'inline-block';
      if (as === 'box') { e.style.borderColor = 'transparent'; e.style.boxShadow = 'none'; e.style.outlineOffset = '5px'; }       // a straight line beside a drawn one gives it away
      else e.style.textDecoration = 'none';
      const svg = el('svg', { class: 'looks-pen', 'aria-hidden': 'true' }); e.prepend(svg);
      new ResizeObserver(() => {
        const w = e.offsetWidth, h = e.offsetHeight, r = rng(seed + i * 17), hue = colour || getComputedStyle(e).color; svg.replaceChildren();
        const add = (d, s, sw, o) => el('path', { d, stroke: s, 'stroke-width': sw, opacity: o }, svg);
        if (fill) add(scribble(r, w, h), fill, 9, .8);
        if (as === 'box') { add(outline(r, w, h), hue, width); if (/^(BUTTON|A)$/.test(e.tagName)) add(outline(r, w, h, 4), hue, width * .8); }    // gone over twice: this one can be pressed
        else if (as === 'circle') add(loop(r, w, h), hue, width);
        else if (as === 'underline') add(stroke(r, 0, h + 3, w, h + 1) + stroke(r, w * .97, h + 6, w * .08, h + 7), hue, width);
        else add(stroke(r, 0, h / 2, w, h / 2), hue, width);
      }).observe(e);
    });
  }
  // Small pictures to be drawn by hand, each in a box of 120 by 100, back to front: [path, what fills it]. 1 is the colour asked for, 2 the
  // second one, 0 the paper, nothing a line alone. A model on a PC can name a loaf and place it; its own drawing of one came out as the
  // example's pot, or the same path over and over.
  const SHAPES = {
    bread: [['M14 80C8 60 10 40 24 34C36 24 84 24 96 34C110 40 112 60 106 80C104 86 16 86 14 80Z', 1], ['M34 34C30 44 32 54 40 60M56 29C52 40 54 52 62 60M78 30C75 40 77 50 85 57'], ['M20 72C40 77 80 77 100 72']],
    flour: [['M28 30C20 50 18 74 25 90C40 96 80 96 95 90C102 74 100 50 92 30Z', 1], ['M28 30C22 22 26 14 34 9C46 15 74 15 86 9C94 14 98 22 92 30C80 36 40 36 28 30Z', 0], ['M42 52H78V80H42Z', 0], ['M60 76V58M60 65L53 59M60 65L67 59M60 72L53 66M60 72L67 66']],
    water: [['M88 34C110 28 112 70 90 72'], ['M36 18H88C83 42 94 54 94 72C94 90 80 94 62 94C44 94 30 90 30 72C30 54 42 42 38 30L22 18Z', 0], ['M32 62C42 57 52 67 62 62C72 57 82 67 92 62C97 90 82 94 62 94C42 94 27 90 32 62Z', 1], ['M42 74C42 81 47 86 53 87']],
    dough: [['M6 84H114V93H6Z', 2], ['M18 84C8 50 36 34 60 34C86 34 112 50 102 84Z', 1], ['M44 50C54 43 72 45 78 55M34 66C39 58 47 58 51 64M74 72C80 66 88 68 90 74']],
    kneading: [['M6 84H114V93H6Z', 2], ['M12 84C10 70 28 64 60 64C92 64 110 70 108 84Z', 1], ['M22 47H8C3 47 3 57 8 57H22M98 47H112C117 47 117 57 112 57H98'], ['M26 40H94C101 40 101 64 94 64H26C19 64 19 40 26 40Z', 0], ['M34 47H72'], ['M38 24C36 18 40 14 44 14M60 20C58 13 62 9 66 9M80 24C79 18 82 14 86 14']],
    slice: [['M28 91V50C10 43 16 14 44 16H78C106 14 110 43 92 50V91Z', 1], ['M37 82V45C24 39 28 25 45 25H77C94 25 96 39 83 45V82Z', 0], ['M50 40A2.6 2.6 0 1 0 50.1 40ZM70 50A2.6 2.6 0 1 0 70.1 50ZM52 62A2.6 2.6 0 1 0 52.1 62ZM68 70A2.6 2.6 0 1 0 68.1 70Z']],
    egg: [['M60 10C82 10 97 42 97 62C97 82 80 94 60 94C40 94 23 82 23 62C23 42 38 10 60 10Z', 1], ['M40 48C43 36 48 28 56 24']],
    drop: [['M60 6C72 30 93 46 93 66C93 84 78 95 60 95C42 95 27 84 27 66C27 46 48 30 60 6Z', 1], ['M41 66C41 76 47 83 56 85']],
    seed: [['M4 62C30 56 90 56 116 62V95H4Z', 2], ['M60 90C47 88 47 72 60 68C73 72 73 88 60 90Z', 1], ['M60 68C58 54 62 44 60 34'], ['M60 44C46 44 40 32 38 22C52 22 60 32 60 44Z', 1], ['M60 36C60 22 72 14 86 14C86 28 74 36 60 36Z', 1]],
    box: [['M14 36L4 22L48 10L60 24ZM106 36L116 22L72 10L60 24Z', 1], ['M14 36L60 24L106 36L60 48Z', 0], ['M14 36L60 48V95L14 80Z', 1], ['M106 36L60 48V95L106 80Z', 1], ['M22 58L42 64V76L22 70Z', 0]],
    gear: [['M91 44L104 45L104 57L91 58L87 68L95 77L86 86L77 78L67 82L66 95L54 95L53 82L43 78L34 86L25 77L33 68L29 58L16 57L16 45L29 44L33 34L25 25L34 16L43 24L53 20L54 7L66 7L67 20L77 24L86 16L95 25L87 34Z', 1], ['M60 37A14 14 0 1 0 60.1 37Z', 0], ['M60 46A5 5 0 1 0 60.1 46Z', 2]],
    hammer: [['M53 42H67L69 95H51Z', 2], ['M78 14C98 14 110 24 112 42C102 32 92 34 78 38Z', 1], ['M32 14H80V42H32Z', 1], ['M20 10H32V46H20Z', 1], ['M56 54V84']],
    croissant: [['M10 76C8 50 30 22 60 22C90 22 112 50 110 76C108 84 98 80 94 70C88 56 76 50 60 50C44 50 32 56 26 70C22 80 12 84 10 76Z', 1], ['M22 46C28 50 32 56 32 62M42 28C44 36 46 44 46 52M78 28C76 36 74 44 74 52M98 46C92 50 88 56 88 62']],
    cake: [['M16 88V54C16 46 104 46 104 54V88C104 96 16 96 16 88Z', 1], ['M16 56C16 44 104 44 104 56C104 68 94 68 92 60C88 72 76 72 74 62C70 74 56 74 54 62C50 72 38 72 36 60C32 68 16 68 16 56Z', 0], ['M46 46V28M60 46V24M74 46V28'], ['M46 28C42 24 44 20 46 16C48 20 50 24 46 28ZM60 24C56 20 58 16 60 12C62 16 64 20 60 24ZM74 28C70 24 72 20 74 16C76 20 78 24 74 28Z', 2]],
    cup: [['M90 48C108 44 108 74 86 72'], ['M26 40H92L86 82C84 92 34 92 32 82Z', 1], ['M26 40C26 34 92 34 92 40C92 46 26 46 26 40Z', 0], ['M14 94H104'], ['M46 28C40 20 52 16 46 6M60 28C54 20 66 16 60 6M74 28C68 20 80 16 74 6']],
    teapot: [['M32 50C10 42 8 74 34 74'], ['M88 60C98 58 96 42 110 38L114 46C106 50 106 70 88 78Z', 1], ['M30 60C30 44 46 38 60 38C76 38 90 44 90 60C90 78 80 88 60 88C40 88 30 78 30 60Z', 1], ['M42 41C44 34 76 34 78 41Z', 2], ['M56 28C56 22 64 22 64 28C64 34 56 34 56 28Z', 2]],
    pot: [['M22 50C8 48 8 64 24 62M98 50C112 48 112 64 96 62'], ['M22 42H98V74C98 90 90 92 84 92H36C30 92 22 90 22 74Z', 1], ['M18 34H102V42H18Z', 0], ['M56 34V28H64V34'], ['M44 22C38 16 50 12 44 4M62 20C56 14 68 10 62 2M80 22C74 16 86 12 80 4']],
    bottle: [['M52 8H68V26C68 34 80 38 80 50V88C80 94 40 94 40 88V50C40 38 52 34 52 26Z', 1], ['M50 6H70V14H50Z', 2], ['M42 56H78V78H42Z', 0], ['M50 64H70M50 70H64']],
    apple: [['M60 36C46 24 22 32 22 56C22 76 36 94 48 94C54 94 56 91 60 91C64 91 66 94 72 94C84 94 98 76 98 56C98 32 74 24 60 36Z', 1], ['M60 36C60 26 62 18 68 12'], ['M64 22C70 10 84 8 92 12C88 24 74 28 64 22Z', 2]],
    fish: [['M84 50L110 30C104 44 104 58 110 72Z', 2], ['M12 52C24 28 62 24 86 50C62 78 24 76 12 52Z', 1], ['M40 34C46 44 46 60 40 70'], ['M27 46A2.4 2.4 0 1 0 27.1 46Z', 2], ['M54 46C58 48 58 52 54 54M66 44C70 47 70 53 66 56']],
    cat: [['M88 76C112 78 114 50 100 48'], ['M40 48C30 62 30 92 36 92H86C94 92 92 60 74 50Z', 1], ['M30 34L30 10L44 20C52 17 60 17 68 20L82 10L82 34C84 50 72 58 56 58C40 58 28 50 30 34Z', 1], ['M46 33A2 2 0 1 0 46.1 33ZM66 33A2 2 0 1 0 66.1 33Z', 2], ['M53 42H59L56 45ZM56 45C56 50 50 50 48 48M56 45C56 50 62 50 64 48M38 40L20 37M38 45L21 48M74 40L92 37M74 45L91 48M52 92V78M66 92V78']],
    dog: [['M92 62C102 56 108 46 104 38'], ['M34 50C28 64 32 92 38 92H50L52 80H72L74 92H88C98 92 98 66 88 58C76 52 50 54 34 50Z', 1], ['M24 28C24 14 60 12 62 28C66 48 56 58 44 58C30 58 24 46 24 28Z', 1], ['M26 20C14 18 10 34 16 46C24 46 28 34 28 24ZM58 18C70 14 76 30 70 42C62 42 58 32 58 24Z', 2], ['M37 31A2 2 0 1 0 37.1 31ZM51 31A2 2 0 1 0 51.1 31ZM40 41C40 38 48 38 48 41C48 44 44 46 44 46C44 46 40 44 40 41Z', 2], ['M44 46V50C40 54 36 52 36 50M44 50C48 54 52 52 52 50']],
    bird: [['M84 58L112 46L108 60L112 70Z', 2], ['M26 40C26 24 48 18 58 34C70 40 88 46 88 58C88 76 70 82 56 82C38 82 26 66 26 40Z', 1], ['M26 38L10 42L26 46Z', 2], ['M46 52C56 48 72 52 76 62C64 70 48 66 46 52Z', 0], ['M38 36A2 2 0 1 0 38.1 36Z', 2], ['M52 82V94M64 81V94M46 94H58M58 94H70']],
    flower: [['M60 50C62 66 58 80 60 96'], ['M60 80C46 78 38 68 36 62C48 60 58 68 60 80ZM60 72C72 70 80 62 82 54C70 54 62 60 60 72Z', 2], ['M60 34C50 34 46 8 60 8C74 8 70 34 60 34ZM60 34C56 26 78 10 86 22C92 34 68 40 60 34ZM60 34C68 30 86 48 74 56C64 62 56 42 60 34ZM60 34C64 42 52 62 42 54C34 44 52 30 60 34ZM60 34C52 40 28 32 34 20C42 10 64 26 60 34Z', 1], ['M52 34A8 8 0 1 0 52.1 33.6Z', 0]],
    leaf: [['M22 82C14 40 50 12 102 14C104 62 74 96 34 80Z', 1], ['M12 94C34 74 56 52 82 32M44 66L42 48M58 54L56 36M46 64L68 68M60 52L80 54']],
    plant: [['M60 60C60 44 58 30 60 14M60 56C50 48 40 44 28 42M60 58C72 50 80 46 92 44'], ['M60 34C48 32 44 18 60 6C76 18 72 32 60 34ZM44 48C34 54 18 50 14 36C30 30 42 36 44 48ZM76 50C86 56 102 52 106 38C90 32 78 38 76 50Z', 2], ['M36 60H84L78 90C77 95 43 95 42 90Z', 1], ['M32 56H88V66H32Z', 1]],
    tree: [['M54 60C54 76 52 86 46 94H76C68 86 66 76 66 60Z', 2], ['M60 6C76 4 86 14 86 22C100 24 104 42 94 50C92 64 74 68 62 62C48 70 28 64 28 50C14 44 18 26 32 24C32 12 46 4 60 6Z', 1], ['M46 34C50 30 56 30 58 34M70 44C74 40 80 40 82 44']],
    house: [['M22 46V92H98V46', 0], ['M10 50L60 10L110 50Z', 1], ['M78 24V10H88V32'], ['M52 92V66H68V92Z', 2], ['M32 58H44V72H32ZM76 58H88V72H76Z', 0], ['M38 58V72M82 58V72M4 92H116']],
    shop: [['M16 44V92H104V44', 0], ['M14 14H106L114 36C114 48 98 48 96 38C94 48 80 48 78 38C76 48 62 48 60 38C58 48 44 48 42 38C40 48 26 48 24 38C22 48 6 48 6 36Z', 1], ['M34 14L24 38M50 14L42 38M60 14V38M70 14L78 38M86 14L96 38'], ['M26 56H62V80H26Z', 0], ['M74 56H94V92H74Z', 2], ['M88 74H89M26 80H62M6 92H114']],
    bicycle: [['M12 68A18 18 0 1 0 48 68A18 18 0 1 0 12 68ZM72 68A18 18 0 1 0 108 68A18 18 0 1 0 72 68Z'], ['M30 68L46 38H80L58 68H30M46 38L58 68M80 38L90 68M80 38L76 24H88M42 28H54M46 38L44 28'], ['M54 68A4 4 0 1 0 62 68A4 4 0 1 0 54 68Z', 1], ['M38 24H56C56 30 38 31 38 24Z', 1]],
    boat: [['M58 8V66'], ['M62 12C86 24 96 42 98 60H62Z', 0], ['M54 18C40 32 32 46 28 60H54Z', 1], ['M12 66H108C104 82 94 88 84 88H34C24 88 16 80 12 66Z', 2], ['M4 94C12 88 18 98 26 94C34 88 40 98 48 94C56 88 62 98 70 94C78 88 84 98 92 94C100 88 106 98 114 94']],
    car: [['M8 70V54C8 48 22 46 28 44C36 26 42 24 60 24C78 24 84 28 92 44C104 46 112 50 112 58V70Z', 1], ['M36 44C42 32 46 32 56 32V44ZM62 32C74 32 78 34 84 44H62Z', 0], ['M22 72A10 10 0 1 0 42 72A10 10 0 1 0 22 72ZM78 72A10 10 0 1 0 98 72A10 10 0 1 0 78 72Z', 2], ['M100 56H110M66 52H74']],
    book: [['M60 26C46 14 24 14 8 20V84C24 78 46 78 60 90C74 78 96 78 112 84V20C96 14 74 14 60 26Z', 0], ['M8 20L4 26V92C24 86 46 86 60 96C74 86 96 86 116 92V26L112 20V84C96 78 74 78 60 90C46 78 24 78 8 84Z', 1], ['M60 26V90M18 34C28 32 40 34 48 38M18 46C28 44 40 46 48 50M18 58C28 56 40 58 48 62M72 38C80 34 92 32 102 34M72 50C80 46 92 44 102 46M72 62C80 58 92 56 102 58']],
    pencil: [['M20 80L28 58L82 10C88 6 102 18 98 26L44 74Z', 1], ['M20 80L28 58C36 58 44 66 44 74Z', 0], ['M20 80L23 71C26 72 28 74 29 77Z', 2], ['M74 17L91 33M10 94C24 88 36 98 50 92C62 88 74 96 90 92']],
    letter: [['M12 24H108V84H12Z', 0], ['M12 24L60 60L108 24Z', 1], ['M12 84L46 50M108 84L74 50'], ['M60 48C54 40 44 48 60 60C76 48 66 40 60 48Z', 2]],
    camera: [['M10 34C10 28 28 30 34 28L40 18H76L82 28C90 30 110 28 110 34V80C110 86 10 86 10 80Z', 1], ['M36 56A22 22 0 1 0 80 56A22 22 0 1 0 36 56Z', 0], ['M46 56A12 12 0 1 0 70 56A12 12 0 1 0 46 56Z', 2], ['M90 40H100M20 40H28']],
    guitar: [['M66 46L98 14L104 20L72 52Z', 2], ['M96 12L108 2L118 12L106 22Z', 2], ['M20 62C28 56 34 60 40 50C46 38 60 38 68 46C76 54 78 68 66 74C56 80 60 86 54 92C42 102 14 84 20 62Z', 1], ['M44 62A8 8 0 1 0 60 62A8 8 0 1 0 44 62Z', 0], ['M30 82L98 12M34 76L40 82']],
    lamp: [['M42 10H78L96 48H24Z', 1], ['M60 48V84'], ['M38 92C38 80 82 80 82 92Z', 2], ['M80 48V62M12 58L4 64M108 58L116 64M34 58L30 68M94 58L98 66']],
    clock: [['M18 50A42 42 0 1 0 102 50A42 42 0 1 0 18 50Z', 1], ['M28 50A32 32 0 1 0 92 50A32 32 0 1 0 28 50Z', 0], ['M60 50V28M60 50L76 58M60 20V24M60 76V80M30 50H34M86 50H90'], ['M57 50A3 3 0 1 0 63 50A3 3 0 1 0 57 50Z', 2]],
    key: [['M50 40H112V52H104V64H94V52H84V60H76V52H50Z', 2], ['M8 46A24 24 0 1 0 56 46A24 24 0 1 0 8 46Z', 1], ['M20 46A9 9 0 1 0 38 46A9 9 0 1 0 20 46Z', 0]],
    scissors: [['M44 66L96 12C100 18 100 24 96 30L56 72ZM76 66L24 12C20 18 20 24 24 30L64 72Z', 0], ['M22 82A15 13 0 1 0 52 82A15 13 0 1 0 22 82ZM68 82A15 13 0 1 0 98 82A15 13 0 1 0 68 82Z', 1], ['M29 82A8 6 0 1 0 45 82A8 6 0 1 0 29 82ZM75 82A8 6 0 1 0 91 82A8 6 0 1 0 75 82Z', 0], ['M57 56A3 3 0 1 0 63 56A3 3 0 1 0 57 56Z', 2]],
    yarn: [['M20 48A36 36 0 1 0 92 48A36 36 0 1 0 20 48Z', 1], ['M30 24C50 34 70 56 78 78M24 34C42 42 58 62 64 84M40 16C60 26 82 48 88 64M28 66C44 50 66 34 86 30M38 78C52 62 72 48 90 44'], ['M72 82C82 96 96 78 106 90C110 94 114 92 116 90M70 6L106 74M106 10L64 78'], ['M66 4A4 4 0 1 0 74 4A4 4 0 1 0 66 4ZM102 8A4 4 0 1 0 110 8A4 4 0 1 0 102 8Z', 2]],
    mountain: [['M66 88L90 40L114 88Z', 2], ['M4 88L48 14L92 88Z', 1], ['M48 14L34 38L42 34L48 42L54 34L62 38Z', 0], ['M92 26A9 9 0 1 0 110 26A9 9 0 1 0 92 26Z', 0], ['M2 88H118']],
    sun: [['M38 50A22 22 0 1 0 82 50A22 22 0 1 0 38 50Z', 1], ['M60 8V20M60 80V92M18 50H30M90 50H102M30 20L39 29M90 20L81 29M30 80L39 71M90 80L81 71']],
    moon: [['M74 12C44 14 30 38 36 60C42 82 66 94 90 82C66 78 52 46 74 12Z', 1], ['M92 24L95 32L103 34L95 37L92 45L89 37L81 34L89 32Z', 2], ['M22 20V28M18 24H26M104 60V66M101 63H107']],
    cloud: [['M28 70C8 70 8 46 26 46C26 26 54 20 62 36C74 26 94 34 92 50C110 50 110 70 94 70Z', 1], ['M36 80L32 90M56 80L52 90M76 80L72 90']],
    heart: [['M60 90C20 62 10 44 14 28C20 8 50 8 60 32C70 8 100 8 106 28C110 44 100 62 60 90Z', 1], ['M28 30C30 22 36 20 42 22']],
    star: [['M60 8L73 38L106 41L81 62L89 94L60 76L31 94L39 62L14 41L47 38Z', 1]],
    wheat: [['M60 96C58 74 60 54 60 34M60 92C70 82 84 78 96 78M60 92C50 82 36 78 24 78'], ['M60 6C68 12 68 24 60 30C52 24 52 12 60 6ZM60 36C60 26 68 20 78 20C78 30 70 36 60 36ZM60 36C60 26 52 20 42 20C42 30 50 36 60 36ZM60 51C60 41 68 35 78 35C78 45 70 51 60 51ZM60 51C60 41 52 35 42 35C42 45 50 51 60 51ZM60 66C60 56 68 50 78 50C78 60 70 66 60 66ZM60 66C60 56 52 50 42 50C42 60 50 66 60 66Z', 1]],
    bowl: [['M78 42L102 6L108 10L88 42', 2], ['M22 42C26 26 40 34 48 28C58 20 70 30 78 28C90 26 98 34 98 42Z', 0], ['M12 42H108C108 68 92 86 76 90H44C28 86 12 68 12 42Z', 1], ['M22 54C26 66 32 74 40 78']],
    oven: [['M16 8H104V92H16Z', 0], ['M16 8H104V28H16Z', 1], ['M26 38H94V80H26Z', 2], ['M38 66C34 54 44 50 60 50C76 50 86 54 82 66Z', 1], ['M34 42H86M28 18A3 3 0 1 0 34 18A3 3 0 1 0 28 18M44 18A3 3 0 1 0 50 18A3 3 0 1 0 44 18M70 14H94V22H70Z']],
    milk: [['M46 6H74V20L82 36V92H38V36L46 20Z', 0], ['M38 50C48 44 56 56 66 50C72 46 78 48 82 50V92H38Z', 1], ['M44 4H76V14H44Z', 2]],
    glass: [['M60 60V90M42 92H78'], ['M36 8H84C86 38 78 58 60 60C42 58 34 38 36 8Z', 0], ['M36 28C48 32 72 24 84 28C82 44 74 58 60 60C46 58 38 44 36 28Z', 1]],
    pizza: [['M60 94L14 24C40 8 80 8 106 24Z', 1], ['M14 24C40 8 80 8 106 24L101 32C78 18 42 18 19 32Z', 0], ['M44 40A7 7 0 1 0 58 40A7 7 0 1 0 44 40ZM68 38A7 7 0 1 0 82 38A7 7 0 1 0 68 38ZM54 62A7 7 0 1 0 68 62A7 7 0 1 0 54 62Z', 2]],
    bee: [['M56 34C40 8 66 4 66 32C70 6 94 14 72 38Z', 0], ['M22 54C22 34 44 32 66 32C88 32 102 44 102 54C102 66 88 76 66 76C44 76 22 74 22 54Z', 1], ['M52 33C48 46 48 62 52 75M66 32C62 46 62 62 66 76M80 35C77 46 77 62 80 73M102 54L112 54M26 42C20 34 14 34 10 38M32 38C28 28 22 26 18 28'], ['M32 50A2.5 2.5 0 1 0 32.1 50Z', 2]],
    rocket: [['M46 74C40 82 46 88 44 96C54 92 56 86 60 98C64 86 66 92 76 96C74 88 80 82 74 74Z', 2], ['M42 52L26 70V84L44 72ZM78 52L94 70V84L76 72Z', 2], ['M60 2C78 16 82 44 76 74H44C38 44 42 16 60 2Z', 1], ['M50 38A10 10 0 1 0 70 38A10 10 0 1 0 50 38Z', 0], ['M48 62H72']],
    train: [['M22 14C22 8 98 8 98 14V72C98 80 22 80 22 72Z', 1], ['M30 22H56V44H30ZM64 22H90V44H64Z', 0], ['M32 62A5 5 0 1 0 42 62A5 5 0 1 0 32 62ZM78 62A5 5 0 1 0 88 62A5 5 0 1 0 78 62Z', 2], ['M52 60H68M52 66H68M34 80L22 96M86 80L98 96M28 88H92']],
    plane: [['M12 46L104 8L78 88L54 62Z', 1], ['M54 62L104 8L46 56L48 84Z', 0], ['M48 84L62 70M8 84C16 80 22 84 28 78M30 94C36 90 40 92 44 88']],
    shirt: [['M42 10C48 20 72 20 78 10L108 26L98 48L86 42V92H34V42L22 48L12 26Z', 1], ['M42 10C48 26 72 26 78 10', 0], ['M52 50C52 44 60 44 60 50C60 44 68 44 68 50C68 56 60 60 60 62C60 60 52 56 52 50Z', 2]],
    shoe: [['M12 34C20 38 34 36 40 28C54 46 74 56 98 58C110 60 112 72 110 78H12Z', 1], ['M10 78H112C112 88 10 88 10 78Z', 0], ['M50 34L42 44M60 42L52 52M70 48L63 58M12 52C20 54 26 60 26 78']],
    gift: [['M16 40H104V92H16Z', 1], ['M10 26H110V42H10Z', 1], ['M52 26H68V92H52Z', 2], ['M60 26C40 26 34 6 44 6C54 6 60 16 60 26C60 16 66 6 76 6C86 6 80 26 60 26Z', 2]],
    umbrella: [['M60 12V80C60 94 80 94 80 80'], ['M8 52C10 24 34 10 60 10C86 10 110 24 112 52C104 44 94 44 86 52C78 44 68 44 60 52C52 44 42 44 34 52C26 44 16 44 8 52Z', 1], ['M60 10C46 22 36 36 34 52M60 10C74 22 84 36 86 52M60 10V2']],
    laptop: [['M24 14H96V68H24Z', 1], ['M31 21H89V61H31Z', 0], ['M8 72H112L104 88H16Z', 2], ['M40 32H66M40 40H78M40 48H58M50 80H70']],
    phone: [['M38 4H82C86 4 88 6 88 10V90C88 94 86 96 82 96H38C34 96 32 94 32 90V10C32 6 34 4 38 4Z', 1], ['M38 14H82V82H38Z', 0], ['M52 9H68M56 89H64M46 26H66M46 34H74'], ['M46 48H74V62H46Z', 2]],
    dumbbell: [['M36 44H84V56H36Z', 0], ['M20 26H34V74H20ZM86 26H100V74H86Z', 1], ['M8 36H20V64H8ZM100 36H112V64H100Z', 2]],
    paw: [['M60 48C74 48 92 66 88 80C84 94 70 86 60 86C50 86 36 94 32 80C28 66 46 48 60 48Z', 1], ['M38 28A9 12 0 1 0 56 28A9 12 0 1 0 38 28ZM64 28A9 12 0 1 0 82 28A9 12 0 1 0 64 28ZM14 46A9 11 0 1 0 32 46A9 11 0 1 0 14 46ZM88 46A9 11 0 1 0 106 46A9 11 0 1 0 88 46Z', 1]],
  };
  // Other words for them, as people and small models say them.
  const SAME = { loaf: 'bread', bakery: 'bread', coffee: 'cup', mug: 'cup', grain: 'wheat', field: 'wheat', harvest: 'wheat', sugar: 'flour', sack: 'flour', ingredient: 'flour', jug: 'water', pour: 'water', pouring: 'water', knead: 'kneading', roll: 'kneading', rolling: 'kneading', shape: 'dough', shaping: 'dough', yeast: 'bowl', salt: 'bowl', mix: 'bowl', mixing: 'bowl', stir: 'bowl', salad: 'bowl', bake: 'oven', baking: 'oven', slicing: 'slice', toast: 'slice', sandwich: 'slice', raindrop: 'drop', wash: 'drop', soil: 'seed', sow: 'seed', sprout: 'seed', package: 'box', parcel: 'box', delivery: 'box', packing: 'box', cog: 'gear', machine: 'gear', tool: 'hammer', build: 'hammer', repair: 'hammer', wineglass: 'glass', honey: 'bee', metro: 'train', travel: 'plane', clothes: 'shirt', sneaker: 'shoe', running: 'shoe', present: 'gift', computer: 'laptop', gym: 'dumbbell', pet: 'paw', time: 'clock', waiting: 'clock', wait: 'clock', proof: 'clock', proofing: 'clock', rise: 'clock', rising: 'clock', rest: 'clock', resting: 'clock', tea: 'teapot', jam: 'pot', soup: 'pot', wine: 'bottle', fruit: 'apple', kitten: 'cat', puppy: 'dog', rose: 'flower', bike: 'bicycle', sailboat: 'boat', ship: 'boat', store: 'shop', home: 'house', envelope: 'letter', mail: 'letter', photo: 'camera', wool: 'yarn', knitting: 'yarn', tailor: 'scissors', night: 'moon', rain: 'cloud', mountains: 'mountain', books: 'book' };
  const known = (s) => { const k = String(s).toLowerCase().trim(); return [k, k.replace(/e?s$/, ''), k.replace(/s$/, '')].map((w) => (Object.hasOwn(SHAPES, w) ? w : Object.hasOwn(SAME, w) ? SAME[w] : '')).find(Boolean); };
  /** A picture by the same hand. of: one name or several from SHAPES, in colours of the page: fill, and accent for the small parts. Without it, the lines
   *  of a plain SVG that is there are redrawn: rect, circle, path… keep their fill and colour. */
  function sketch(what, { of, fill = '#e6a94f', accent = '#6f9a80', colour, wobble = 1, twice = false, seed = 5 } = {}) {
    on('sketch', what, (e, n) => {
      let svg = e instanceof SVGSVGElement ? e : e.querySelector('svg');
      if (of) {
        const names = [].concat(of).map((s) => { const m = known(s); if (!m) throw new Error(`there is no picture of "${s}". There are ${Object.keys(SHAPES).join(', ')}. For another, draw a plain SVG and call Looks.sketch on it.`); return m; });
        // A fill nobody can tell from the page leaves an empty picture: then it is a light one of the accent.
        const paper = groundOf(e), lost = (c) => { try { return Math.hypot(...rgb(c).map((v, i) => v - rgb(paper)[i])) < .13; } catch { return false; } }, inks = [paper, !lost(fill) ? fill : lost(accent) ? '#e6a94f' : mix([paper, 5], [accent, 4]), accent], pen = colour || getComputedStyle(e).color; if (!svg) svg = el('svg', { style: 'display:block;width:100%;height:auto;max-height:70vh' }, e); svg.replaceChildren();
        svg.setAttribute('viewBox', `-5 -5 ${names.length * 136 - 6} 110`); if (!svg.getAttribute('aria-label')) { svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', e.getAttribute('aria-label') || names.join(', ')); }
        names.forEach((k, i) => { const g = el('g', { class: k, transform: `translate(${i * 136} 0)`, stroke: pen, 'stroke-width': 2 }, svg); for (const [d, f] of SHAPES[k]) el('path', { d, fill: f == null ? 'none' : inks[f] }, g); });
      } else if (!svg) throw new Error('there is no SVG in it to redraw. Name a picture with of: "bread", or draw one first.');
      const r = rng(seed + n * 31), view = svg.viewBox && svg.viewBox.baseVal && svg.viewBox.baseVal.width, scale = (view ? view / (svg.getBoundingClientRect().width || view) : 1);
      const probe = el('path', { visibility: 'hidden' }, svg), fine = (v) => Math.round(v * 100) / 100; if (of) for (const g of svg.children) if (g !== probe) g.setAttribute('stroke-width', fine(Math.min(2.2, 3.4 * scale)));
      for (const s of [...svg.querySelectorAll('path,rect,circle,ellipse,line,polyline,polygon')].filter((x) => x !== probe && !x.closest('defs'))) {
        if (!s.getTotalLength) continue; const d0 = s.getAttribute('d') || '', strokes = s.tagName === 'path' && !/m/.test(d0) ? d0.match(/M[^M]*/g) || [] : [null];
        // One stroke of the pen at a time: measured as one, the end of one eye was joined to the next.
        const draw = () => strokes.map((one) => {
          const q = one == null ? s : probe; if (one != null) probe.setAttribute('d', one); const long = q.getTotalLength(); if (!long) return one || '';
          const step = Math.min(3 * scale, long / 14), N = Math.ceil(long / (30 * scale)) + 2, a = Array.from({ length: N }, () => [r() - .5, r() - .5]), size = 2.6 * wobble * scale * Math.min(1, long / (70 * scale)); let d = '';
          for (let l = 0; l < long + step; l += step) { const p = q.getPointAtLength(Math.min(l, long)), u = l / (30 * scale), k = Math.floor(u), t = u - k, g = t * t * (3 - 2 * t), v = a[k % N], w = a[(k + 1) % N]; d += `${d ? 'L' : 'M'}${fine(p.x + lerp(v[0], w[0], g) * size)} ${fine(p.y + lerp(v[1], w[1], g) * size)}`; }
          return d;
        }).join('');
        const p = document.createElementNS(NS, 'path'); for (const a of s.attributes) if (!/^(d|x|y|width|height|rx|ry|r|cx|cy|x1|x2|y1|y2|points)$/.test(a.name)) p.setAttribute(a.name, a.value);
        const d = draw(), again = twice ? draw() : ''; if (!d) continue; p.setAttribute('d', d); if (!p.getAttribute('stroke-linecap')) p.setAttribute('stroke-linecap', 'round'); p.setAttribute('stroke-linejoin', 'round');
        s.replaceWith(p); if (again) { const q = p.cloneNode(); q.setAttribute('d', again); q.setAttribute('fill', 'none'); q.removeAttribute('id'); q.setAttribute('opacity', '.55'); p.after(q); }
      }
      probe.remove();
    });
  }

  // Middle lines in a box where 0 is the top of a tall letter, 60 the line and 90 the lowest tail: [width, strokes, dots and crosses].
  const LETTERS = { a: [40, 'M35 31C28 21 8 24 7 43C6 61 24 65 35 35C33 48 32 60 42 58'], b: [36, 'M7 44C20 36 27 2 17 2C8 2 8 40 9 56C16 63 32 60 32 43C32 28 16 28 10 42'], c: [32, 'M31 33C24 22 6 27 6 45C6 62 24 62 34 52'],
    d: [40, 'M34 34C26 22 7 26 7 44C7 62 28 62 35 32L37 2C36 24 33 60 43 58'], e: [33, 'M5 47C18 48 30 38 25 29C19 21 6 31 7 46C8 63 26 61 34 51'], f: [28, 'M2 52C18 46 32 4 21 2C11 2 14 60 11 80C8 92 0 84 7 72C12 62 22 58 30 54'],
    g: [39, 'M34 32C26 22 7 25 7 42C7 60 28 58 34 32C35 54 34 76 25 86C15 94 4 82 14 72C22 64 34 60 42 54'], h: [38, 'M3 46C18 38 25 4 16 2C8 2 9 40 8 59C11 38 30 24 30 40C30 52 28 60 40 57'], i: [18, 'M4 46C8 40 10 34 11 27C10 42 8 60 20 57', 'M13 12L13.5 12.5'],
    j: [20, 'M4 46C9 40 13 34 14 27C14 50 14 76 6 85C-3 92 -8 80 4 71C10 66 16 62 22 56', 'M16 12L16.5 12.5'], k: [36, 'M3 46C18 38 25 4 16 2C8 2 9 40 8 59C12 38 30 24 28 36C26 44 16 44 12 45C22 44 24 60 38 57'], l: [21, 'M3 46C18 38 26 4 17 2C7 2 6 62 23 56'],
    m: [56, 'M3 42C8 26 13 26 11 40L8 59C12 34 29 20 28 38L25 59C30 34 47 20 46 38C45 50 45 60 58 56'], n: [39, 'M3 42C8 26 13 26 11 40L8 59C13 34 31 20 30 38C29 50 29 60 41 56'], o: [38, 'M24 27C8 24 3 44 8 54C15 64 32 56 30 40C28 28 18 26 20 34C23 42 34 40 40 36'],
    p: [38, 'M4 44C9 36 13 32 13 27C12 48 10 70 7 88C9 60 12 28 24 27C38 28 32 60 14 57C24 62 32 60 40 54'], q: [38, 'M34 32C26 22 7 25 7 42C7 60 28 58 34 32C34 54 32 72 31 87C34 78 38 72 42 68'], r: [30, 'M3 46C9 40 12 30 12 25C15 32 22 33 27 31C21 42 20 60 32 56'],
    s: [30, 'M3 50C12 44 18 34 18 25C20 36 30 44 25 54C20 62 9 60 7 54C14 62 26 60 32 54'], t: [25, 'M3 46C12 38 16 20 17 8C15 28 8 62 27 56', 'M6 25C14 24 20 24 28 22'], u: [39, 'M3 42C7 36 9 32 10 27C7 42 6 58 15 58C25 58 30 40 32 27C30 42 28 60 41 56'],
    v: [35, 'M3 38C7 26 12 26 12 38C12 50 12 58 17 58C27 56 32 40 28 28C28 34 32 36 37 33'], w: [50, 'M3 38C7 26 11 28 9 42C8 56 14 60 20 56C26 50 28 38 28 30C25 46 26 58 33 58C43 56 48 40 43 28C43 34 47 36 52 33'], x: [35, 'M4 34C10 24 16 28 18 42C20 56 26 62 36 54', 'M32 27C24 34 14 48 5 58'],
    y: [38, 'M3 42C7 36 9 32 10 27C6 46 10 56 18 54C26 50 30 38 32 27C32 50 32 76 24 86C14 94 4 82 14 72C22 64 32 60 40 54'], z: [35, 'M4 34C10 26 20 26 26 28C20 42 12 50 5 58C16 52 26 60 22 74C17 90 4 86 12 74C18 66 28 60 37 56'],
    0: [36, 'M20 9C7 8 3 44 10 55C18 65 32 48 29 26C27 12 20 7 15 13'], 1: [26, 'M6 22C12 18 16 13 18 7C18 26 16 42 14 59'], 2: [36, 'M6 20C8 6 27 4 26 18C25 32 11 44 5 57C14 52 22 60 33 54'], 3: [33, 'M6 13C12 3 28 7 24 19C22 27 15 30 12 30C25 28 32 38 26 50C20 62 6 59 4 50'],
    4: [37, 'M20 7C16 19 10 31 5 40C14 42 24 41 34 38', 'M26 24C25 36 23 48 22 61'], 5: [34, 'M29 8C22 10 15 10 11 9C10 17 9 23 8 29C18 22 31 30 28 43C25 58 10 61 4 52'], 6: [34, 'M25 7C12 13 3 32 6 46C9 61 27 60 28 46C29 34 14 32 8 44'], 7: [33, 'M5 11C14 12 22 11 30 8C22 24 16 42 14 60'],
    8: [34, 'M27 16C20 3 6 9 10 20C14 30 30 36 26 50C22 62 4 58 7 46C10 36 27 28 27 16'], 9: [33, 'M27 20C22 6 6 10 7 24C8 36 24 34 27 18C27 34 24 48 20 61'],
    ' ': [24], '.': [16, 'M6 57L6.5 57.5'], ',': [16, 'M9 55C10 62 8 66 4 70'], '!': [18, 'M11 6C10 20 9 32 8 43', 'M7 57L7.5 57.5'], '?': [32, 'M6 17C8 4 27 4 25 18C24 28 14 30 14 43', 'M13 57L13.5 57.5'], ':': [16, 'M7 34L7.5 34.5', 'M6 56L6.5 56.5'],
    "'": [12, 'M8 4C8 9 7 13 5 17'], '-': [28, 'M5 42C12 40 18 41 24 40'], '&': [40, 'M36 58C24 48 11 26 13 15C15 5 27 9 23 20C19 31 4 36 5 48C7 63 26 59 34 38'], '/': [30, 'M26 4C20 22 12 44 5 62'] };
  LETTERS['’'] = LETTERS["'"]; LETTERS['–'] = LETTERS['—'] = LETTERS['-'];
  /** The words of an element, written by a pen when they come into view. They stay text for readers and search. */
  function write(what, { speed = 420, underline = false, colour, width = 6.5 } = {}) {
    css('.looks-hand{position:relative;line-height:1}.looks-hand>svg{display:block;height:1.25em;width:auto;max-width:100%;overflow:visible}.looks-hand path{fill:none;stroke:currentColor;stroke-linecap:round;stroke-linejoin:round}.looks-said{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}');
    on('write', what, (e) => {
      const words = e.textContent.trim().replace(/\s+/g, ' '), plain = words.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''), line = underline || 'under' in e.dataset;
      if (colour) e.style.color = colour;
      if ([...plain].some((ch) => !LETTERS[ch])) { e.style.fontStyle = 'italic'; if (!calm.matches) e.animate([{ clipPath: 'inset(-20% 100% -20% 0)' }, { clipPath: 'inset(-20% -5% -20% 0)' }], { duration: 900 + words.length * 60, easing: 'ease-in-out' }); return; }    // a script this hand can't write: its own letters, uncovered
      // A long line breaks where the element would break it: one row for each.
      const size = parseFloat(getComputedStyle(e).fontSize) || 16, most = Math.max(300, (e.clientWidth || 600) / (size * 1.25) * 104 - 20), rows = [[]]; let used = 0;
      for (const w of plain.split(' ')) { const n = [...w].reduce((a, ch) => a + LETTERS[ch][0] - 1, 0) + 23; if (used && used + n > most) { rows.push([]); used = 0; } rows[rows.length - 1].push(w); used += n; }
      const said = document.createElement('span'), runs = []; said.className = 'looks-said'; said.textContent = words; e.replaceChildren(said); e.classList.add('looks-hand'); let at = 150;
      rows.forEach((row, ri) => {
        const svg = el('svg', { 'aria-hidden': 'true' }), order = [], late = []; let x = 6; const put = (d, dx) => el('path', { d, transform: `translate(${dx} 6)`, 'stroke-width': width });
        for (const ch of row.join(' ')) { const [w, main, ...more] = LETTERS[ch]; if (main) order.push(put(main, x)); for (const m of more) late.push(put(m, x)); if (ch === ' ') order.push(...late.splice(0)); x += w - 1; }
        order.push(...late); if (line && ri === rows.length - 1) order.push(put(`M4 84C${round(x * .3)} 78 ${round(x * .6)} 80 ${round(x - 6)} 76`, 0));
        svg.setAttribute('viewBox', `0 0 ${x + 8} 104`); svg.append(...order); e.append(svg); if (calm.matches) return;
        for (const p of order) { const n = p.getTotalLength(), ms = 60 + n / speed * 1000; p.style.strokeDasharray = `${n} ${n + 12}`; p.style.strokeDashoffset = n + 6;
          const a = p.animate([{ strokeDashoffset: n + 6 }, { strokeDashoffset: 0 }], { duration: ms, delay: at, fill: 'both', easing: 'cubic-bezier(.4, .1, .5, 1)' }); a.pause(); at += ms * .94 + 30; runs.push(a); }
      });
      if (runs.length) new IntersectionObserver((s, o) => { if (s[0].isIntersecting) { for (const a of runs) a.play(); o.disconnect(); } }, { threshold: .4 }).observe(e);
    });
  }

  // ── A story told by scrolling ──────────────────────────────────────────────
  const MOVES = {
    draw: [{ strokeDasharray: '1 1', strokeDashoffset: 1, opacity: 0, offset: 0 }, { opacity: 1, offset: .02 }, { strokeDasharray: '1 1', strokeDashoffset: 0, opacity: 1, offset: 1 }],
    show: [{ opacity: 0 }, { opacity: 1 }], hide: [{ opacity: 1 }, { opacity: 0 }],
    grow: [{ transform: 'scale(.05)', opacity: 0 }, { opacity: 1, offset: .2 }, { transform: 'none', opacity: 1 }], shrink: [{ transform: 'none', opacity: 1 }, { opacity: 1, offset: .8 }, { transform: 'scale(.05)', opacity: 0 }],
    rise: [{ transform: 'translateY(60px)', opacity: 0 }, { transform: 'none', opacity: 1 }], drop: [{ transform: 'translateY(-90px)', opacity: 0 }, { opacity: 1, offset: .3 }, { transform: 'none', opacity: 1 }],
    left: [{ transform: 'translateX(90px)', opacity: 0 }, { transform: 'none', opacity: 1 }], right: [{ transform: 'translateX(-90px)', opacity: 0 }, { transform: 'none', opacity: 1 }], turn: [{ transform: 'rotate(0)' }, { transform: 'rotate(360deg)' }],
  };
  /** `host` stays on the screen while the page is scrolled past it, and its parts move as it goes. steps: [selector, move, from, to, origin], times
   *  from 0 to 1. A move is a name (draw, show, hide, grow, shrink, rise, drop, left, right, turn) or keyframes. Its .say lines take turns by themselves.
   *  pictures: one of SHAPES for each line, in colours of the page; each is drawn while its line is there, so there are no steps to give. */
  function story(host, steps = [], more) {
    if (!Array.isArray(steps)) { more = steps; steps = []; } const { pictures = [], fill, accent, colour, screens = pictures.length ? 1 + pictures.length * .75 : 3.2 } = more || {};
    css('.looks-story{position:relative}.looks-pin{position:sticky;top:0;height:100vh;height:100svh;display:grid;place-items:center;overflow:hidden;box-sizing:border-box}.looks-pin>svg{width:min(92vw,560px);height:72vh;overflow:visible}.looks-pin>.say{position:absolute;left:24px;right:24px;top:7vh;text-align:center;margin:0 auto;max-width:36ch;z-index:1}.looks-still .looks-pin{position:static;height:auto;display:block;text-align:center;padding:24px 0}.looks-still .looks-pin>.say{position:static;margin:8px auto}.looks-pic{position:absolute;inset:calc(9vh + var(--say, 60px)) 24px 6vh;display:grid;place-items:center}.looks-pic>svg{max-width:460px;max-height:60vh!important;overflow:visible}.looks-still .looks-pic{position:static;max-width:240px;margin:0 auto 40px}');
    on('story', host, (e) => {
      // Told to go into an empty box or a canvas, with its lines elsewhere on the page: it goes where the lines are.
      if (!e.querySelector('.say') && !e.children.length) { const first = document.querySelector('.say'), all = first ? [...first.parentElement.children].filter((c) => c.classList.contains('say')) : []; if (!first) throw new Error('its lines have to be in it, each an element of class "say".'); const box = document.createElement('div'); box.id = e.id; e.remove(); first.before(box); box.append(...all); e = box; }
      e.classList.add('looks-story'); const pin = document.createElement('div'); pin.className = 'looks-pin'; pin.append(...e.childNodes); e.append(pin);
      let says = [...pin.querySelectorAll('.say')]; if (!says.length) { says = [...pin.children].filter((c) => (pictures.length ? !(c instanceof SVGElement) : /^(P|H[1-6])$/.test(c.tagName))); for (const s of says) s.classList.add('say'); }
      const n = says.length, list = [...steps]; if (pictures.length > n) wrong(`Looks.story: ${pictures.length} pictures for ${n} lines. Each picture goes with one element of class "say".`);
      // Lines first, then the colour, as a hand would. The first picture is there when the page opens.
      pictures.slice(0, n).forEach((name, i, all) => {
        // A picture there isn't: what the line itself speaks of, or none for this line, never no story.
        const of = known(name) || says[i].textContent.split(/[^\p{L}]+/u).map(known).find(Boolean); if (!of) { wrong(`Looks.story: there is no picture of "${name}". There are ${Object.keys(SHAPES).join(', ')}.`); return; }
        const box = document.createElement('div'); box.className = 'looks-pic'; says[i].after(box); const its = (c) => (Array.isArray(c) ? c[i % c.length] : c); sketch(box, { of, seed: 5 + i * 3, ...(fill && { fill: its(fill) }), ...(accent && { accent: its(accent) }), ...(colour && { colour }) }); if (calm.matches) return;
        const from = i / n, to = (i + 1) / n; if (i) for (const g of box.querySelectorAll('path')) { g.setAttribute('pathLength', 1); list.push([g, [{ strokeDasharray: '1 1', strokeDashoffset: 1, opacity: 0, fillOpacity: 0, offset: 0 }, { opacity: 1, offset: .02 }, { strokeDasharray: '1 1', strokeDashoffset: 0, fillOpacity: 0, offset: .65 }, { strokeDasharray: '1 1', strokeDashoffset: 0, opacity: 1, fillOpacity: 1, offset: 1 }], from, lerp(from, to, .62)]); }
        if (i < all.length - 1) list.push([box, 'hide', to - .05, to - .01]);
      });
      if (calm.matches) e.classList.add('looks-still'); else { e.style.height = screens * 100 + 'vh'; says.forEach((s, i) => { if (i) list.push([s, 'show', i / n - .025, i / n + .025]); if (i < n - 1) list.push([s, 'hide', (i + 1) / n - .05, (i + 1) / n - .01]); }); }
      const met = new Set(), runs = [];
      for (const [sel, move, from = 0, to = 1, origin] of list) {
        const frames = typeof move === 'string' ? MOVES[move] : move; if (!frames) { wrong(`Looks.story: there is no move "${move}". There are ${Object.keys(MOVES).join(', ')}, or give keyframes.`); continue; }
        let got = typeof sel === 'string' ? [...pin.querySelectorAll(sel)] : [sel]; if (!got.length) { wrong(`Looks.story: nothing in it matches "${sel}".`); continue; }
        if (move === 'draw') { got = got.flatMap((g) => (g.getTotalLength ? [g] : [...g.querySelectorAll('path,line,polyline,polygon,circle,ellipse,rect')])); for (const g of got) { g.setAttribute('pathLength', 1); const c = getComputedStyle(g); if (c.stroke === 'none') { g.style.stroke = c.fill === 'none' ? 'currentColor' : c.fill; g.style.strokeWidth = 4; } } }          // a line without a colour drew itself unseen
        for (const g of got) {
          if (g instanceof SVGElement && move !== 'draw') { g.style.transformBox = origin && /px/.test(origin) ? 'view-box' : 'fill-box'; g.style.transformOrigin = origin || 'center'; } else if (origin) g.style.transformOrigin = origin;
          // A second step on the same thing stays out of the way until its turn.
          const a = g.animate(frames, { delay: Math.max(0, from) * 1000, duration: Math.max(1, (to - Math.max(0, from)) * 1000), fill: met.has(g) ? 'forwards' : 'both', easing: 'cubic-bezier(.33, 0, .2, 1)' }); met.add(g); a.pause(); runs.push(a);
        }
      }
      if (calm.matches) { for (const a of runs) a.currentTime = 1000; return; }
      let now = -1, want = 0, id = 0, was = 0;
      const read = () => { const b = e.getBoundingClientRect(); want = clamp(-b.top / Math.max(1, b.height - innerHeight)); if (!id) { was = performance.now(); id = requestAnimationFrame(move); } };
      const move = (t) => { id = 0; now = now < 0 ? want : now + (want - now) * (1 - Math.exp((was - t) / 70)); was = t; if (Math.abs(want - now) < .0005) now = want; for (const a of runs) a.currentTime = now * 1000; if (now !== want) id = requestAnimationFrame(move); };
      addEventListener('scroll', read, { passive: true }); const tall = () => pin.style.setProperty('--say', Math.max(0, ...says.map((s) => s.offsetHeight)) + 'px'); tall(); addEventListener('resize', () => { tall(); read(); }); read();
    });
  }

  // ── A line figure out of solids ────────────────────────────────────────────
  // Places that are ready, as [x, y, z, wide, deep, high, name]. Parts with one name are one thing: they light up and lift together.
  const legged = (x, y, z, w, d, h, name) => [[x + 2, y + 2, z, 3, 3, h], [x + w - 5, y + 2, z, 3, 3, h], [x + 2, y + d - 5, z, 3, 3, h], [x + w - 5, y + d - 5, z, 3, 3, h], [x, y, z + h, w, d, 3]].map((b) => [...b, name]);
  const books = (x, y, z, w, d, seed, name, along = 'x') => { const r = rng(seed), out = []; for (let k = 1; k < w - 5;) { const t = 3 + Math.floor(r() * 3), h = 11 + Math.floor(r() * 6); if (r() < .9 && k + t < w) out.push(along === 'x' ? [x + k, y, z, t, d, h, name] : [x, y + k, z, d, t, h, name]); k += t; } return out; };
  const shelf = (x, y, z, w, name, seed, rows = 4) => [[x, y, z, 2, 14, rows * 21 + 2, name], ...Array.from({ length: rows }, (_, i) => [[x + 2, y, z + i * 21, w - 4, 14, 2, name], ...books(x + 2, y, z + i * 21 + 2, w - 4, 11, seed + i, name)]).flat(), [x + w - 2, y, z, 2, 14, rows * 21 + 2, name], [x + 2, y, z + rows * 21, w - 4, 14, 2, name]];
  const room = (w, d, h) => [[0, 0, 0, w, d, 6], [0, 0, 6, w, 4, h], [0, 4, 6, 4, d - 4, h]];
  const PLACES = {
    library: () => [...room(204, 160, 100), ...shelf(12, 4, 6, 56, 'Novels', 3), ...shelf(74, 4, 6, 56, 'Poetry', 11), ...shelf(136, 4, 6, 56, 'Travel', 23), ...legged(74, 66, 6, 78, 40, 26, 'Reading table'), [84, 76, 35, 18, 13, 2, 'Reading table'], [112, 88, 35, 13, 10, 5, 'Reading table'], ...legged(86, 116, 6, 22, 20, 14, 'Reading table'), [86, 136, 6, 22, 3, 38, 'Reading table'], ...legged(122, 116, 6, 22, 20, 14, 'Reading table'), [122, 136, 6, 22, 3, 38, 'Reading table'],
      [16, 52, 6, 30, 40, 13, 'Armchair'], [10, 52, 6, 6, 40, 34, 'Armchair'], [16, 46, 6, 30, 6, 22, 'Armchair'], [16, 92, 6, 30, 6, 22, 'Armchair'], [22, 116, 6, 12, 12, 2, 'Lamp'], [26.5, 120.5, 8, 3, 3, 54, 'Lamp'], [18, 112, 62, 20, 20, 15, 'Lamp']],
    house: () => [[0, 0, 0, 210, 180, 5, 'Garden'], [34, 34, 5, 112, 92, 52, 'Downstairs'], [58, 126, 5, 18, 2, 36, 'Front door'], [58, 128, 5, 18, 50, 1, 'Front door'], [88, 126, 22, 42, 2, 22, 'Downstairs'], [146, 52, 22, 2, 46, 22, 'Downstairs'], [30, 30, 57, 120, 100, 4, 'Downstairs'], [50, 34, 61, 92, 70, 42, 'Upstairs'], [64, 104, 74, 26, 2, 18, 'Upstairs'], [102, 104, 74, 26, 2, 18, 'Upstairs'], [142, 46, 74, 2, 40, 18, 'Upstairs'], [46, 30, 103, 100, 78, 5, 'Roof'], [62, 42, 108, 13, 13, 17, 'Roof'], [90, 50, 108, 40, 30, 2, 'Roof'],
      [172, 30, 5, 6, 6, 24, 'Garden'], [158, 16, 29, 34, 34, 36, 'Garden'], [166, 24, 65, 18, 18, 12, 'Garden'], ...Array.from({ length: 6 }, (_, i) => [96 + i * 18, 168, 5, 12, 5, 11, 'Garden']), [168, 92, 5, 26, 52, 12, 'Garage'], [170, 100, 17, 22, 32, 10, 'Garage']],
    office: () => [...room(196, 150, 96), [58, 4, 46, 72, 1.5, 38, 'Window'], [93, 5.5, 46, 2, 1, 38, 'Window'], ...legged(48, 46, 6, 100, 40, 26, 'Desk'), [92, 56, 35, 12, 8, 2, 'Screen'], [96, 58, 37, 4, 3, 6, 'Screen'], [78, 57, 43, 42, 3, 25, 'Screen'], [82, 70, 35, 28, 10, 2, 'Desk'], [116, 70, 35, 6, 8, 2, 'Desk'], [58, 58, 35, 7, 7, 9, 'Coffee'], [86, 100, 6, 20, 20, 2, 'Chair'], [94, 108, 8, 4, 4, 13, 'Chair'], [83, 98, 21, 26, 24, 4, 'Chair'], [83, 122, 24, 26, 3, 28, 'Chair'],
      ...[0, 1].flatMap((i) => [[4, 40, 44 + i * 26, 14, 60, 2, 'Books'], ...books(4, 40, 46 + i * 26, 58, 11, 31 + i, 'Books', 'y')]), [160, 14, 6, 18, 18, 15, 'Plant'], [167, 21, 21, 4, 4, 8, 'Plant'], [156, 10, 29, 26, 26, 14, 'Plant'], [161, 15, 43, 16, 16, 12, 'Plant'], [14, 116, 6, 24, 20, 32, 'Drawers'], [38, 119, 11, 1.5, 14, 1.5, 'Drawers'], [38, 119, 25, 1.5, 14, 1.5, 'Drawers']],
    city: () => { const r = rng(14), out = [[0, 0, 0, 216, 176, 4]], own = { 6: ['Tower', 26, 26, 112], 16: ['Town hall', 34, 34, 34], 13: ['Station', 76, 30, 20], 9: ['Library', 34, 34, 30], 18: ['Park', 34, 34, 3] }; for (let j = 0; j < 4; j++) for (let i = 0; i < 5; i++) { const k = j * 5 + i, x = 8 + i * 42, y = 8 + j * 42; if (k === 14) continue; const o = own[k], [w, d, h] = o ? o.slice(1) : [22 + r() * 12, 22 + r() * 12, 14 + (.35 + r()) * 7 * (8 - i - j)]; out.push([x, y, 4, w, d, h, o && o[0]]); if (o && o[0] === 'Park') for (const [a, b, c] of [[4, 5, 14], [18, 8, 18], [8, 21, 16], [22, 22, 12]]) out.push([x + a + 3, y + b + 3, 7, 2, 2, 6, 'Park'], [x + a, y + b, 13, 8, 8, c, 'Park']); else if (o && o[0] === 'Town hall') out.push([x + 11, y + 11, 38, 12, 12, 24, 'Town hall'], [x + 15, y + 15, 62, 4, 4, 14, 'Town hall']); else if (o && o[0] === 'Tower') out.push([x + 6, y + 6, 116, 14, 14, 12, 'Tower'], [x + 12, y + 12, 128, 2, 2, 22, 'Tower']); else if (!o && h > 36) out.push([x + 5, y + 5, 4 + h, w * .4, d * .4, 6]); } return out; },
    warehouse: () => { const r = rng(6), out = [[0, 0, 0, 220, 170, 5]]; ['Goods in', 'In stock', 'Goods out'].forEach((name, i) => { const y = 10 + i * 42; for (let l = 0; l < 3; l++) { for (let k = 0; k < 6; k++) if (r() < .84) out.push([12 + k * 21, y + 3, 7 + l * 25, 16, 15, 12 + Math.floor(r() * 7), name]); out.push([8, y, 5 + l * 25, 130, 21, 2, name]); } for (const [x, d] of [[5, 0], [5, 19], [138, 0], [138, 19]]) out.push([x, y + d, 5, 3, 2, 72, name]); }); return [...out, [160, 24, 14, 32, 64, 44, 'Lorry'], [162, 88, 14, 28, 20, 30, 'Lorry'], [162, 28, 5, 4, 12, 9, 'Lorry'], [186, 28, 5, 4, 12, 9, 'Lorry'], [162, 92, 5, 4, 12, 9, 'Lorry'], [186, 92, 5, 4, 12, 9, 'Lorry'], [156, 130, 5, 26, 22, 3, 'Pallet'], [158, 132, 8, 11, 18, 13, 'Pallet'], [170, 132, 8, 10, 18, 17, 'Pallet']]; },
  };
  /** Boxes seen from above at an angle, in thin lines. of: one of PLACES, its named parts called and told of by names and say, in their order. Or blocks: { at: [x, y, z], size: [wide, deep, high], name }. The named ones answer the pointer
   *  and the arrow keys, and their name is said under the figure. x runs to the lower right, y to the lower left, z up. */
  function figure(host, { of, names = [], say: tells = [], blocks = [], rest = null, lift = 12, line = '#5b625e', bright = '#f4f1e6', ground, label } = {}) {
    css('.looks-figure svg{display:block;width:100%;height:auto;max-height:70vh;touch-action:pan-y}.looks-figure path{stroke-width:1.25;stroke-linejoin:round;stroke-linecap:round;vector-effect:non-scaling-stroke}.looks-figure .looks-name{margin:8px 0 0;text-align:center;min-height:1.5em;font-variant-numeric:tabular-nums}');
    on('figure', host, (e) => {
      if (of) {
        const k = String(of).toLowerCase().trim(); if (!PLACES[k]) throw new Error(`there is no ready "${of}". There are ${Object.keys(PLACES).join(', ')}. Build another from blocks.`);
        const all = PLACES[k](), known = [...new Set(all.map((b) => b[6]).filter(Boolean))].sort((a, b) => (k === 'city' ? (a > b ? 1 : -1) : 0)), told = (list, n, i) => (Array.isArray(list) ? list[i] : list[n]);
        blocks = all.map(([x, y, z, w, d, h, n]) => { const i = known.indexOf(n); return { at: [x, y, z], size: [w, d, h], name: n && (told(names, n, i) || n), say: n && told(tells, n, i) }; }); label = label || `${of}, drawn in thin lines: ${[...new Set(blocks.map((b) => b.name).filter(Boolean))].join(', ')}`;
      }
      if (!blocks.length || blocks.some((b) => !(b.at && b.size && b.at.length === 3 && b.size.length === 3))) throw new Error('every block needs at: [x, y, z] and size: [wide, deep, high].');
      e.classList.add('looks-figure'); const back = ground || groundOf(e), C = Math.cos(Math.PI / 6), at = (x, y, z) => [(x - y) * C, (x + y) * .5 - z], svg = el('svg', { role: 'img', 'aria-label': label || e.getAttribute('aria-label') || blocks.map((b) => b.name).filter(Boolean).join(', ') }, e), said = document.createElement('p');
      said.className = 'looks-name'; said.setAttribute('aria-live', 'polite'); e.append(said);
      const pts = (b, z) => { const [x, y] = b.at, [w, d, h] = b.size; return { t: [[x, y, z + h], [x + w, y, z + h], [x + w, y, z], [x + w, y + d, z], [x, y + d, z], [x, y + d, z + h]], in: [[x, y + d, z + h], [x + w, y, z + h], [x + w, y + d, z]], c: [x + w, y + d, z + h] }; };
      // Outline first, then three creases, each a line of its own so that none cuts a hole in the fill.
      const path = (b, z) => { const p = pts(b, z), s = (q) => at(...q).map(round).join(' '); return `M${p.t.map(s).join('L')}Z` + p.in.map((q) => `M${s(p.c)}L${s(q)}`).join(''); };
      // What stands behind is drawn first: one is behind another when it ends before the other begins, on any of the three ways.
      const behind = (a, b) => a.at[0] + a.size[0] <= b.at[0] + .01 || a.at[1] + a.size[1] <= b.at[1] + .01 || a.at[2] + a.size[2] <= b.at[2] + .01, left = [...blocks], order = [];
      while (left.length) { let i = left.findIndex((b) => left.every((o) => o === b || behind(b, o) && !behind(o, b) || !behind(o, b))); if (i < 0) i = left.map((b, k) => [b.at[0] + b.at[1] + b.at[2], k]).sort((p, q) => p[0] - q[0])[0][1]; order.push(...left.splice(i, 1)); }
      const items = order.map((b) => ({ b, p: el('path', { fill: b.fill || back, stroke: line }, svg), up: 0, v: 0, mid: at(b.at[0] + b.size[0] / 2, b.at[1] + b.size[1] / 2, b.at[2] + b.size[2]) })), all = items.filter((i) => i.b.name), named = [...new Set(blocks.map((b) => b.name).filter(Boolean))].map((n) => all.find((i) => i.b.name === n)), same = (i, j) => !!j && !!i.b.name && i.b.name === j.b.name;
      const box = order.flatMap((b) => pts(b, b.at[2]).t.map((q) => at(...q))), xs = box.map((p) => p[0]), ys = box.map((p) => p[1]), x0 = Math.min(...xs) - 8, y0 = Math.min(...ys) - lift - 8; svg.setAttribute('viewBox', [x0, y0, Math.max(...xs) - x0 + 8, Math.max(...ys) - y0 + 8].map(round).join(' '));
      const home = named.find((i) => i.b.name === rest) || named[typeof rest === 'number' ? rest : 0]; let chosen = home, over = false, id = 0, last = 0;
      const put = (i) => i.p.setAttribute('d', path(i.b, i.b.at[2] + i.up)); items.forEach(put);
      const say = () => { for (const i of items) i.p.setAttribute('stroke', same(i, chosen) ? bright : line); said.textContent = chosen ? chosen.b.say ? `${chosen.b.name}: ${chosen.b.say}` : chosen.b.name : ''; };
      const step = (now) => { const dt = Math.min(.032, (now - last) / 1000 || .016); last = now; let busy = false; for (const i of all) { const to = over && same(i, chosen) ? lift : 0; i.v += ((to - i.up) * 140 - i.v * 20) * dt; i.up += i.v * dt; if (Math.abs(to - i.up) + Math.abs(i.v) > .05) busy = true; else i.up = to; put(i); } id = busy ? requestAnimationFrame(step) : 0; };
      const wake = () => { say(); if (!calm.matches && !id) { last = performance.now(); id = requestAnimationFrame(step); } };
      // Aim at where a thing rests, never at where it is just now, or it flickers at the edge.
      const inside = (i, x, y) => { const q = pts(i.b, i.b.at[2]).t.map((p) => at(...p)); let c = false; for (let a = 0, b = q.length - 1; a < q.length; b = a++) if ((q[a][1] > y) !== (q[b][1] > y) && x < (q[b][0] - q[a][0]) * (y - q[a][1]) / (q[b][1] - q[a][1]) + q[a][0]) c = !c; return c; };
      const aim = (v) => { const m = svg.getScreenCTM(); if (!m) return; const p = new DOMPoint(v.clientX, v.clientY).matrixTransform(m.inverse()), hit = [...items].reverse().find((i) => inside(i, p.x, p.y)); if (hit && hit.b.name) { chosen = named.find((i) => same(i, hit)); over = true; } else { over = false; chosen = home; } wake(); };
      svg.addEventListener('pointermove', aim); svg.addEventListener('pointerdown', aim); svg.addEventListener('pointerleave', () => { over = false; chosen = home; wake(); });
      if (named.length > 1) { svg.tabIndex = 0; svg.addEventListener('keydown', (v) => { const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[v.key]; if (by) { v.preventDefault(); chosen = named[(named.indexOf(chosen) + by + named.length) % named.length]; over = true; wake(); } }); }
      say();
    });
  }

  // ── Characters ─────────────────────────────────────────────────────────────
  // One of SHAPES as light and shade: what is nearer the top left is lighter.
  const picture = (shape) => (c, w, h) => {
    const k = Math.min(w / 124, h * .96 / 100); c.translate((w - 120 * k) / 2, (h - 100 * k) / 2); c.scale(k, k); c.lineJoin = c.lineCap = 'round';
    const g = [['#4a4a4a', '#161616'], ['#a4a4a4', '#3a3a3a'], ['#6e6e6e', '#262626']].map(([a, b]) => { const x = c.createLinearGradient(20, 5, 95, 95); x.addColorStop(0, a); x.addColorStop(1, b); return x; });
    for (const [d, f] of shape) { const p = new Path2D(d); if (f != null) { c.fillStyle = g[f]; c.fill(p); } c.strokeStyle = '#fff'; c.lineWidth = 3; c.stroke(p); }
  };
  /** A picture out of characters, in a <pre>. `draw(c, w, h, t)` paints it with ordinary canvas commands in greys on black (white is full);
   *  or a picture or canvas on the page, or the name of one of SHAPES. Light picks the character. */
  function ascii(pre, draw, { cols = 92, rows = 26, fps = 12, ramp = ' .:-=+*#%@', start = 1.1 } = {}) {
    css('.looks-ascii{margin:0;width:max-content;max-width:none;line-height:1;font-family:ui-monospace,"Cascadia Code",Menlo,Consolas,monospace;letter-spacing:0;user-select:none;overflow:hidden}');
    on('ascii', pre, (e) => {
      const box = e.parentElement; const named = typeof draw === 'string' && (SHAPES[known(draw)] || null); if (named) draw = picture(named); const fixed = typeof draw !== 'function', src = fixed ? find(draw)[0] : null; if (fixed && !src) throw new Error('give it a drawing function, or a picture that is on the page.');
      e.classList.add('looks-ascii'); if (!e.getAttribute('role')) e.setAttribute('role', 'img');
      // A picture on a light ground: the ink is dark there, so the thickest character stands for its darkest place. In a drawing white is the ink, always.
      const flip = src && light(groundOf(e)) > .4, marks = [...(flip ? [...ramp].reverse().join('') : ramp)], cv = document.createElement('canvas'), c = cv.getContext('2d', { willReadFrequently: true }); let N = 0, t = start, seen = true;
      const paint = () => {
        const w = N * 4, h = rows * 8; if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = 1; c.fillStyle = flip ? '#fff' : '#000'; c.fillRect(0, 0, w, h); c.fillStyle = c.strokeStyle = '#fff';
        if (src) { const sw = src.naturalWidth || src.width, sh = src.naturalHeight || src.height, k = Math.min(w / sw, h / sh); if (!sw) return; c.drawImage(src, (w - sw * k) / 2, (h - sh * k) / 2, sw * k, sh * k); } else draw(c, w, h, t);
        const d = c.getImageData(0, 0, w, h).data; let s = '';
        for (let y = 0; y < rows; y++) { for (let x = 0; x < N; x++) { let v = 0; for (let j = 0; j < 8; j += 2) for (let i = 0; i < 4; i++) { const o = ((y * 8 + j) * w + x * 4 + i) * 4; v += d[o] * .3 + d[o + 1] * .59 + d[o + 2] * .11; } s += marks[Math.min(marks.length - 1, Math.floor(v / 4080 * marks.length))]; } s += '\n'; }
        e.textContent = s;
      };
      const fit = () => { const wide = box.clientWidth - parseFloat(getComputedStyle(box).paddingLeft) * 2, n = wide < 560 ? Math.min(cols, 60) : cols; if (n !== N) { N = n; paint(); } e.style.fontSize = '10px'; e.style.fontSize = clamp(wide / e.offsetWidth * 10, 5, 20) + 'px'; };
      new ResizeObserver(fit).observe(box); new IntersectionObserver(([x]) => { seen = x.isIntersecting; }).observe(e); fit(); if (src && !src.complete && src.tagName === 'IMG') src.addEventListener('load', paint);
      if (!fixed) setInterval(() => { if (seen && !calm.matches && !document.hidden) { t += 1 / fps; paint(); } }, 1000 / fps);
    });
  }

  // ── Patterns ───────────────────────────────────────────────────────────────
  // Each part fills one square of 60. Quarter rounds join their neighbours whichever way they lie.
  const TILES = { quarter: 'M0 0H60A60 60 0 0 1 0 60Z', arch: 'M0 0H60A60 60 0 0 1 0 60ZM0 0H30A30 30 0 0 1 0 30Z', leaf: 'M0 0A60 60 0 0 0 60 60A60 60 0 0 0 0 0Z', half: 'M0 0H60L0 60Z', dot: 'M30 6A24 24 0 1 1 29.9 6Z', ring: 'M30 4A26 26 0 1 1 29.9 4ZM30 18A12 12 0 1 1 29.9 18Z', bar: 'M0 0H60V20H0ZM0 40H60V60H0Z', petal: 'M0 0H30A30 30 0 0 1 30 60A30 30 0 0 1 0 30Z', square: 'M12 12H48V48H12Z', wave: 'M0 0H60V30A30 30 0 0 1 0 30Z' };
  /** A pattern from a number, as SVG in `host`: the same number is the same pattern. tiles: names above or path data in a 60 by 60 square.
   *  Gives { seed, draw(seed), another(), save(name) }. */
  function pattern(host, { seed = 1207, ground = '#f3ead8', inks = ['#1f4e4a', '#1f4e4a', '#d98e32', '#8fb0a1'], rare = '#c8452d', tiles, cols = 14, rows = 7, number } = {}) {
    const S = 60, chosen = tiles && tiles.map((t) => TILES[t] || (/^\s*M/.test(t) ? t : wrong(`Looks.pattern: there is no tile "${t}". There are ${Object.keys(TILES).join(', ')}, or give path data.`))).filter(Boolean); let svg = null;
    const me = { seed, draw(n) {
      me.seed = n; if (!svg) return; const r = rng(n), pick = (a) => a[Math.floor(r() * a.length)], names = Object.keys(TILES), kit = chosen && chosen.length ? chosen : [TILES[pick(names.slice(0, 3))], TILES[pick(names.slice(0, 4))]], free = Array(cols * rows).fill(true);
      svg.replaceChildren(); svg.setAttribute('viewBox', `0 0 ${cols * S} ${rows * S}`); svg.setAttribute('aria-label', `Pattern number ${n}`);
      const put = (d, fill, x, y, size, turn) => el('path', { d, fill, stroke: fill, 'stroke-width': .7, 'fill-rule': 'evenodd', transform: `translate(${x * S} ${y * S}) scale(${size}) rotate(${turn * 90} 30 30)` }, svg);
      put(`M0 0H${cols * S}V${rows * S}H0Z`, ground, 0, 0, 1, 0); const flow = r() * 6;                          // neighbours turn nearly alike: this is the order
      for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) {
        if (!free[y * cols + x]) continue; const big = r() < .07 && x < cols - 1 && y < rows - 1 && free[y * cols + x + 1]; if (big) for (const [a, b] of [[1, 0], [0, 1], [1, 1]]) free[(y + b) * cols + x + a] = false;
        const turn = r() < .8 ? Math.floor((Math.sin(x * .7 + flow) + Math.cos(y * .9 + flow) + 2) * 1.99) % 4 : Math.floor(r() * 4), odd = !!rare && r() < .08; put(odd && !big ? TILES.dot : pick(kit), odd ? rare : pick(inks), x, y, big ? 2 : 1, turn);
      }
      if (number) for (const o of find(number)) o.textContent = `No. ${n}`;
    }, another() { me.draw(1 + Math.floor(Math.random() * 9999)); }, save(name = 'pattern.svg') { if (svg) keep(new Blob([new XMLSerializer().serializeToString(svg)], { type: 'image/svg+xml' }), /\.svg$/.test(name) ? name : name + '.svg'); } };
    on('pattern', host, (e) => { svg = e instanceof SVGSVGElement ? e : el('svg', { style: 'display:block;width:100%;height:auto' }, e); svg.setAttribute('role', 'img'); me.draw(me.seed); }); return me;
  }
  function keep(blob, name) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); }

  // ── A route as a poster ────────────────────────────────────────────────────
  /** lines: { at: [[longitude, latitude], …], rank: 0 (a path) to 4 (the route itself) }. Gives { save(name) }, a PNG for printing. */
  function poster(host, { title = '', under: small = '', lines = [], ground = '#16323f', ink: pale = '#f3e9d2', route = '#f2b134', roads, coordinates = true } = {}) {
    const me = { save(name = 'poster.png') { const big = document.createElement('canvas'); paint(big, 2400, 3200); big.toBlob((b) => keep(b, /\.png$/.test(name) ? name : name + '.png')); } };
    const inks = [...(roads || [.16, .3, .5, .72].map((t) => between(ground, pale, t))), route], wide = [.8, 1.3, 2.2, 3.4, 5];
    function paint(canvas, W, H) {
      canvas.width = W; canvas.height = H; const c = canvas.getContext('2d'), u = W / 480, all = lines.flatMap((l) => l.at), lon = all.map((p) => p[0]), lat = all.map((p) => p[1]), min = (a) => a.reduce((x, y) => Math.min(x, y)), max = (a) => a.reduce((x, y) => Math.max(x, y));
      const cx = (min(lon) + max(lon)) / 2, cy = (min(lat) + max(lat)) / 2, squeeze = Math.cos(cy * Math.PI / 180);      // a degree east is shorter than a degree north
      const k = Math.min(W * .8 / ((max(lon) - min(lon)) * squeeze || 1e-6), H * .66 / (max(lat) - min(lat) || 1e-6)), at = ([a, b]) => [W / 2 + (a - cx) * squeeze * k, H * .43 - (b - cy) * k];
      c.fillStyle = ground; c.fillRect(0, 0, W, H); c.lineJoin = c.lineCap = 'round';
      for (const l of [...lines].sort((a, b) => (a.rank ?? 4) - (b.rank ?? 4))) { const q = clamp(Math.round(l.rank ?? 4), 0, 4); c.beginPath(); l.at.forEach((p, i) => c[i ? 'lineTo' : 'moveTo'](...at(p))); c.strokeStyle = l.colour || inks[q]; c.lineWidth = wide[q] * u; c.stroke(); }
      const g0 = hex(ground), fade = (y0, y1) => { const g = c.createLinearGradient(0, y0, 0, y1); g.addColorStop(0, g0 + '00'); g.addColorStop(1, g0); c.fillStyle = g; c.fillRect(0, Math.min(y0, y1), W, Math.abs(y1 - y0)); };
      fade(H * .7, H * .83); c.fillStyle = ground; c.fillRect(0, H * .83 - 1, W, H); fade(H * .12, 0); c.fillStyle = pale; c.textAlign = 'center';
      const say = (s, y, size, gap, weight = 400) => { c.letterSpacing = gap * u + 'px'; const font = () => { c.font = `${weight} ${size * u}px "Avenir Next", "Segoe UI", system-ui, sans-serif`; }; font(); while (c.measureText(s).width > W * .86 && size > 9) { size--; font(); } c.fillText(s, W / 2 + gap * u / 2, y); };
      say(title.toUpperCase(), H * .885, 30, 9, 600); c.fillRect(W * .42, H * .905, W * .16, u); say(small, H * .935, 13, 1.5); if (coordinates) say(`${Math.abs(cy).toFixed(4)}° ${cy < 0 ? 'S' : 'N'}  /  ${Math.abs(cx).toFixed(4)}° ${cx < 0 ? 'W' : 'E'}`, H * .96, 10, 1.5);
    }
    on('poster', host, (e) => {
      if (!lines.length || lines.some((l) => !(l.at && l.at.length > 1 && l.at.every((p) => p.length >= 2 && Math.abs(p[1]) <= 90)))) throw new Error('every line needs at: [[longitude, latitude], …] with two points or more. Longitude comes first.');
      let cv = e; if (!(e instanceof HTMLCanvasElement)) { cv = document.createElement('canvas'); e.append(cv); } cv.style.width ||= 'min(100%, 480px)'; cv.style.aspectRatio = '3 / 4'; cv.style.height = 'auto'; cv.style.display = 'block'; cv.style.marginInline ||= 'auto'; cv.setAttribute('role', 'img'); cv.setAttribute('aria-label', `${title}, ${small}: its route drawn as a poster`); paint(cv, 960, 1280);
    }); return me;
  }

  // ── Pixels ─────────────────────────────────────────────────────────────────
  // Scenes that are ready, 160 by 100, back to front. A model on a PC thought for five minutes about where a window goes and had not begun to write. The page
  // gives the sign, the hour, the weather and two colours, and may draw over it. Everything that moves is where it began at the last step.
  const [TOP, MID, LOW, STAR, DARK, WOOD, PLANK, WARM, LAMP, GLOW, PAPER, RED, GREEN, LEAF, FAR, WATER, GROUND, PATH, BLUE, WALL, PANE] = Array.from({ length: 21 }, (_, i) => i);
  const PALETTES = {
    night: ['#14162b', '#1f2345', '#2f3566', '#8f93c9', '#2a1a2c', '#5e3040', '#8c4a45', '#c9713f', '#f2a541', '#ffd97a', '#fff3cf', 0, '#17403f', '#2f6b52', '#1b1f3d', '#24386a', '#171a30', '#2c2f52', 0, '#4a2c44', '#ffc65c'],
    evening: ['#3b2a55', '#a34c62', '#f2a06a', '#ffd9a8', '#331f33', '#6b3a3f', '#a35d48', '#d9794a', '#f7b04e', '#ffe08c', '#fff1d6', 0, '#2f4a45', '#5a7d4e', '#6b3a5c', '#8a5470', '#3a2a40', '#5b4258', 0, '#7a4a55', '#ffd070'],
    day: ['#5fb0dd', '#93cfe8', '#d3edf0', '#fbfaf2', '#4a3038', '#8a5a3c', '#bd8856', '#7fb4c9', '#f2b84b', '#ffe59a', '#fffaf0', 0, '#3f7a4d', '#79ab57', '#9cc4bd', '#3f8fb5', '#7a9a58', '#cdb68c', 0, '#e6d3ae', '#8cc3d8'],
  };
  const SCENES = (() => {
    const cat = (p, x, y, f, body = WARM, eye = DARK, turn = 0) => { p.art(['a...a......', 'aaaaa......', 'abaab......', 'aaaaa......', '.aaaaaaa...', '.aaaaaaaa..', '.aaaaaaaa..', '.aa.aa.aa..'], x, y, { a: body, b: eye }); p.box(x + 9 + (Math.sin(turn * 3) > .3 ? 1 : 0), y + 1 + Math.round(Math.sin(turn * 3)), 1, 4, body); };
    const above = (p, o, f, to, moon = [132, 14]) => {
      p.sky([TOP, MID, LOW], 0, to);
      if (o.time === 'night') { p.stars(34, STAR, to * .6, f); p.disc(moon[0], moon[1], 5, PAPER); p.disc(moon[0] + 2, moon[1] - 1, 4, TOP); }
      else if (o.time === 'evening') { p.disc(moon[0] - 10, to - 14, 9, LAMP); p.disc(moon[0] - 10, to - 14, 7, GLOW); }
      else { p.disc(moon[0], moon[1], 6, GLOW); [[22, 14], [78, 9], [104, 24]].forEach(([x, y], i) => { const s = x + Math.round(Math.sin(o.turn + i * 2) * 3); p.disc(s, y, 4, STAR); p.disc(s + 6, y - 2, 5, STAR); p.disc(s + 13, y, 4, STAR); p.box(s - 4, y + 1, 22, 4, STAR); }); }
    };
    const lit = (o) => o.time !== 'day';
    const town = (p, o, y, seed = 4, tall = 24) => { const r = rng(seed); for (let x = -3; x < 160; x += 11) { const h = 20 + r() * tall; p.box(x, y - h, 10, h, FAR); for (let j = y - h + 4; j < y - 6; j += 5) for (const k of [2, 6]) { const v = r(), on = lit(o) ? v < .42 && Math.sin(o.turn + v * 90) > -.93 : false; if (on) p.box(x + k, j, 2, 2, WARM); } } };
    const puffs = (p, o, x, y, up = 24, n = 6, ink = STAR) => { for (let i = 0; i < n; i++) { const k = (o.at * 4 + i / n) % 1; if (k < .85) p.disc(x + Math.sin(k * 5 + i) * 2 + k * 5, y - k * up, k < .4 ? 1 : 2, ink); } };
    const steam = (p, o, x, y) => { for (let i = 0; i < 8; i++) { const k = (o.at * 4 + i / 8) % 1; if (k < .8) p.box(x + Math.sin(k * 7 + i) * 2.2, y - k * 13, k < .4 ? 2 : 1, 1, PAPER); } };
    const pine = (p, x, y, h, ink = GREEN) => { p.box(x - 1, y - 2, 2, 3, WOOD); for (let j = 0; j < h; j++) { const w = Math.round((j % Math.ceil(h / 3)) * .55 + j * .26) + 1; p.box(x - w, y - 2 - h + j, w * 2, 1, ink); if (j % 3 === 1) p.box(x - w + 1, y - 2 - h + j, Math.max(1, w - 1), 1, LEAF); } };
    const peak = (p, x, y, h, ink, snow) => { for (let j = 0; j < h; j++) p.box(x - j * 1.1, y - h + j, j * 2.2, 1, ink); if (snow) for (let j = 0; j < h * .3; j++) p.box(x - j * 1.1, y - h + j, j * (j % 3 ? 1.9 : 1.4), 1, snow); };
    const pane = (p, x, y, w, h) => { p.box(x, y, w, h, WOOD); p.box(x + 1, y + 1, w - 2, h - 2, PANE); p.box(x + w / 2, y + 1, 1, h - 2, WOOD); p.box(x + 1, y + h / 2, w - 2, 1, WOOD); };
    const HEADS = [RED, BLUE, GLOW, PAPER];
    const flowers = (p, o, x, y, n, k = 0) => { const s = Math.round(Math.sin(o.turn * 2 + x)); for (let i = 0; i < n; i++) { const a = x + i * 2, t = y - 5 - (i * 5 + k) % 4; p.box(a, t + 1, 1, y - t, LEAF); p.box(a - 1 + s, t, 3, 1, HEADS[(i + k) % 4]); p.box(a + s, t - 1, 1, 3, HEADS[(i + k) % 4]); p.box(a + s, t, 1, 1, LAMP); } };
    return {
      shop(p, f, o) {
        const g = 78, sign = String(o.sign || 'OPEN').slice(0, 26), say = `${o.sells || ''} ${o.sign || ''}`, w = Math.max(44, p.wide(sign) + 8), left = 80 - w / 2, what = /flow|flor|bloom|plant|garden/i.test(say) ? 'flowers' : /bak|bread|cake|pastr/i.test(say) ? 'bread' : /book|paper|record|vinyl/i.test(say) ? 'books' : 'cups';
        above(p, o, f, g); town(p, o, g); const [road, mark] = lit(o) ? [GROUND, PATH] : [PATH, PAPER]; p.box(0, g, 160, 22, road); p.box(0, g, 160, 2, mark); for (let x = 1; x < 160; x += 18) p.box(x, g + 10, 9, 1, mark);
        p.box(40, 42, 80, 37, DARK); p.box(41, 43, 78, 35, WALL); p.box(36, 36, 88, 7, DARK); p.box(37, 37, 86, 5, WOOD); if (lit(o)) p.glow(78, g + 3, 48, 13, WARM, WOOD);
        p.box(46, 52, 50, 22, DARK); p.box(47, 53, 48, 20, PANE); if (lit(o)) p.glow(71, 58, 26, 14, GLOW, PANE); p.box(100, 52, 15, 27, DARK); p.box(101, 53, 13, 26, WOOD); p.box(103, 55, 9, 10, PANE); p.box(111, 67, 1, 2, LAMP);
        if (what === 'flowers') { for (const x of [50, 60, 70, 80]) { p.box(x, 68, 9, 5, PLANK); flowers(p, o, x + 1, 67, 4, x); } }
        else if (what === 'bread') { for (const y of [60, 69]) { p.box(48, y + 3, 46, 1, WOOD); for (let x = 50; x < 90; x += 9) { p.box(x, y, 7, 3, PLANK); p.box(x + 1, y - 1, 5, 1, WARM); p.box(x + 2, y, 1, 1, GLOW); p.box(x + 4, y, 1, 1, GLOW); } } }
        else if (what === 'books') { const r = rng(9); for (const y of [62, 73]) { p.box(48, y, 46, 1, WOOD); for (let x = 49; x < 92; x += 3) { const h = 5 + Math.floor(r() * 4); p.box(x, y - h, 2, h, [RED, BLUE, WOOD, GREEN, PAPER][Math.floor(r() * 5)]); } } }
        else { p.box(48, 70, 46, 3, PLANK); p.box(60, 60, 7, 10, DARK); p.disc(63, 57, 3, PLANK); p.box(76, 67, 6, 3, PAPER); p.box(82, 68, 1, 1, PAPER); steam(p, o, 78, 66); }
        for (let i = 0; i < 11; i++) p.box(41.5 + i * 7, 45, 7, i % 2 ? 7 : 8, i % 2 ? PAPER : RED); p.box(41, 44, 78, 2, DARK);
        p.box(left, 25, w, 12, DARK); p.box(left + 1, 26, w - 2, 10, RED); p.text(sign, 80 - p.wide(sign) / 2, 28, PAPER); p.box(left + 4, 37, 1, 2, DARK); p.box(left + w - 5, 37, 1, 2, DARK);
        if (what === 'flowers') for (const [x, k] of [[26, 0], [40, 3], [120, 6]]) { p.box(x, g - 2, 10, 7, WOOD); p.box(x, g - 2, 10, 1, PLANK); flowers(p, o, x + 1, g - 3, 5, k); } else { p.box(24, g - 6, 13, 9, DARK); p.box(25, g - 5, 11, 6, PLANK); p.box(27, g - 3, 7, 1, PAPER); p.box(27, g - 1, 5, 1, PAPER); p.box(122, g - 1, 8, 6, WOOD); p.disc(126, g - 5, 4, GREEN); p.disc(125, g - 6, 2, LEAF); }
        p.box(144, 44, 1, 38, DARK); p.box(140, 42, 9, 2, DARK); p.box(142, 44, 5, 4, lit(o) ? GLOW : PAPER); if (lit(o)) p.glow(144, g + 4, 14, 5, LAMP, WARM); cat(p, 46, 28, f, o.time === 'day' ? DARK : WARM, o.time === 'day' ? GLOW : DARK, o.turn);
      },
      house(p, f, o) {
        above(p, o, f, 74); for (let x = 0; x < 160; x++) { const h = 12 + Math.sin(x * .045) * 7 + Math.sin(x * .11 + 2) * 3; p.box(x, 74 - h, 1, h, FAR); }
        p.box(0, 72, 160, 28, o.time === 'day' ? LEAF : GROUND); const r = rng(8); for (let i = 0; i < 70; i++) p.box(r() * 160, 74 + r() * 25, 2, 1, i % 3 ? GREEN : PATH);
        puffs(p, o, 101, 24); p.box(98, 25, 7, 16, DARK); p.box(99, 26, 5, 14, RED); p.box(58, 48, 54, 29, DARK); p.box(59, 48, 52, 28, WALL);
        for (let j = 0; j < 20; j++) { p.box(84 - 6 - j * 1.35, 29 + j, 14 + j * 2.7, 1, DARK); p.box(84 - 5 - j * 1.35, 29 + j, 12 + j * 2.7, 1, j % 4 === 3 ? WOOD : RED); }
        pane(p, 64, 53, 13, 12); pane(p, 94, 53, 13, 12); p.box(80, 56, 11, 21, DARK); p.box(81, 57, 9, 20, PLANK); p.box(88, 66, 1, 2, LAMP); p.box(83, 59, 5, 5, PANE); if (lit(o)) { p.glow(70, 80, 13, 5, WARM, WOOD); p.glow(100, 80, 13, 5, WARM, WOOD); }
        for (let j = 0; j < 23; j++) p.box(80 - j * .5, 77 + j, 11 + j * 1.1, 1, PATH); flowers(p, o, 63, 78, 6, 1); flowers(p, o, 96, 78, 6, 4);
        p.box(27, 52, 5, 28, WOOD); p.box(27, 52, 2, 28, PLANK); for (const [x, y, s] of [[29, 40, 13], [19, 47, 8], [39, 46, 9], [27, 32, 8]]) p.disc(x, y, s, GREEN); for (const [x, y, s] of [[25, 35, 5], [17, 44, 4], [36, 42, 4], [27, 28, 3]]) p.disc(x + Math.round(Math.sin(o.turn * 2) * .6), y, s, LEAF);
        for (let x = 116; x < 160; x += 6) { p.box(x, 72, 2, 10, PAPER); p.box(x - 2, 75, 7, 1, PAPER); p.box(x - 2, 79, 7, 1, PAPER); } cat(p, 124, 86, f, o.time === 'day' ? DARK : WARM, o.time === 'day' ? GLOW : DARK, o.turn);
      },
      camp(p, f, o) {
        above(p, o, f, 62, [28, 14]); peak(p, 118, 62, 40, FAR, STAR); peak(p, 70, 62, 28, FAR, STAR); peak(p, 152, 62, 26, FAR); p.box(0, 58, 160, 12, WATER); const r = rng(5); for (let i = 0; i < 26; i++) { const y = 59 + Math.floor(r() * 10); p.box(r() * 160 + Math.sin(o.turn * 2 + i) * 2, y, 4 + r() * 6, 1, i % 4 ? MID : STAR); }
        for (let x = -2; x < 164; x += 9) pine(p, x + (x % 4), 66 + (x % 3), 16 + (x * 7 % 9), GREEN); p.box(0, 67, 160, 33, GROUND); for (let i = 0; i < 60; i++) p.box(r() * 160, 69 + r() * 30, 3, 1, i % 2 ? PATH : GREEN);
        if (lit(o)) p.glow(98, 86, 40, 13, WARM, WOOD); pine(p, 12, 88, 44); pine(p, 148, 84, 36);
        for (let j = 0; j < 27; j++) { p.box(56 - j, 57 + j, j * 2 + 2, 1, RED); p.box(57 + j * .1, 57 + j, j * .95 + 1, 1, WOOD); } for (let j = 0; j < 18; j++) p.box(48 - j * .35, 66 + j, j * .7 + 1, 1, lit(o) ? GLOW : DARK); p.line(56, 54, 29, 85, DARK); p.line(56, 54, 84, 85, DARK);
        const k = rng(f % 12 + 40); for (let i = 0; i < 9; i++) { const h = 13 - Math.abs(i - 4) * 2.6 + k() * 4; p.box(94 + i, 86 - h, 1, h, RED); p.box(94 + i, 86 - h * .72, 1, h * .72, LAMP); if (i > 1 && i < 7) p.box(94 + i, 86 - h * .4, 1, h * .4, GLOW); } p.box(90, 86, 17, 2, WOOD); p.box(93, 84, 3, 2, PLANK); p.box(101, 84, 4, 2, PLANK);
        for (let i = 0; i < 7; i++) { const v = (o.at * 6 + i / 7) % 1; p.box(98 + Math.sin(i * 4 + v * 5) * 5, 76 - v * 26, 1, 1, v < .5 ? LAMP : RED); } p.box(112, 84, 18, 4, WOOD); p.box(112, 84, 18, 1, PLANK); cat(p, 115, 76, f, o.time === 'day' ? DARK : WARM, o.time === 'day' ? GLOW : DARK, o.turn);
      },
      sea(p, f, o) {
        const y0 = 58, x0 = o.time === 'evening' ? 40 : 50; above(p, o, f, y0, [50, 16]); p.box(0, y0, 160, 42, WATER); p.sky([WATER, WATER, o.time === 'day' ? WATER : TOP], y0, 100); const r = rng(6);
        for (let i = 0; i < 22; i++) { const y = y0 + 1 + i * 1.8, w = 2 + i * .55 + Math.sin(o.turn * 3 + i * 1.7) * 2; p.box(x0 - w, y, w * 2, 1, o.time === 'day' ? STAR : GLOW); } for (let i = 0; i < 44; i++) { const y = y0 + 1 + r() * 40, w = 3 + (y - y0) * .18; p.box(r() * 170 - 5 + Math.sin(o.turn * 2 + i) * 3, y, w, 1, i % 3 ? MID : STAR); }
        if (lit(o)) { const a = Math.cos(o.turn), s = Math.abs(a) * 120 + 6; for (let k = 0; k < s; k++) { const h = 2 + k * .16, x = 124 + (a < 0 ? -k : k); for (let j = -Math.round(h); j <= h; j++) { const y = Math.round(28 + j - k * .05); if (p.dith(x, y) < .62 * (1 - k / s) * (1 - Math.abs(j) / h * .5)) p.box(x, y, 1, 1, GLOW); } } }
        p.disc(126, 84, 17, DARK); p.disc(112, 88, 11, DARK); p.disc(142, 90, 14, DARK); p.box(100, 84, 60, 16, DARK); p.disc(122, 78, 7, WOOD); p.disc(138, 84, 5, WOOD);
        for (let y = 34; y < 74; y++) { const w = 5 + (y - 34) * .09; p.box(124 - w, y, w * 2, 1, Math.floor((y - 34) / 8) % 2 ? RED : PAPER); p.box(124 + w - 3, y, 3, 1, Math.floor((y - 34) / 8) % 2 ? WOOD : STAR); } p.box(117, 32, 15, 2, DARK); p.box(120, 24, 9, 8, DARK); p.box(121, 25, 7, 7, GLOW); p.box(119, 22, 11, 2, RED); p.box(122, 20, 5, 2, RED); p.box(122, 66, 4, 8, DARK);
        const b = Math.round(Math.sin(o.turn * 2)), x = 34; p.box(x + 9, 50 + b, 1, 24, DARK); for (let j = 0; j < 19; j++) { p.box(x + 11, 52 + j + b, j * .75, 1, PAPER); p.box(x + 8 - j * .5, 55 + j * .9 + b, j * .5, 1, RED); } for (let j = 0; j < 6; j++) p.box(x - 7 + j, 74 + j + b, 34 - j * 2, 1, j ? PLANK : PAPER); p.box(x - 10, 80, 40, 1, STAR); for (let i = 0; i < 3; i++) { const v = x + 40 + i * 9 + Math.sin(o.turn + i) * 4, u = 32 + i * 5; p.box(v, u, 2, 1, PAPER); p.box(v + 3, u, 2, 1, PAPER); p.box(v + 2, u + 1, 1, 1, PAPER); }
        for (let i = 0; i < 5; i++) p.box(98 + i * 13 + Math.sin(o.turn * 2 + i) * 2, 94 + (i % 2) * 2, 9, 1, STAR);
      },
      room(p, f, o) {
        p.box(0, 0, 160, 80, WALL); for (let x = 0; x < 160; x += 12) p.box(x, 0, 1, 72, DARK); p.box(0, 72, 160, 2, DARK); p.box(0, 74, 160, 26, WOOD); for (let y = 79; y < 100; y += 6) p.box(0, y, 160, 1, DARK);
        p.box(18, 8, 58, 48, DARK); p.box(19, 9, 56, 46, PLANK); p.view(21, 11, 52, 42, () => { above(p, o, f, 60, [58, 20]); town(p, o, 56, 4, 14); if (o.weather) o.falling(); }); p.box(46, 11, 2, 42, PLANK); p.box(21, 31, 52, 1, PLANK); p.box(15, 55, 64, 3, PLANK); p.box(15, 58, 64, 1, DARK); p.box(22, 49, 6, 6, RED); flowers(p, o, 23, 49, 3, 2);
        for (let i = 0; i < 12; i++) { const x = 84 + i * 6.4, y = 10 + Math.sin(i / 11 * Math.PI * 2) * 2 + Math.abs(i % 4 - 2); p.box(x, y - 1, 7, 1, DARK); p.box(x, y, 2, 2, Math.sin(o.turn * 2 + i * 1.7) > -.3 ? [GLOW, LAMP, RED][i % 3] : WOOD); }
        p.box(92, 34, 56, 2, PLANK); p.box(92, 36, 56, 1, DARK); const r = rng(12); for (let x = 95; x < 128; x += 3) { const h = 7 + Math.floor(r() * 5); p.box(x, 34 - h, 2, h, [RED, BLUE, GREEN, PAPER, WARM][Math.floor(r() * 5)]); } p.box(134, 28, 8, 6, PLANK); p.disc(138, 23, 5, GREEN); p.disc(136, 21, 2, LEAF); p.disc(140, 24, 2, LEAF);
        if (lit(o)) p.glow(98, 58, 22, 16, WOOD, WALL); p.box(86, 66, 66, 3, PLANK); p.box(86, 69, 66, 1, DARK); p.box(89, 69, 3, 17, DARK); p.box(146, 69, 3, 17, DARK); p.box(116, 49, 26, 16, DARK); p.box(117, 50, 24, 13, BLUE); for (let i = 0; i < 4; i++) p.box(119, 52 + i * 3, 6 + (i * 5 + Math.floor(o.at * 24)) % 14, 1, PAPER); p.box(127, 65, 4, 1, DARK); p.box(98, 52, 1, 14, DARK); p.box(94, 65, 9, 1, DARK); for (let j = 0; j < 6; j++) p.box(97 - j, 48 + j, 3 + j * 2, 1, RED); p.box(107, 62, 5, 4, PAPER); steam(p, o, 109, 61);
        for (let j = -7; j <= 7; j++) { const w = Math.sqrt(49 - j * j) * 5.4; p.box(56 - w, 88 + j, w * 2, 1, Math.abs(j) > 5 ? DARK : Math.abs(j) > 3 ? PAPER : RED); } const b = Math.sin(o.turn * 3) > 0 ? 1 : 0, c = o.time === 'day' ? DARK : WARM, e = o.time === 'day' ? PAPER : DARK;
        p.art(['.......kkkkkkkkk.....', '.....kkcccccccckkk...', 'k..kkccccccccccccckk.', 'ck.kckccccccccckcccck', 'ccccccccccccccckccccc', 'cccccccccccccccckcccc', 'ckckccccccccccccccccc', 'cccccckkkkkkkkcccccck', '.kcckccccccccccccckk.', '..kkkkkkkkkkkkkkkkk..'], 46, 80 - b, { c, k: e === PAPER ? WOOD : e }); if (b) p.box(48, 89, 17, 1, DARK); if (Math.sin(o.turn * 3) > .4) p.text('Z', 42, 72, PAPER);
      },
      city(p, f, o) {
        above(p, o, f, 80); town(p, o, 82, 4, 34); const r = rng(21); let x = -4; while (x < 160) { const w = 16 + Math.floor(r() * 12), h = 26 + Math.floor(r() * 30); p.box(x, 82 - h, w, h, DARK); p.box(x + 1, 83 - h, w - 2, h, WALL); if (r() < .5) { p.box(x + w / 2, 76 - h, 1, 7, DARK); if (Math.sin(o.turn * 4 + x) > 0) p.box(x + w / 2, 75 - h, 1, 1, RED); } else { p.box(x + 4, 78 - h, 7, 5, WOOD); p.box(x + 5, 83 - h, 1, 1, DARK); } for (let j = 86 - h; j < 74; j += 6) for (let k = 3; k < w - 4; k += 5) { const v = r(); p.box(x + k, j, 3, 3, lit(o) ? (v < .55 && Math.sin(o.turn + v * 80) > -.9 ? PANE : DARK) : PANE); } x += w + 1; }
        if (o.sign) { const w = p.wide(o.sign) + 8; p.box(80 - w / 2, 38, w, 12, DARK); if (Math.sin(o.turn * 9) > -.94) { p.box(80 - w / 2 + 1, 39, w - 2, 10, RED); p.text(o.sign, 80 - p.wide(o.sign) / 2, 41, PAPER); } else p.text(o.sign, 80 - p.wide(o.sign) / 2, 41, WOOD); }
        p.box(0, 70, 160, 3, DARK); for (let k = 6; k < 160; k += 26) p.box(k, 73, 3, 14, DARK); const t = Math.round(o.at * 280) - 100; for (let i = 0; i < 3; i++) { const a = t + i * 31; p.box(a, 58, 30, 12, i === 2 ? RED : PAPER); p.box(a, 66, 30, 2, RED); for (let k = 3; k < 27; k += 6) p.box(a + k, 61, 4, 4, lit(o) ? GLOW : BLUE); } const [road, mark] = lit(o) ? [GROUND, PATH] : [PATH, PAPER]; p.box(0, 87, 160, 13, road); p.box(0, 87, 160, 1, mark); for (let k = 4; k < 160; k += 16) p.box(k, 97, 8, 1, mark);
        for (const k of [20, 74, 128]) { p.box(k, 72, 1, 16, DARK); p.box(k - 2, 71, 5, 2, lit(o) ? GLOW : PAPER); if (lit(o)) p.glow(k, 90, 12, 4, LAMP, WOOD); } const u = 170 - Math.round(o.at * 2 % 1 * 200); p.box(u, 91, 16, 4, BLUE); p.box(u + 3, 88, 9, 3, PANE); p.box(u + 2, 95, 3, 1, DARK); p.box(u + 11, 95, 3, 1, DARK); p.box(u, 92, 1, 1, GLOW);
      },
    };
  })();
  // Six rows, each a number whose bits are its pixels; three wide unless a seventh sign says otherwise.
  const TINY = { A: '757755', B: '656566', C: '744447', D: '655556', E: '746447', F: '746444', G: '744557', H: '557755', I: '722227', J: '111157', K: '556655', L: '444447', M: 'hrllhh5', N: '9ddbb94', O: '755557', P: '757444', Q: '755573', R: '756655', S: '747117', T: '722222', U: '555557', V: '555552', W: 'hhllrh5', X: '552255', Y: '557222', Z: '712447', 0: '755557', 1: '262227', 2: '717447', 3: '717117', 4: '557111', 5: '747117', 6: '747557', 7: '711222', 8: '757557', 9: '757117', '!': '222202', '.': '000002', '-': '000700', "'": '220000', ':': '020020', '&': '252657', '?': '712202' };
  const FALL = { rain: (p, o, r) => { for (let i = 0; i < 70; i++) { const n = 9 + Math.floor(r() * 5), x = r() * 190, y = (r() + o.at * n) % 1; p.box(x - y * 24, y * 104, 1, 3, STAR); } }, snow: (p, o, r) => { for (let i = 0; i < 70; i++) { const n = 1 + Math.floor(r() * 3), x = r() * 160, y = (r() + o.at * n) % 1; p.box(x + Math.sin(y * 9 + i) * 3, y * 102, i % 5 ? 1 : 2, i % 5 ? 1 : 2, PAPER); } } };
  /** A small picture in whole pixels. of: one of SCENES, with time (day, evening, night), sign, sells, weather (rain, snow), colour and second. Or draw(p, f, steps) paints step f of a loop with p.box(x, y, w, h, colour), p.art(rows, x, y, { a: colour }), p.text(words, x, y, colour),
   *  p.disc, p.line, p.sky, p.stars and p.glow. A colour is its place in `colours`. */
  function pixels(host, { of, time = 'night', sign, sells, weather, colour = '#e0524d', second = '#5a8fd0', w = 160, h = 100, colours, steps = of ? 240 : 96, fps = 10, at = 6 } = {}, draw) {
    if (of) {
      const scene = SCENES[String(of).toLowerCase()], hour = PALETTES[String(time).toLowerCase()]; if (!scene) return wrong(`Looks.pixels: there is no scene "${of}". There are ${Object.keys(SCENES).join(', ')}. For another, draw it: Looks.pixels(host, { w, h, colours }, (p, f, steps) => { … }).`);
      if (!hour) return wrong(`Looks.pixels: time is ${Object.keys(PALETTES).join(', ')}, not "${time}".`); if (weather && !FALL[weather]) return wrong(`Looks.pixels: weather is ${Object.keys(FALL).join(' or ')}, not "${weather}".`);
      colours = hour.map((c, i) => c || (i === RED ? colour : second)); w = 160; h = 100; const own = draw;
      draw = (p, f, n) => { const o = { time: String(time).toLowerCase(), sign: sign && String(sign), sells, weather, at: f / n, turn: f / n * TAU }; o.falling = () => FALL[weather](p, o, rng(77)); scene(p, f, o); if (weather && scene !== SCENES.room) o.falling(); if (typeof own === 'function') own(p, f, n); };
    }
    const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5], PAL = (colours || ['#14162b', '#1f2345', '#2f3566', '#4a4f8a', '#6b4a6e', '#3a2235', '#5e3040', '#8c4a45', '#c9713f', '#f2a541', '#ffd97a', '#fff3cf', '#2f6b5e', '#e0524d']).map(hex);
    if (typeof draw !== 'function') return wrong(`Looks.pixels: name a scene with of (${Object.keys(SCENES).join(', ')}), or give your drawing as the last thing, (p, f) => { … }.`);
    css('.looks-pixels{display:block;image-rendering:pixelated;margin-inline:auto}');
    on('pixels', host, (e) => {
      let cv = e, box = e.parentElement; if (!(e instanceof HTMLCanvasElement)) { cv = document.createElement('canvas'); e.prepend(cv); box = e; } cv.width = w; cv.height = h; cv.classList.add('looks-pixels'); cv.setAttribute('role', 'img'); if (!cv.getAttribute('aria-label')) cv.setAttribute('aria-label', e.getAttribute('aria-label') || (of ? `A ${of} at ${time} in pixel art${sign ? `, with the sign ${sign}` : ''}` : 'A small picture in pixel art'));
      const c = cv.getContext('2d'), dith = (x, y) => BAYER[(y & 3) * 4 + (x & 3)] / 16, across = (ch) => +((TINY[ch] || '')[6] || 3), ink = (i) => { c.fillStyle = PAL[i] || (typeof i === 'string' ? hex(i) : PAL[0]); };
      const p = { w, h, dith,
        box(x, y, bw, bh, i) { ink(i); c.fillRect(Math.round(x), Math.round(y), Math.round(bw), Math.round(bh)); },
        art(rows, x, y, inks) { rows.forEach((row, j) => [...row].forEach((ch, k) => { if (inks[ch] != null) p.box(x + k, y + j, 1, 1, inks[ch]); })); },
        text(words, x, y, i, size = 1) { [...String(words).toUpperCase()].forEach((ch) => { const g = TINY[ch], n = across(ch); if (g) for (let j = 0; j < 6; j++) for (let k = 0; k < n; k++) if (parseInt(g[j], 32) >> (n - 1 - k) & 1) p.box(x + k * size, y + j * size, size, size, i); x += (n + 1) * size; }); return x; },
        wide: (words, size = 1) => [...String(words).toUpperCase()].reduce((n, ch) => n + across(ch) + 1, -1) * size,
        /** Draws go() inside a frame alone, as through a window. */
        view(x, y, vw, vh, go) { c.save(); c.beginPath(); c.rect(x, y, vw, vh); c.clip(); c.translate(x, y); go(); c.restore(); },
        disc(x, y, r, i) { ink(i); for (let j = -r; j <= r; j++) { const n = Math.round(Math.sqrt(Math.max(0, (r + .3) ** 2 - j * j))); c.fillRect(Math.round(x - n), Math.round(y + j), n * 2, 1); } },
        line(x1, y1, x2, y2, i) { ink(i); const n = Math.max(1, Math.round(Math.max(Math.abs(x2 - x1), Math.abs(y2 - y1)))); for (let k = 0; k <= n; k++) c.fillRect(Math.round(lerp(x1, x2, k / n)), Math.round(lerp(y1, y2, k / n)), 1, 1); },
        /** From the first colour at the top to the last at `to`, by dither and not by new colours. */
        sky(list, top = 0, to = h) { for (let y = top; y < to; y++) { const v = (y - top) / (to - top) * (list.length - 1); for (let x = 0; x < w; x++) { ink(list[clamp(Math.floor(v + dith(x, y)), 0, list.length - 1)]); c.fillRect(x, y, 1, 1); } } },
        stars(n, i, to = h / 2, f = 0, seed = 3) { const r = rng(seed); for (let k = 0; k < n; k++) { const x = r() * w, y = r() * to, s = r(); if (Math.sin(f / steps * TAU * 2 + s * 40) > -.7) p.box(Math.floor(x), Math.floor(y), 1, 1, i); } },
        /** Light that falls off by dither: on a street, round a lamp. */
        glow(x, y, rx, ry, inner, outer) { for (let b = Math.floor(y - ry); b <= y + ry; b++) for (let a = Math.floor(x - rx); a <= x + rx; a++) { const d = Math.hypot((a - x) / rx, (b - y) / ry); if (d < 1 && dith(a, b) < 1.15 - d) { ink(d < .45 ? inner : outer ?? inner); c.fillRect(a, b, 1, 1); } } },
      };
      // Whole numbers of real pixels, whatever the screen: a blown-up pixel is never 3.4 wide.
      const fit = () => { const k = devicePixelRatio || 1, s = getComputedStyle(box), room = box.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight), n = Math.max(1, Math.floor(Math.min(room, 960) * k / w)); cv.style.width = w * n / k + 'px'; cv.style.height = h * n / k + 'px'; };
      new ResizeObserver(fit).observe(box); fit(); let f = at, seen = true; const show = () => { c.clearRect(0, 0, w, h); draw(p, f, steps); }; show(); new IntersectionObserver(([x]) => { seen = x.isIntersecting; }).observe(cv);
      if (steps > 1) setInterval(() => { if (seen && !calm.matches && !document.hidden) { f = (f + 1) % steps; show(); } }, 1000 / fps);
    });
  }

  // ── Glass ──────────────────────────────────────────────────────────────────
  /** Turns a bar or a button into glass that bends what is behind it. Where a browser can't bend, it is frosted; for less transparency it is plain. */
  function glass(what, { rim = 18, bend = 34, frost = 2, tint = 'rgb(255 255 255 / .42)', ink: words } = {}) {
    css('.looks-glass{background:var(--glass);backdrop-filter:blur(14px) saturate(1.5);-webkit-backdrop-filter:blur(14px) saturate(1.5);border:0;box-shadow:inset 0 1px 0 rgb(255 255 255/.85),inset 0 0 0 1px rgb(255 255 255/.35),0 10px 30px rgb(16 32 31/.22)}@media(prefers-reduced-transparency:reduce){.looks-glass{background:#f4f8f7;backdrop-filter:none!important}}');
    const lens = (e) => {
      if (!CSS.supports('backdrop-filter', 'url(#x)') || !('chrome' in window || /Chrom/.test(navigator.userAgent)) || matchMedia('(prefers-reduced-transparency: reduce)').matches) return;
      const w = e.offsetWidth, h = e.offsetHeight; if (!w || w * h > 400000) return;
      const R = Math.min(parseFloat(getComputedStyle(e).borderRadius) || 0, h / 2, w / 2), id = 'looks-lens-' + w + 'x' + h + 'r' + Math.round(R), m = Object.assign(document.createElement('canvas'), { width: w, height: h }), c = m.getContext('2d'), px = c.createImageData(w, h);
      if (!document.getElementById(id)) {
        for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
          const qx = Math.abs(x + .5 - w / 2) - (w / 2 - R), qy = Math.abs(y + .5 - h / 2) - (h / 2 - R), ox = Math.max(qx, 0), oy = Math.max(qy, 0), len = Math.hypot(ox, oy);
          const deep = R - len - Math.min(Math.max(qx, qy), 0), g = Math.max(0, 1 - deep / rim), a = deep < 0 ? 0 : 1 - Math.sqrt(1 - g * g);   // how a round edge turns light
          const nx = len ? ox / len : +(qx > qy), ny = len ? oy / len : +(qy >= qx), i = (y * w + x) * 4; px.data[i] = 128 - 127 * a * nx * Math.sign(x + .5 - w / 2); px.data[i + 1] = 128 - 127 * a * ny * Math.sign(y + .5 - h / 2); px.data[i + 2] = 128; px.data[i + 3] = 255;
        }
        c.putImageData(px, 0, 0); const holder = el('svg', { width: 0, height: 0, style: 'position:absolute', 'aria-hidden': 'true' }, document.body), f = el('filter', { id, x: 0, y: 0, width: w, height: h, filterUnits: 'userSpaceOnUse', primitiveUnits: 'userSpaceOnUse', 'color-interpolation-filters': 'sRGB' }, holder);
        el('feImage', { href: m.toDataURL(), x: 0, y: 0, width: w, height: h, result: 'map' }, f); el('feGaussianBlur', { in: 'SourceGraphic', stdDeviation: frost, result: 'soft' }, f); el('feDisplacementMap', { in: 'soft', in2: 'map', scale: bend * 2, xChannelSelector: 'R', yChannelSelector: 'G' }, f);
      }
      e.style.backdropFilter = `url(#${id}) saturate(1.35)`;
    };
    on('glass', what, (e) => { e.classList.add('looks-glass'); e.style.background = ''; e.style.setProperty('--glass', tint); e.style.backgroundColor = matchMedia('(prefers-reduced-transparency: reduce)').matches ? '#f4f8f7' : tint; if (words) e.style.color = words; new ResizeObserver(() => lens(e)).observe(e); });
  }

  // ── A machine, cut open ────────────────────────────────────────────────────
  // Machines that are ready and run on their real numbers. names: the labels. words: the control, then what is read off. ctl: from, to, at first,
  // unit. make(m, name) draws it and gives step(seconds, v), which is the machine, and draw(v), which shows it and returns what to read.
  const MACHINES = {
    // Heating a litre from 20 to 95 degrees takes 314 kJ, so 900 watts bring up a litre in six minutes. Shown 25 times as fast.
    coffee: { h: 372, settle: 9, ctl: [0, 1200, 900, 'W'], label: 'A filter coffee machine cut open: water runs from the tank to the heater, rises hot, and drips through the coffee into the jug', names: ['Water tank', 'Heater', 'Hot water rises', 'Ground coffee', 'Jug', 'Hot plate'], words: ['Power', 'Water at the heater', 'Coming through', 'Jug', 'litres a minute'], make(m, name) {
      m.floor(346); m.box(150, 60, 120, 286, { fill: 'shade' }); m.box(150, 296, 312, 50, { fill: 'shade' }); m.box(150, 48, 300, 40, { fill: 'shade' });
      const tank = m.tank(162, 100, 74, 180, 1), cold = [[198, 281], [198, 322], [236, 322]], hot = [[236, 322], [254, 322], [254, 68], [375, 68], [375, 106]];
      m.pipe(cold, 9); m.pipe(hot, 9); const f1 = m.flow(cold, { colour: '#3f7f8c', wide: 4 }), f2 = m.flow(hot, { wide: 4 }); m.part('M208 334L214 312L222 334L230 312L238 334L246 312L252 334', { fill: 'none' }).setAttribute('stroke', '#b5431f');
      m.part('M318 112H432L388 182H362Z'); m.part('M329 130H421L390 179H360Z', { fill: '#6b4a35' }); m.box(362, 100, 26, 6, { fill: 'accent' }); m.box(306, 288, 138, 8, { fill: 'accent' });
      m.part('M434 214C470 212 470 268 434 266', { fill: 'none' }); const jug = m.tank(316, 200, 118, 86, 0, { colour: '#5a3a28' }), drip = m.flow([[375, 186], [375, 282]], { colour: '#5a3a28', wide: 4 });
      [[[24, 150], [180, 170]], [[24, 326], [206, 324]], [[290, 30], [256, 68]], [[506, 150], [404, 150]], [[506, 240], [430, 246]], [[506, 296], [440, 292]]].forEach(([a, b], i) => m.label(name(i), a, b));
      let water = 1, got = 0, warm = 20, rate = 0, rest = 0;
      return { step(dt, v) { const t = dt * 25; if (warm < 95) { warm = Math.min(95, warm + (v * t) / 250 - (warm - 20) * .003 * t); rate = 0; } else { rate = water > 0 ? v / 314000 : 0; if (!v) warm -= .3 * t; } water = Math.max(0, water - rate * t); got = 1 - water; if (!water && (rest += dt) > 5) { water = 1; warm = 20; rest = 0; } },
        draw() { tank.level(water); jug.level(got * .9); for (const x of [f1, f2, drip]) x.rate(rate ? 12 + rate * 16000 : 0); return [`${Math.round(warm)} °C`, `${(rate * 60).toFixed(2)} {4}`, `${Math.round(got * 100)}%`]; } };
    } },
    engine: { h: 384, settle: 1.4, ctl: [0, 60, 14, ''], label: 'One cylinder of an engine cut open: the valves, the spark, the piston and the crank it turns', names: ['Air and fuel in', 'Smoke out', 'Spark', 'Piston', 'Rod', 'Crank'], words: ['Turns a minute, slowed down to be seen', 'Stroke', '1 of 4, it breathes in', '2 of 4, it squeezes', '3 of 4, it burns and pushes', '4 of 4, it breathes out'], make(m, name) {
      m.disc(320, 292, 74, { fill: 'shade' }); m.box(256, 42, 128, 54, { cut: true }); m.pipe([[170, 66], [294, 66], [294, 95]], 18); m.pipe([[346, 95], [346, 66], [470, 66]], 18); const into = m.flow([[170, 66], [294, 66], [294, 95]], { colour: '#3f7f8c' }), out = m.flow([[346, 95], [346, 66], [470, 66]], { colour: '#8a8578' });
      const gas = m.box(268, 96, 104, 40, { fill: '#cfe0e4', thin: true }); m.box(256, 96, 12, 142, { cut: true }); m.box(372, 96, 12, 142, { cut: true }); m.box(315, 24, 10, 72, { fill: 'paper' });
      const valve = (x) => m.group((g) => { g.box(x - 1.5, 30, 3, 62, { fill: 'shade' }); g.part(`M${x - 5} 90H${x + 5}L${x + 13} 97H${x - 13}Z`, { fill: 'shade' }); g.box(x - 8, 26, 16, 5, { fill: 'shade' }); }), v1 = valve(294), v2 = valve(346), spark = m.part('M320 96L314 104L322 106L316 116', { fill: 'none' }); spark.setAttribute('stroke', '#d9521c'); spark.setAttribute('stroke-width', 3);
      const crank = m.group((g) => { g.disc(320, 292, 54, { fill: 'paper' }); g.part('M272 292A48 48 0 0 0 368 292Z', { fill: 'shade' }); }), rod = m.part('M0 0', { fill: 'paper' }), piston = m.group((g) => { g.box(270, -30, 100, 50, { r: 3, fill: 'shade' }); for (const y of [-22, -15]) g.line(270, y, 370, y, { thin: true }); g.disc(320, 0, 7); }), pin = m.group((g) => g.disc(0, 0, 9, { fill: 'accent' })); m.disc(320, 292, 7, { fill: 'accent' });
      const called = [[[24, 50], [180, 62]], [[500, 50], [462, 62]], [[352, 22], [322, 30]], [[500, 170], [364, 172]], [[500, 232], [326, 226]], [[500, 330], [362, 318]]].map(([a, b], i) => m.label(name(i), a, b));
      let a = 40; return { step(dt, v) { a = (a + v * 6 * dt) % 720; }, draw(v) {
        const r = a * Math.PI / 180, x = 320 + 42 * Math.sin(r), y = 292 - 42 * Math.cos(r), p = y - Math.sqrt(12100 - (x - 320) ** 2), k = Math.floor(a / 180), q = (a % 180) / 180, open = Math.sin(q * Math.PI) * 9;
        piston.move(0, p); called[3].to(364, p); called[4].to(lerp(320, x, .55), lerp(p, y, .55)); pin.move(x, y); crank.move(0, 0, a, 320, 292); const dx = x - 320, dy = y - p, l = Math.hypot(dx, dy), nx = dy / l * 7, ny = -dx / l * 7; rod.setAttribute('d', `M${320 - nx} ${p - ny}L${x - nx * 1.4} ${y - ny * 1.4}L${x + nx * 1.4} ${y + ny * 1.4}L${320 + nx} ${p + ny}Z`);
        gas.setAttribute('d', `M268 97H372V${p - 30}H268Z`); gas.setAttribute('fill', ['#d5e4e7', mix(['#cfe0e4', 1 - q], ['#6f9fab', q + .01]), mix(['#e8622a', 1 - q], ['#e9c39a', q + .01]), '#c4beb0'][k]); v1.move(0, k === 0 ? open : 0); v2.move(0, k === 3 ? open : 0); spark.style.opacity = k === 2 && q < .16 ? 1 : 0; into.rate(k === 0 && v ? 60 : 0); out.rate(k === 3 && v ? 60 : 0); return [`{${k + 2}}`]; } };
    } },
    lock: { h: 316, settle: 3, ctl: [0, 100, 72, '%'], label: 'A door lock cut open: five pins on springs, the line between plug and body, and the key that lifts each pin just to it', names: ['Springs', 'Upper pins', 'Lower pins', 'The line', 'Key', 'From the front'], words: ['Key pushed in', 'Pins at the line', 'Lock', 'shut', 'open'], make(m, name) {
      const X = [200, 256, 312, 368, 424], cut = [160, 172, 154, 168, 158], T = 478, L = 330; m.box(150, 52, 330, 200, { cut: true }); m.box(150, 130, 330, 92); for (const x of X) { m.box(x - 10, 62, 20, 70); m.box(x - 10, 130, 20, 40, { thin: true }); }
      // The blade from its tip: up the slope, then a notch where each pin will rest.
      const prof = [[0, 188], [16, 148], ...[...X].reverse().flatMap((x) => { const u = T - x, c = cut[X.indexOf(x)]; return [[u - 9, c], [u + 9, c], [u + 28, 146]]; }), [L, 146]], high = (u) => { if (u <= 0) return 190; const i = prof.findIndex((p) => p[0] >= u); if (i < 1) return 146; const [a, b] = [prof[i - 1], prof[i]]; return lerp(a[1], b[1], (u - a[0]) / (b[0] - a[0] || 1)); };
      const key = m.group((g) => { g.part('M0 188' + prof.map(([u, y]) => `L${-u} ${y}`).join('') + `L${-L} 200H-8Z`, { fill: 'accent' }); g.disc(-L - 34, 173, 40, { fill: 'accent' }); g.disc(-L - 46, 173, 12); }), low = X.map((x, i) => m.group((g) => { const b = cut[i] - 130; g.part(`M${x - 8} 0H${x + 8}V${b - 6}L${x + 3} ${b}H${x - 3}L${x - 8} ${b - 6}Z`, { fill: 'shade' }); })), up = X.map((x) => m.group((g) => g.box(x - 8, -26, 16, 26, { fill: '#7fa7b0' }))), springs = X.map((x) => m.spring(x, 63, 100, 12, 5));
      m.part('M150 130H480', { fill: 'none' }).setAttribute('stroke', '#b5431f'); m.disc(566, 150, 48, { fill: 'shade' }); const face = m.group((g) => { g.disc(566, 150, 32); g.part('M562 128H570V152L574 158V174H562Z', { fill: 'line' }).setAttribute('fill', '#24302b'); });
      [[[24, 40], [194, 82]], [[330, 34], [366, 108]], [[250, 296], [314, 146]], [[506, 60], [476, 129]], [[24, 296], [168, 196]], [[522, 226], [566, 200]]].forEach(([a, b], i) => m.label(name(i), a, b));
      let at = .3, turn = 0, good = 0; return { step(dt, v) { at += (v / 100 - at) * (1 - Math.exp(-dt * 7)); if (Math.abs(v / 100 - at) < .002) at = v / 100; good = X.filter((x, i) => Math.abs(high(150 + at * (T - 150) - x) - cut[i]) < 1.2).length; turn += ((good === 5 && at > .995 ? 90 : 0) - turn) * (1 - Math.exp(-dt * 6)); },
        draw() { const tip = 150 + at * (T - 150); key.move(tip, 0); X.forEach((x, i) => { const top = Math.min(high(tip - x), 190) - (cut[i] - 130); low[i].move(0, top); up[i].move(0, top); springs[i].to(top - 26); }); face.move(0, 0, turn, 566, 150); return [`${good} / 5`, good === 5 && at > .995 ? '{4}' : '{3}']; } };
    } },
    // Heat leaks in by 1.6 watts a degree; the pump moves .35 of what physics allows at best. Shown 300 times as fast.
    fridge: { h: 372, settle: 5, ctl: [10, 45, 25, '°C'], label: 'A fridge cut open: a pump sends a gas round, which takes heat up in the cold coil inside and gives it off in the warm coil behind', names: ['Cold coil takes heat up', 'Valve: the pressure drops', 'Warm coil gives it off', 'Pump', 'Food'], words: ['Warmth of the kitchen', 'Inside', 'Heat moved for each unit of power', 'Pump', 'running', 'resting'], make(m, name) {
      m.floor(346); m.box(116, 42, 222, 296, { cut: true }); const air = m.box(130, 56, 194, 268, { fill: '#dfeaec' }), hot = [[432, 300], [566, 300], [566, 100], [410, 100], [410, 130], [540, 130], [540, 160], [410, 160], [410, 190], [540, 190], [540, 220], [372, 220], [372, 76]], cold = [[372, 76], [290, 76], [290, 104], [160, 104], [160, 130], [290, 130], [290, 156], [160, 156], [160, 182], [304, 182], [304, 308], [392, 308]];
      m.box(130, 236, 160, 5, { fill: 'shade' }); m.box(130, 318, 194, 6, { fill: 'shade' }); m.box(146, 204, 26, 32, { r: 3, fill: '#e9c39a' }); m.disc(200, 222, 14, { fill: '#b5431f' }); m.part('M232 236V212L238 204V196H250V204L256 212V236Z', { fill: '#fbf9f2' }); m.box(150, 276, 60, 42, { r: 3, fill: '#8fae8a' }); m.disc(244, 303, 15, { fill: '#d9a13b' });
      m.pipe(hot, 9); m.pipe(cold, 9); const f1 = m.flow(hot, { wide: 4 }), f2 = m.flow(cold, { colour: '#3f7f8c', wide: 4 }); m.part('M362 66L382 86H362L382 66Z', { fill: 'accent' }); m.box(388, 278, 50, 60, { r: 8, fill: 'shade' }); const wheel = m.gear(413, 308, 17, 10);
      [[[12, 24], [162, 116]], [[330, 24], [372, 66]], [[470, 80], [500, 100]], [[470, 332], [438, 322]], [[24, 262], [152, 226]]].forEach(([a, b], i) => m.label(name(i), a, b));
      let inside = 4, on = true, cop = 2, a = 0; return { step(dt, v) { cop = Math.min(6, .35 * (inside + 263) / Math.max(12, v + 25 - inside)); if (inside > 5) on = true; else if (inside < 3) on = false; inside += (1.6 * (v - inside) - (on ? 80 * cop : 0)) / 40000 * 300 * dt; if (on) a += dt * 160; },
        draw() { f1.rate(on ? 46 : 0); f2.rate(on ? 46 : 0); wheel.turn(a); air.setAttribute('fill', mix(['#cfe3e8', clamp(1 - inside / 10) + .01], ['#efd9c4', clamp(inside / 10)])); return [`${inside.toFixed(1)} °C`, cop.toFixed(1), on ? '{4}' : '{5}']; } };
    } },
    tank: { h: 320, settle: 20, ctl: [0, 10, 4, ''], label: 'A water tank cut open: a pipe fills it, a float on an arm shuts the valve, a tap lets water out', names: ['Supply', 'Valve', 'Float', 'Tap'], words: ['Litres a minute let out', 'Full', 'Valve open'], make(m, name) {
      m.floor(296); m.box(210, 90, 12, 190, { cut: true }); m.box(418, 90, 12, 190, { cut: true }); m.box(210, 268, 220, 12, { cut: true }); const water = m.tank(222, 90, 196, 178, .5), supply = [[40, 60], [250, 60], [250, 96]], out = [[430, 250], [520, 250], [520, 290]];
      m.pipe(supply, 14); const runs = m.flow(supply, { colour: '#3f7f8c' }); m.pipe(out, 14); const leaves = m.flow(out, { colour: '#3f7f8c' }), valve = m.group((g) => g.box(236, 44, 28, 12, { fill: 'accent' })), arm = m.group((g) => { g.line(250, 100, 350, 100); g.disc(362, 100, 13, { fill: 'accent' }); });
      [[[40, 36], [90, 54]], [[290, 40], [264, 50]], [[470, 110], [373, 128]], [[560, 236], [516, 246]]].forEach(([a, b], i) => m.label(name(i), a, b));
      let level = .5, fill = 0; return { step(dt, v) { fill = clamp((.8 - level) * 6); level = clamp(level + (fill * .16 - v * .012 * (level > .02)) * dt); }, draw(v) { water.level(level); runs.rate(fill * 60); leaves.rate(level > .02 ? v * 8 : 0); valve.move(0, fill * -6); arm.move(0, 0, Math.max(-6, Math.min(56, (.92 - level) * 62)), 250, 100); return [`${Math.round(level * 100)}%`, `${Math.round(fill * 100)}%`]; } };
    } },
  };
  const MADE = { 'coffee machine': 'coffee', 'coffee maker': 'coffee', espresso: 'coffee', 'espresso machine': 'coffee', kettle: 'coffee', motor: 'engine', 'car engine': 'engine', piston: 'engine', padlock: 'lock', 'door lock': 'lock', key: 'lock', refrigerator: 'fridge', freezer: 'fridge', 'heat pump': 'fridge', 'air conditioner': 'fridge', cistern: 'tank', toilet: 'tank', 'water tank': 'tank', 'float valve': 'tank' };
  const ready = (host, { of, names = [], words = [], start, ...o }) => {
    const k = String(of).toLowerCase().trim(), key = MACHINES[k] ? k : MADE[k], it = MACHINES[key]; if (!it) { wrong(`Looks.machine: there is no ready "${of}". There are ${Object.keys(MACHINES).join(', ')}. Build another from its parts: leave "of" out.`); return null; }
    const m = machine(host, { w: 640, h: it.h, label: it.label, ...o }), said = (i) => words[i] || it.words[i], [min, max, first, unit] = it.ctl;
    css('.looks-runs{display:grid;gap:4px;max-width:420px;margin:12px 0 0;font-variant-numeric:tabular-nums}.looks-runs input{width:100%;margin:8px 0}.looks-reads{margin:6px 0 0;min-height:1.5em;font-variant-numeric:tabular-nums}');
    on('machine', host, (e) => {
      const at = e instanceof SVGElement || !e.isConnected ? m.svg.parentElement : e, lab = document.createElement('label'), num = document.createElement('span'), bar = Object.assign(document.createElement('input'), { type: 'range', min, max, value: start ?? first }), reads = document.createElement('p');
      lab.className = 'looks-runs'; reads.className = 'looks-reads'; bar.style.accentColor = o.accent || '#b5431f'; lab.append(num, bar); m.legend.after(lab); lab.after(reads); if (getComputedStyle(at).textAlign === 'center') { lab.style.marginInline = 'auto'; m.legend.style.justifyContent = 'center'; } const run1 = it.make(m, (i) => names[i] || it.names[i]);
      const fill = (t) => String(t).replace(/\{(\d)\}/g, (_, i) => said(+i)), v = () => +bar.value, go = run(at, (dt) => run1.step(dt, v()), () => { num.textContent = `${said(0)}: ${bar.value}${unit ? ' ' + unit : ''}`; reads.textContent = run1.draw(v()).map((t, i) => `${said(i + 1)}: ${fill(t)}`).join('  ·  '); }, { settle: it.settle }); bar.addEventListener('input', () => go.changed());
    });
    return m;
  };
  /** of: one of MACHINES, ready and running, its labels called by names and its control and readings by words. Or parts for a drawing that explains: machine('#pump', { w: 640, h: 400 }) gives box, plate, pipe, flow, tank, gear, spring, disc, floor, label and
   *  group. Those that move give back what moves them. */
  function machine(host, more = {}) {
    if (more.of) return ready(host, more); const { w = 640, h = 400, line = '#24302b', paper = '#fbf9f2', shade = '#dcd5c3', accent = '#b5431f', label } = more;
    css('.looks-machine{display:block;width:100%;height:auto}.looks-machine .n{vector-effect:non-scaling-stroke}.looks-legend:not([hidden]){display:flex;flex-wrap:wrap;gap:2px 16px;margin:8px 0 0;padding:0;list-style:none;counter-reset:part;font-size:14px}.looks-legend li{counter-increment:part}.looks-legend li::before{content:counter(part) " ";font-weight:700}');
    const svg = el('svg', { class: 'looks-machine', viewBox: `0 0 ${w} ${h}`, role: 'img', 'aria-label': label }), uid = 'lm' + Math.floor(rng(w * 7 + h + document.querySelectorAll('.looks-machine').length * 99)() * 1e6), defs = el('defs', {}, svg), body = el('g', {}, svg), names = el('g', {}, svg), legend = document.createElement('ol'), fits = []; let small = false, wide = w;
    legend.className = 'looks-legend'; legend.hidden = true; new ResizeObserver(([r]) => { wide = r.contentRect.width || wide; const now = wide < w * .75; if (now || small) { small = now; legend.hidden = !small || !fits.length; fits.forEach((put) => put()); } }).observe(svg);
    const hatch = el('pattern', { id: uid, width: 6, height: 6, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' }, defs); el('path', { d: 'M0 0V6', stroke: line, 'stroke-width': .9, opacity: .55 }, hatch);
    on('machine', host, (e) => { if (!label && !(e instanceof SVGElement)) svg.setAttribute('aria-label', e.getAttribute('aria-label') || 'A machine, cut open'); if (e instanceof SVGSVGElement) e.replaceWith(svg); else e.prepend(svg); svg.after(legend); });
    const tone = (f) => ({ shade, accent, paper, none: 'none' }[f] ?? f ?? paper);
    const kit = (to) => {
      const m = {
        /** Any shape: path data. */ part: (d, { fill, thin, cut } = {}) => { const p = el('path', { class: 'n', d, fill: tone(fill), stroke: line, 'stroke-width': thin ? .8 : 1.5, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, to); if (cut) el('path', { d, fill: `url(#${uid})` }, to); return p; },
        /** cut: hatched, for what the saw went through. */ box: (x, y, bw, bh, { r = 0, ...o } = {}) => m.part(r ? `M${x + r} ${y}H${x + bw - r}Q${x + bw} ${y} ${x + bw} ${y + r}V${y + bh - r}Q${x + bw} ${y + bh} ${x + bw - r} ${y + bh}H${x + r}Q${x} ${y + bh} ${x} ${y + bh - r}V${y + r}Q${x} ${y} ${x + r} ${y}Z` : `M${x} ${y}H${x + bw}V${y + bh}H${x}Z`, o),
        plate: (x, y, bw, bh, o = {}) => { const p = m.box(x, y, bw, bh, o); for (const [a, b] of [[x + 6, y + 6], [x + bw - 6, y + 6], [x + 6, y + bh - 6], [x + bw - 6, y + bh - 6]]) m.disc(a, b, 1.8, { fill: 'none', thin: true }); return p; },
        disc: (x, y, r, { fill, thin } = {}) => el('circle', { class: 'n', cx: x, cy: y, r, fill: tone(fill), stroke: line, 'stroke-width': thin ? .8 : 1.5 }, to),
        line: (x1, y1, x2, y2, { thin } = {}) => m.part(`M${x1} ${y1}L${x2} ${y2}`, { fill: 'none', thin }),
        floor: (y, x1 = 20, x2 = w - 20) => { m.line(x1, y, x2, y); for (let x = x1 + 8; x < x2; x += 14) m.line(x, y, x - 7, y + 8, { thin: true }); },
        pipe: (pts, wide = 14) => { const d = pts.map((p, i) => `${i ? 'L' : 'M'}${p[0]} ${p[1]}`).join(''), o = { d, fill: 'none', 'stroke-linejoin': 'round' }; el('path', { ...o, stroke: line, 'stroke-width': wide + 3 }, to); return el('path', { ...o, stroke: paper, 'stroke-width': wide }, to); },
        /** What runs through it, always on its way. speed in units a second; .rate(0) stops it. */
        flow: (pts, { colour = accent, wide = 5, speed = 40, every = 16 } = {}) => { const d = Array.isArray(pts) ? pts.map((p, i) => `${i ? 'L' : 'M'}${p[0]} ${p[1]}`).join('') : pts, p = el('path', { d, fill: 'none', stroke: colour, 'stroke-width': wide, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'stroke-dasharray': `.1 ${every}` }, to); const a = p.animate([{ strokeDashoffset: every + .1 }, { strokeDashoffset: 0 }], { duration: 1000 * every / 40, iterations: Infinity }); const rate = (v) => { a.playbackRate = v / 40; p.style.opacity = v > 0 ? 1 : 0; if (calm.matches) a.pause(); }; rate(speed); return { path: p, rate }; },
        tank: (x, y, bw, bh, full = .6, { colour = '#7fa7b0' } = {}) => { m.box(x, y, bw, bh); const f = el('rect', { x: x + 2, width: bw - 4, fill: colour }, to), top = el('path', { class: 'n', stroke: line, 'stroke-width': .8 }, to), level = (v) => { const k = clamp(v) * (bh - 4), t = y + bh - 2 - k; f.setAttribute('y', t); f.setAttribute('height', k); top.setAttribute('d', `M${x + 2} ${t}H${x + bw - 2}`); }; level(full); m.box(x, y, bw, bh, { fill: 'none' }); return { level }; },
        gear: (x, y, r, teeth = 12) => { const g = el('g', {}, to), n = teeth * 4, d = Array.from({ length: n }, (_, i) => { const a = i / n * TAU, k = i % 4 < 2 ? r : r * .84; return `${i ? 'L' : 'M'}${round(x + Math.cos(a) * k)} ${round(y + Math.sin(a) * k)}`; }).join('') + 'Z', k = kit(g); k.part(d, { fill: 'shade' }); k.disc(x, y, r * .3); k.disc(x, y - r * .56, r * .09); return { turn: (deg) => g.setAttribute('transform', `rotate(${deg} ${x} ${y})`) }; },
        spring: (x, y1, y2, wide = 18, coils = 6) => { const p = m.part('M0 0', { fill: 'none' }), to2 = (y) => { let d = `M${x} ${y1}`; const s = (y - y1) / (coils * 2 + 1); for (let i = 0; i < coils * 2; i++) d += `L${x + (i % 2 ? -1 : 1) * wide / 2} ${round(y1 + s * (i + 1))}`; p.setAttribute('d', d + `L${x} ${y}`); }; to2(y2); return { to: to2 }; },
        /** Words at `at`, a thin line to the thing at `to`. */
        label: (words, [x, y], target, { bold } = {}) => {
          const t = el('text', { fill: line, 'font-family': 'system-ui, sans-serif', 'font-weight': bold ? 700 : 500 }, names), thin = target && el('path', { class: 'n', stroke: line, 'stroke-width': .8, fill: 'none' }, names), dot = target && el('circle', { fill: line }, names), item = document.createElement('li'); legend.append(item); let to = target;
          // From the end that is nearer; from under or over the words when the thing is straight below or above them. On a phone the words would
          // be 7 pixels high, so there a number stands where the line begins, and the words are in a list under the drawing.
          const put = () => {
            const n = String(legend.children.length && [...legend.children].indexOf(item) + 1), size = small ? 13 * w / wide : 13, long = String(words).length * 6.6, [a, b] = to || [x, y], side = !to ? 0 : a > x + long ? 1 : a < x ? -1 : 2, over = b > y;
            t.textContent = small ? n : words; item.textContent = words; t.setAttribute('font-size', round(size)); const at = !small || !side ? x : side === 1 ? x + long : side === 2 ? a : x; t.setAttribute('x', round(at)); t.setAttribute('y', y); t.setAttribute('text-anchor', small && side ? ['', 'end', 'middle', 'start'][side < 0 ? 3 : side] : 'start');
            if (to) { const from = side === 1 ? [x + long + 6, y - 4] : side === -1 ? [x - 5, y - 4] : [a, over ? y + 5 : y - size - 1]; thin.setAttribute('d', `M${from.map(round).join(' ')}L${round(a)} ${round(b)}`); dot.setAttribute('cx', round(a)); dot.setAttribute('cy', round(b)); dot.setAttribute('r', small ? 4 : 2.4); }
          };
          fits.push(put); put(); return { say: (s) => { words = s; put(); }, to: (a, b) => { to = [a, b]; put(); } };
        },
        /** Several parts that move as one: .move(x, y, degrees). */
        group: (make) => { const g = el('g', {}, to); if (make) make(kit(g)); return Object.assign(kit(g), { move: (x = 0, y = 0, deg = 0, cx = 0, cy = 0) => g.setAttribute('transform', `translate(${round(x)} ${round(y)}) rotate(${deg} ${cx} ${cy})`), clear: () => g.replaceChildren() }); },
      }; return m;
    };
    return Object.assign(kit(body), { svg, legend });
  }

  // ── A technical drawing ────────────────────────────────────────────────────
  /** Dimension lines: drawing('#part', { w: 900, h: 470 }) gives box, across, down, line, words and table. Black on white. */
  function drawing(host, { w = 900, h = 470, label = 'Dimensional drawing' } = {}) {
    css('.looks-drawing{background:#fff;color:#111;overflow-x:auto}.looks-drawing svg{display:block;width:max(100%,720px);font:11px Helvetica,Arial,sans-serif}.looks-drawing text{fill:#111;paint-order:stroke;stroke:#fff;stroke-width:4px}');
    const svg = el('svg', { viewBox: `0 0 ${w} ${h}`, role: 'img', 'aria-label': label }), INK = '#111'; on('drawing', host, (e) => { e.classList.add('looks-drawing'); e.append(svg); });
    const line = (x1, y1, x2, y2, wide = .55) => el('path', { d: `M${x1} ${y1}L${x2} ${y2}`, stroke: INK, 'stroke-width': wide, fill: 'none' }, svg), words = (x, y, s, anchor = 'middle', size = 11) => el('text', { x, y, 'text-anchor': anchor, 'font-size': size, 'letter-spacing': size < 10 ? .8 : 0 }, svg, s), head = (x, y, r) => el('path', { d: 'M0 0L-7 -2.4V2.4Z', transform: `translate(${x} ${y}) rotate(${r})`, fill: INK }, svg);
    return { svg, line, words,
      /** slot: a dashed place for something, with its name in it. */
      box(x, y, bw, bh, { r = 0, slot, name } = {}) { el('rect', { x, y, width: bw, height: bh, rx: r, fill: slot ? '#f3f3f3' : 'none', stroke: INK, 'stroke-width': slot ? .8 : 1.6, 'stroke-dasharray': slot ? '4 3' : null }, svg); if (slot || name) words(x + bw / 2, y + bh / 2 + 3, slot || name, 'middle', 9); },
      /** A width from x1 to x2, drawn at height y; `from` is the edge it measures. Under 28 the arrows stand outside. */
      across(x1, x2, y, from, name) { const out = x2 - x1 < 28, s = Math.sign(y - from) || 1; line(x1, from + 3 * s, x1, y + 5 * s); line(x2, from + 3 * s, x2, y + 5 * s); if (out) { line(x1 - 16, y, x1, y, .7); line(x2, y, x2 + 16, y, .7); } else line(x1, y, x2, y, .7); head(x1, y, out ? 0 : 180); head(x2, y, out ? 180 : 0); words((x1 + x2) / 2, y + (out ? 14 * s + 3 : 4), name); },
      down(y1, y2, x, from, name) { const out = y2 - y1 < 28, s = Math.sign(x - from) || 1; line(from + 3 * s, y1, x + 5 * s, y1); line(from + 3 * s, y2, x + 5 * s, y2); if (out) { line(x, y1 - 16, x, y1, .7); line(x, y2, x, y2 + 16, .7); } else line(x, y1, x, y2, .7); head(x, y1, out ? 90 : -90); head(x, y2, out ? -90 : 90); words(x + 9 * s, (y1 + y2) / 2 + 4, name, s < 0 ? 'end' : 'start'); },
      table(x, y, rows, wide = 236) { rows.forEach(([a, b, c], i) => { const at = y + i * 26; words(x, at, a, 'start'); words(x + 36, at, b, 'start', 10); words(x + wide, at, String(c), 'end'); line(x, at + 9, x + wide, at + 9); }); } };
  }

  // ── An object to turn round ────────────────────────────────────────────────
  const f = (v) => { const s = String(Math.round(v * 1e5) / 1e5); return /[.e]/.test(s) ? s : s + '.'; }, v3 = (a) => `vec3(${a.map(f).join(',')})`;
  const SOLIDS = {
    can: { half: (p) => [p.r, p.h / 2, p.r], glsl: (p, q) => `cyl(${q}, ${f(p.r)}, ${f(p.h / 2)}, ${f(Math.min(p.round ?? .04, p.r * .9, p.h * .45))})`, wants: ['r', 'h'] },
    cup: { half: (p) => [p.r, p.h / 2, p.r], glsl: (p, q) => { const t = p.wall ?? .08; return `max(cyl(${q}, ${f(p.r)}, ${f(p.h / 2)}, .05), -cyl(${q} - vec3(0, ${f(t * 1.5)}, 0), ${f(p.r - t)}, ${f(p.h / 2 + .02)}, .05))`; }, wants: ['r', 'h'] },
    ball: { half: (p) => (p.squash || [1, 1, 1]).map((s) => p.r * s), glsl: (p, q) => { const s = p.squash || [1, 1, 1], m = Math.min(...s); return `(length(${q} / ${v3(s)}) - ${f(p.r)}) * ${f(m)}`; }, wants: ['r'] },
    box: { half: (p) => p.size.map((v) => v / 2), glsl: (p, q) => `slab(${q}, ${v3(p.size.map((v) => v / 2))}, ${f(Math.min(p.round ?? .04, Math.min(...p.size) * .48))})`, wants: ['size'] },
    ring: { half: (p) => [p.R + p.r, p.R + p.r, p.r], glsl: (p, q) => `ring(${q}, ${f(p.R)}, ${f(p.r)})`, wants: ['R', 'r'] },
    cone: { half: (p) => [Math.max(p.r, p.top || 0), p.h / 2, Math.max(p.r, p.top || 0)], glsl: (p, q) => `cone(${q}, ${f(p.h / 2)}, ${f(p.r)}, ${f(p.top ?? .02)})`, wants: ['r', 'h'] },
    rod: { half: (p) => [0, 1, 2].map((i) => Math.max(Math.abs(p.from[i]), Math.abs(p.to[i])) + Math.max(p.r, p.end ?? p.r)), glsl: (p, q) => `rod(${q}, ${v3(p.from)}, ${v3(p.to)}, ${f(p.r)}, ${f(p.end ?? p.r)})`, wants: ['from', 'to', 'r'] },
    vase: { half: (p) => { const r = Math.max(...p.outline.map((o) => o[0])), y = p.outline.map((o) => o[1]), m = Math.max(Math.abs(Math.min(...y)), Math.abs(Math.max(...y))); return [r, m, r]; }, glsl: (p, q) => `vase${p.n}(${q})`, wants: ['outline'] },
  };
  /** The outline of something turned on a wheel, as distances in a small picture: one look instead of a loop over its edges at every step. */
  function turned(outline, wall) {
    const N = 256, pts = []; for (let i = 0; i < outline.length - 1; i++) { const a = outline[i - 1] || outline[i], b = outline[i], c = outline[i + 1], d = outline[i + 2] || c; for (let k = 0; k < 24; k++) { const t = k / 24, h = (n) => .5 * (2 * b[n] + (c[n] - a[n]) * t + (2 * a[n] - 5 * b[n] + 4 * c[n] - d[n]) * t * t + (3 * b[n] - a[n] - 3 * c[n] + d[n]) * t * t * t); pts.push([Math.max(0, h(0)), h(1)]); } } pts.push(outline[outline.length - 1]);
    const R = Math.max(...pts.map((p) => p[0])) + .25, y0 = Math.min(...pts.map((p) => p[1])) - .25, y1 = Math.max(...pts.map((p) => p[1])) + .25, data = new Float32Array(N * N), poly = [[0, pts[0][1]], ...pts, [0, pts[pts.length - 1][1]]];
    for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
      const x = (i + .5) / N * R, y = lerp(y0, y1, (j + .5) / N); let best = 1e9, inside = false;
      for (let a = 0, b = poly.length - 1; a < poly.length; b = a++) { const [x1, yy1] = poly[b], [x2, y2] = poly[a], ex = x2 - x1, ey = y2 - yy1, onAxis = x1 === 0 && x2 === 0, k = clamp(((x - x1) * ex + (y - yy1) * ey) / (ex * ex + ey * ey || 1)); if (!onAxis) best = Math.min(best, Math.hypot(x - x1 - ex * k, y - yy1 - ey * k)); if ((yy1 > y) !== (y2 > y) && x < (x1 - x2) * (y - y2) / (yy1 - y2) + x2) inside = !inside; }
      data[j * N + i] = inside ? -best : best;
    }
    return { N, R, y0, y1, data, top: pts[pts.length - 1][1], wall };
  }
  // Things that are ready, as [parts] of (colour, second colour). Each is what such a thing is made of; the page's words make it theirs.
  const legs = (x, z, y0, y1, r, c) => [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([a, b]) => ({ is: 'rod', from: [a * x, y0, b * z], to: [a * x * 1.12, y1, b * z * 1.12], r, end: r * .7, colour: c }));
  const THINGS = {
    mug: (a, b) => [{ is: 'cup', r: .62, h: 1.4, wall: .08, colour: a, shine: .4, dip: [b, -.3] }, { is: 'ring', R: .33, r: .075, at: [.68, .02, 0], join: .1 }, { is: 'can', r: .54, h: 1.3, at: [0, .06, 0], cut: true }, { is: 'can', r: .545, h: .04, round: .01, at: [0, .5, 0], colour: '#4a2f22', shine: .9 }],
    teapot: (a, b) => [{ is: 'vase', outline: [[.34, -.6], [.62, -.42], [.74, -.05], [.6, .32], [.34, .5]], colour: a, shine: .6, dip: [b, -.34] }, { is: 'cone', r: .36, h: .14, top: .1, at: [0, .56, 0], colour: b, shine: .6 }, { is: 'ball', r: .08, at: [0, .68, 0] }, { is: 'rod', from: [.6, -.15, 0], to: [1.1, .35, 0], r: .11, end: .05, join: .12 }, { is: 'ring', R: .3, r: .05, at: [-.8, .02, 0], join: .08 }],
    vase: (a, b) => [{ is: 'vase', outline: [[.3, -.8], [.52, -.4], [.42, .1], [.2, .5], [.34, .8]], wall: .05, colour: a, shine: .7, dip: [b, -.45] }],
    bowl: (a, b) => [{ is: 'vase', outline: [[.3, -.42], [.34, -.32], [.8, .1], [.92, .42]], wall: .07, colour: a, shine: .5, dip: [b, -.12] }],
    bottle: (a, b) => [{ is: 'vase', outline: [[.36, -1], [.42, -.9], [.42, .1], [.36, .35], [.15, .58], [.14, .95]], colour: a, shine: .9 }, { is: 'can', r: .44, h: .62, round: .01, at: [0, -.42, 0], colour: b, shine: .1 }, { is: 'can', r: .17, h: .2, at: [0, 1, 0], colour: '#3a322b', shine: .3 }],
    candle: (a, b) => [{ is: 'can', r: .5, h: 1, round: .06, colour: a, shine: .35 }, { is: 'ball', r: .42, squash: [1, .18, 1], at: [0, .52, 0], cut: true }, { is: 'can', r: .56, h: .1, at: [0, -.52, 0], colour: b, shine: .7 }, { is: 'rod', from: [0, .4, 0], to: [.02, .68, 0], r: .022, colour: '#2b2622', shine: 0 }, { is: 'rod', from: [.02, .76, 0], to: [.02, 1.02, 0], r: .085, end: .012, colour: '#ffc04a', shine: 1 }],
    lamp: (a, b) => [{ is: 'can', r: .46, h: .1, at: [0, -1, 0], colour: b, shine: .5 }, { is: 'rod', from: [0, -1, 0], to: [0, .5, 0], r: .045 }, { is: 'cone', r: .72, h: .72, top: .42, at: [0, .6, 0], colour: a, shine: .1 }],
    chair: (a, b) => [{ is: 'box', size: [1, .1, 1], colour: a }, { is: 'box', size: [1, .34, .08], at: [0, .85, -.5], turn: [-6, 0, 0] }, { is: 'rod', from: [-.42, 0, -.44], to: [-.42, .8, -.5], r: .045, colour: b }, { is: 'rod', from: [.42, 0, -.44], to: [.42, .8, -.5], r: .045, colour: b }, ...legs(.4, .4, -.05, -.9, .055, b)],
    table: (a, b) => [{ is: 'box', size: [2, .1, 1.1], round: .05, colour: a, shine: .35 }, ...legs(.82, .38, -.05, -.95, .06, b)],
    camera: (a, b) => [{ is: 'box', size: [1.6, 1, .6], round: .12, colour: a, shine: .5 }, { is: 'box', size: [1.62, .34, .56], round: .06, at: [0, -.04, .04], colour: b, shine: .1 }, { is: 'can', r: .4, h: .5, turn: [90, 0, 0], at: [0, -.02, .5], colour: '#1b1c1e', shine: .8 }, { is: 'can', r: .27, h: .2, turn: [90, 0, 0], at: [0, -.02, .7], colour: '#3a5a8c', shine: 1 }, { is: 'box', size: [.5, .2, .4], at: [0, .58, 0], colour: a }, { is: 'can', r: .1, h: .12, at: [.55, .55, 0], colour: '#c8452d' }],
    speaker: (a, b) => [{ is: 'box', size: [1.1, 1.7, .9], round: .1, colour: a, shine: .3 }, ...[[.36, -.34], [.2, .46]].flatMap(([r, y]) => [{ is: 'can', r, h: .1, turn: [90, 0, 0], at: [0, y, .45], colour: '#222426', shine: .5 }, { is: 'ball', r: r * .8, squash: [1, 1, .3], at: [0, y, .48], colour: b, shine: .2 }])],
    house: (a, b) => [{ is: 'box', size: [1.5, 1, 1.1], round: .01, colour: a, shine: 0 }, { is: 'box', size: [1.02, 1.02, 1.3], round: .02, turn: [0, 0, 45], at: [0, .5, 0], colour: b, shine: .1 }, { is: 'box', size: [2, 1.2, 2], at: [0, -.1, 0], cut: true }, { is: 'box', size: [1.4, 1, 1.1], round: .01, colour: a, shine: 0 }, { is: 'box', size: [.3, .56, .06], round: .01, at: [0, -.2, .55], colour: '#4a3428' }, ...[-.45, .45].map((x) => ({ is: 'box', size: [.26, .26, .06], round: .01, at: [x, .05, .55], colour: '#f6d98a', shine: .8 })), { is: 'box', size: [.18, .5, .18], round: .01, at: [.4, 1.02, -.2], colour: b }],
    lighthouse: (a, b) => [{ is: 'cone', r: .46, h: 1.6, top: .3, colour: a, shine: .2 }, ...[-.42, .28].map((y) => ({ is: 'cone', r: .487 - (y + .8) * .1, h: .3, top: .457 - (y + .8) * .1, at: [0, y, 0], colour: b, shine: .2 })), { is: 'can', r: .4, h: .07, at: [0, .84, 0], colour: '#33383c' }, { is: 'can', r: .2, h: .34, at: [0, 1.02, 0], colour: '#ffd97a', shine: 1 }, { is: 'cone', r: .28, h: .24, top: .02, at: [0, 1.3, 0], colour: b }, { is: 'can', r: .8, h: .12, at: [0, -.84, 0], colour: '#7d7a72', shine: 0 }],
    ring: (a, b) => [{ is: 'ring', R: .72, r: .085, colour: a, shine: 1 }, { is: 'cone', r: .1, h: .2, top: .24, at: [0, .86, 0], shine: 1 }, { is: 'cone', r: .02, h: .3, top: .3, at: [0, 1.02, 0], colour: b, shine: 1 }, { is: 'cone', r: .3, h: .12, top: .17, at: [0, 1.23, 0], colour: b, shine: 1 }],
    mushroom: (a, b) => [{ is: 'ball', r: .8, squash: [1, .62, 1], at: [0, .2, 0], colour: a, shine: .6 }, { is: 'box', size: [2, .6, 2], at: [0, -.1, 0], cut: true }, { is: 'vase', outline: [[.22, -.8], [.16, -.3], [.2, .24]], colour: b, shine: .1 }, ...[[.3, .56, .42], [-.34, .54, .4], [.02, .68, .1], [.6, .38, 0], [-.56, .42, -.1], [.1, .5, -.6]].map((at) => ({ is: 'ball', r: .09, squash: [1, .6, 1], at, colour: '#f6efdf' }))],
  };
  const TINTS = { mug: ['#e2dac9', '#b9553a'], teapot: ['#7fa38a', '#d9b45b'], vase: ['#3d6b8c', '#e6dcc6'], bowl: ['#e9e1d0', '#3d6b8c'], bottle: ['#4d6b3c', '#f1e6cf'], candle: ['#f0e2c4', '#a8713f'], lamp: ['#e6b04a', '#3a3f42'], chair: ['#c98b4b', '#7a4f2c'], table: ['#b97f48', '#7a4f2c'], camera: ['#c9c4b8', '#3a322b'], speaker: ['#a8713f', '#4a4c50'], house: ['#efe5d0', '#b5523a'], lighthouse: ['#f3ede0', '#c8452d'], ring: ['#e0b252', '#bfe3ee'], mushroom: ['#b8402a', '#f1e6cf'] };
  /** Something to pick up and turn. of: one of THINGS, in colour and second. Or parts, simple solids: { is: 'can' | 'cup' | 'ball' | 'box' | 'ring' | 'cone' | 'rod' | 'vase', at: [x, y, z], turn: [degrees], colour,
   *  shine: 0 to 1, join: how far it melts into what came before, cut: true to take it away, dip: [colour, up to which height] }. Sizes: about 2 across in all, y up. */
  function object(host, { of, colour, second, parts = [], turn = 35, tilt = 24, table = true, label = of, zoom = 1 } = {}) {
    on('object', host, (e) => {
      if (of && !parts.length) { const k = String(of).toLowerCase().trim(); if (!THINGS[k]) throw new Error(`there is no ready "${of}". There are ${Object.keys(THINGS).join(', ')}. Build another from parts.`); parts = THINGS[k](colour || TINTS[k][0], second || TINTS[k][1]); }
      if (!parts.length) throw new Error('it needs parts, like { is: "cup", r: .6, h: 1.4, colour: "#d8c9b0" }.');
      const vases = [], round = [], lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9], lines = [], paints = [];
      parts.forEach((p, i) => {
        const s = SOLIDS[p.is]; if (!s) throw new Error(`there is no solid "${p.is}". There are ${Object.keys(SOLIDS).join(', ')}.`); for (const k of s.wants) if (p[k] == null) throw new Error(`a ${p.is} needs ${s.wants.join(', ')}; ${k} is missing in part ${i + 1}.`);
        const q = { ...p }; if (p.is === 'vase') { q.n = vases.length; vases.push(turned(p.outline, p.wall)); if (vases.length > 4) throw new Error('four vases at most.'); }
        const at = p.at || [0, 0, 0], [rx, ry, rz] = (p.turn || [0, 0, 0]).map((d) => d * Math.PI / 180), spun = rx || ry || rz, where = spun ? `(rot(${f(rx)}, ${f(ry)}, ${f(rz)}) * (p - ${v3(at)}))` : `(p - ${v3(at)})`, half = s.half(p);
        if (!p.cut) for (const a of [-1, 1]) for (const b of [-1, 1]) for (const c of [-1, 1]) { let v = p.is === 'rod' && !spun ? null : [half[0] * a, half[1] * b, half[2] * c]; if (!v) { const r = Math.max(p.r, p.end ?? p.r); v = [0, 1, 2].map((n) => ([a, b, c][n] < 0 ? Math.min(p.from[n], p.to[n]) - r : Math.max(p.from[n], p.to[n]) + r)); } else if (spun) v = unturn(v, rx, ry, rz); v.forEach((n, k) => { lo[k] = Math.min(lo[k], n + at[k]); hi[k] = Math.max(hi[k], n + at[k]); }); }
        // How wide it is on its way round: something turned on a wheel by its radius, not by the corners of a box about it.
        if (!p.cut) { if (p.is === 'rod' && !spun) for (const e of [p.from, p.to]) round.push([e[0], e[2], Math.max(p.r, p.end ?? p.r)]); else if (!spun && /^(can|cup|ball|cone|vase)$/.test(p.is)) round.push([at[0], at[2], Math.max(half[0], half[2])]); else for (const a of [-1, 1]) for (const b of [-1, 1]) for (const c of [-1, 1]) { const v = spun ? unturn([half[0] * a, half[1] * b, half[2] * c], rx, ry, rz) : [half[0] * a, 0, half[2] * c]; round.push([at[0] + v[0], at[2] + v[2], 0]); } }
        let g = s.glsl(q, where); if (p.is === 'vase' && p.wall) { const v = vases[q.n]; g = `max(${g}, -max(vase${q.n}(vec3(${where}.x, min(${where}.y, ${f(v.top - p.wall * 1.6)}), ${where}.z)) + ${f(p.wall)}, ${f(v.y0 + .25 + p.wall * 1.4)} - ${where}.y))`; }      // near the rim the hollow goes on up, or it would be shut
        lines.push(`q = ${g};` + (p.cut ? 'd.x = max(d.x, -q);' : p.join ? `{ float m = join(d.x, q, ${f(p.join)}); d = vec2(m, q < d.x ? ${f(i + 1)} : d.y); }` : `if (q < d.x) d = vec2(q, ${f(i + 1)});`));
        const c = linear(p.colour || (i ? parts[0].colour : null) || '#d8c9b0'), dip = p.dip ? `mix(${v3(linear(p.dip[0]))}, ${v3(c)}, smoothstep(-.006, .006, p.y - ${f(p.dip[1])} + .02 * sin(atan(p.z, p.x) * 5.)))` : v3(c); if (!p.cut) paints.push(`if (part < ${f(i + 1.5)}) return vec4(${dip}, ${f(clamp(p.shine ?? .3))});`);
      });
      const mid = lo.map((v, k) => (v + hi[k]) / 2), size = Math.max(.2, Math.hypot(...lo.map((v, k) => hi[k] - v)) / 2), room = rgb(groundOf(e)), scale = 1 / size, wide = Math.max(...round.map(([x, z, r]) => Math.hypot(x - mid[0], z - mid[2]) + r)), high = (hi[1] - lo[1]) / 2;
      const frag = `#version 300 es
  precision highp float; uniform vec2 size, turn; uniform float fine, far; uniform vec3 room; ${vases.map((_, i) => `uniform sampler2D v${i};`).join(' ')} out vec4 o;
  mat3 rot(float x, float y, float z) { float a = sin(x), b = cos(x), c = sin(y), d = cos(y), e = sin(z), g = cos(z); return mat3(1, 0, 0, 0, b, -a, 0, a, b) * mat3(d, 0, c, 0, 1, 0, -c, 0, d) * mat3(g, -e, 0, e, g, 0, 0, 0, 1); }
  float cyl(vec3 p, float r, float h, float e) { vec2 d = vec2(length(p.xz) - r, abs(p.y) - h) + e; return min(max(d.x, d.y), 0.) + length(max(d, 0.)) - e; }
  float slab(vec3 p, vec3 b, float e) { vec3 d = abs(p) - b + e; return length(max(d, 0.)) + min(max(d.x, max(d.y, d.z)), 0.) - e; }
  float ring(vec3 p, float R, float r) { return length(vec2(length(p.xy) - R, p.z)) - r; }
  float cone(vec3 p, float h, float a, float b) { vec2 q = vec2(length(p.xz), p.y), k1 = vec2(b, h), k2 = vec2(b - a, 2. * h), ca = vec2(q.x - min(q.x, q.y < 0. ? a : b), abs(q.y) - h), cb = q - k1 + k2 * clamp(dot(k1 - q, k2) / dot(k2, k2), 0., 1.); return (cb.x < 0. && ca.y < 0. ? -1. : 1.) * sqrt(min(dot(ca, ca), dot(cb, cb))) - .012; }
  float rod(vec3 p, vec3 a, vec3 b, float r, float s) { vec3 pa = p - a, ba = b - a; float h = clamp(dot(pa, ba) / dot(ba, ba), 0., 1.); return length(pa - ba * h) - mix(r, s, h); }
  float join(float a, float b, float k) { float h = max(k - abs(a - b), 0.) / k; return min(a, b) - h * h * k * .25; }
  ${vases.map((v, i) => `float vase${i}(vec3 p) { vec2 q = vec2(length(p.xz) / ${f(v.R)}, (p.y - ${f(v.y0)}) / ${f(v.y1 - v.y0)}), c = clamp(q, .004, .996); return texture(v${i}, c).r + length((q - c) * vec2(${f(v.R)}, ${f(v.y1 - v.y0)})); }`).join('\n  ')}
  vec2 map(vec3 p) { vec2 d = vec2(1e3, 0); float q; ${lines.join('\n    ')} return d; }
  vec4 paint(float part, vec3 p) { ${paints.join(' ')} return vec4(.7, .7, .7, .3); }
  vec3 normal(vec3 p) { vec2 e = vec2(${f((vases.length ? .012 : .0014) * size)}, 0); return normalize(vec3(map(p + e.xyy).x - map(p - e.xyy).x, map(p + e.yxy).x - map(p - e.yxy).x, map(p + e.yyx).x - map(p - e.yyx).x)); }
  float shadow(vec3 p, vec3 l) { float s = 1., t = ${f(.03 * size)}; for (int i = 0; i < 28; i++) { float d = map(p + l * t).x; s = min(s, 9. * d / t); t += clamp(d, ${f(.02 * size)}, ${f(.2 * size)}); if (s < .01 || t > ${f(3.6 * size)}) break; } return clamp(s, 0., 1.); }
  void main() {
    vec2 uv = (gl_FragCoord.xy - .5 * size) / min(size.y, size.x); float a = turn.x, b = turn.y; vec3 col = vec3(0), mid = ${v3(mid)}, ground = pow(room, vec3(2.2));
    vec3 eye = mid + vec3(sin(a) * cos(b), sin(b), cos(a) * cos(b)) * far, g = normalize(mid - vec3(0, ${f(.05 * size)}, 0) - eye), r = normalize(cross(g, vec3(0, 1, 0))), u = cross(r, g);
    vec3 l1 = normalize(r * -.7 + u * .9 - g * .5), l2 = normalize(r * .9 + u * .15 - g * .2); int n = fine > .5 ? 4 : 1;          // the lights come with the camera
    for (int s = 0; s < n; s++) {                       // four looks a pixel when it rests, one while it turns
      vec2 q = uv + (n > 1 ? (vec2(s & 1, s >> 1) - .5) * .5 / min(size.y, size.x) : vec2(0)); vec3 d = normalize(g * 2.2 + r * q.x + u * q.y), c = ground; float t = max(.02, far - ${f(1.5 * size)}), part = 0.;
      for (int i = 0; i < 90; i++) { vec2 h = map(eye + d * t); if (h.x < ${f(.0009 * size)}) { part = h.y; break; } t += h.x * .9; if (t > far + ${f(2.6 * size)}) break; }
      float k0 = (${f(lo[1])} - eye.y) / d.y;                    // the table
      if (part > 0.) {
        vec3 p = eye + d * t, m = normal(p); vec4 s4 = paint(part, p); float k = max(dot(m, l1), 0.) * shadow(p + m * ${f(.005 * size)}, l1), near = clamp(map(p + m * ${f(.16 * size)}).x / ${f(.16 * size)}, .25, 1.), gloss = pow(max(dot(reflect(d, m), l1), 0.), mix(12., 70., s4.a));
        c = s4.rgb * (k * vec3(.86, .8, .72) + max(dot(m, l2), 0.) * vec3(.16, .18, .22) + (.24 + .16 * m.y) * near) + gloss * k * s4.a * .55 + pow(1. - max(dot(m, -d), 0.), 4.) * s4.a * .12;
      } ${table ? `else if (k0 > 0.) { vec3 p = eye + d * k0; vec2 rim = min(gl_FragCoord.xy, size - gl_FragCoord.xy) / min(size.x, size.y); float room_ = smoothstep(.0, .16, min(rim.x, rim.y)); float m = length((p - mid).xz) * ${f(scale)}; c *= mix(1., .42 + .58 * shadow(p, l1), smoothstep(2.6, .6, m) * room_); c *= mix(1. - .4 * room_ * smoothstep(.35, .0, map(p + vec3(0, ${f(.02 * size)}, 0)).x * ${f(scale)}), 1., smoothstep(.2, 1.5, m)); }` : ''}
      col += pow(clamp(c, 0., 1.), vec3(.4545)) / float(n);
    }
    o = vec4(col, 1);
  }`;
      let cv = e; const own = boxHeight(e);
      if (!(e instanceof HTMLCanvasElement)) { cv = document.createElement('canvas'); e.prepend(cv); } cv.style.display = 'block'; if (!cv.style.width) cv.style.width = '100%';
      if (cv !== e) cv.style.borderRadius = 'inherit';
      // A canvas nobody sized is twice as wide as high, and the thing in it came out small. A box that has a height of its own gives it.
      if (!cv.style.height && (cv !== e || cv.clientHeight < 200)) cv.style.height = own >= 200 ? own + 'px' : 'min(70vh, 520px)'; cv.style.touchAction = 'pan-y'; cv.style.cursor = 'grab'; cv.tabIndex = 0; cv.setAttribute('role', 'img'); cv.setAttribute('aria-label', (label || cv.getAttribute('aria-label') || 'An object') + '. Drag or use the arrow keys to turn it.');
      const p = program(cv, frag); if (!p) { cv.replaceWith(Object.assign(document.createElement('p'), { textContent: 'This view needs WebGL, which is switched off in this browser.' })); return; } const gl = p.gl;
      vases.forEach((v, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); gl.texImage2D(gl.TEXTURE_2D, 0, gl.R16F, v.N, v.N, 0, gl.RED, gl.FLOAT, v.data); for (const [k, x] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, x); gl.uniform1i(gl.getUniformLocation(gl.getParameter(gl.CURRENT_PROGRAM), 'v' + i), i); });
      p.set('room', room); let a = turn * Math.PI / 180, va = 0, held = false, x0 = 0, id = 0, rest = 0; const b = clamp(tilt, 2, 80) * Math.PI / 180;
      // Near enough to fill the picture, far enough that nothing leaves it on the way round, whatever the shape of the box.
      const stand = (x, y) => Math.max(wide * Math.hypot(1, 2.2 / x), 2.2 / y * (high * Math.cos(b) + wide * Math.sin(b) * .8) + wide * Math.cos(b) * .5) / zoom;
      // Drawn only while it turns: a thing at rest costs nothing.
      const draw = (fine) => { const k = Math.min(devicePixelRatio || 1, fine ? 1.5 : 1), w = Math.round(cv.clientWidth * k), h = Math.round(cv.clientHeight * k); if (!w || !h) return; if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } p.set('far', stand(w / Math.min(w, h) * .4, h / Math.min(w, h) * .4)); p.set('turn', [a, b]); p.set('fine', fine ? 1 : 0); p.draw(w, h); };
      const move = () => { id = 0; if (!held && Math.abs(va) > .0004) { a += va; va *= .94; draw(false); ask(); return; } draw(!held); }, ask = () => { if (!id) id = requestAnimationFrame(move); }; new ResizeObserver(ask).observe(cv);
      cv.onpointerdown = (v) => { held = true; va = 0; x0 = v.clientX; cv.setPointerCapture(v.pointerId); cv.style.cursor = 'grabbing'; };
      cv.onpointermove = (v) => { if (held) { va = (x0 - v.clientX) * .009; a += va; x0 = v.clientX; clearTimeout(rest); rest = setTimeout(() => { va = 0; }, 80); ask(); } };
      cv.onpointerup = cv.onpointercancel = () => { held = false; cv.style.cursor = 'grab'; if (calm.matches) va = 0; ask(); };
      cv.onkeydown = (v) => { const s = { ArrowLeft: -.2, ArrowRight: .2 }[v.key]; if (s) { v.preventDefault(); a += s; ask(); } };
    });
  }
  // The same turns as rot() in the shader, the other way round: where a corner ends up.
  function unturn([x, y, z], rx, ry, rz) {
    const mul = (m, v) => m.map((r) => r[0] * v[0] + r[1] * v[1] + r[2] * v[2]), [a, b, c, d, e, g] = [Math.sin(rx), Math.cos(rx), Math.sin(ry), Math.cos(ry), Math.sin(rz), Math.cos(rz)];
    // GLSL lists columns, so these rows are the transposed ones, which for a turn is its inverse.
    const X = [[1, 0, 0], [0, b, -a], [0, a, b]], Y = [[d, 0, c], [0, 1, 0], [-c, 0, d]], Z = [[g, -e, 0], [e, g, 0], [0, 0, 1]]; return mul(Z, mul(Y, mul(X, [x, y, z])));
  }

  window.Looks = { play, run, rng, shader, material, sky, field, ink, sketch, write, story, figure, ascii, pattern, poster, pixels, glass, machine, drawing, object, mix, blend, inkOn, between, smooth };
})();
