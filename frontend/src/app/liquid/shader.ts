/* A slab of liquid with a drop pouring into it, for one card.
 *
 * The first drawings of it (2026-12-23) walked a ray through a shape for every pixel, 260 steps of it: a still took
 * seconds. This is the same light on a shape that is only as deep as it is far from its edge, which is what a slab lying
 * flat looks like from above: three looks at the outline a pixel, and no ray. */
export const VERTEX = `#version 300 es
in vec2 a; void main() { gl_Position = vec4(a, 0., 1.); }`;

export const FRAGMENT = `#version 300 es
precision highp float;
out vec4 o;
uniform vec2 R;        // the canvas, in CSS pixels
uniform float S;       // device pixels to one of those
uniform vec4 B;        // the card in it: left, top, width, height
uniform vec4 Q;        // the drop: x, y, radius; and how wide the neck under it is
uniform float K;       // how far it has poured, 0 to 1
uniform float T;       // time, for the wobble
uniform vec4 W;        // a touch: x, y, how long ago, how hard
uniform vec3 L, M, D;  // its colour, lighter and darker
uniform float G;       // 1 on a light page
uniform vec4 P;        // poured and not lit: the drop's own colour, and 1

float sm(float a, float b, float k, out float h) { h = clamp(.5 + .5 * (b - a) / k, 0., 1.); return mix(b, a, h) - k * h * (1. - h); }
float slab(vec2 p, vec2 b, float r) { vec2 q = abs(p) - b + r; return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - r; }
float wave(vec2 p) { return sin(p.x * .013 + T + .6 * sin(p.y * .017)) * .6 + sin(p.y * .021 - T * .8 + p.x * .006) * .4; }

// How far inside (negative) a point is, and how deep the liquid is there before it lies flat.
vec2 shape(vec2 p) {
  float open = smoothstep(.12, 1., K), rise = smoothstep(0., .3, K);
  vec2 full = B.zw * .5, c = B.xy + full;
  // It lands under the drop, and runs out to its own size from there.
  vec2 half_ = mix(vec2(Q.z * .5, 3.), full, vec2(open, smoothstep(.05, .8, K)));
  vec2 at = mix(vec2(Q.x, B.y + 6.), c, vec2(open, smoothstep(.05, .8, K)));
  float loose = 1. + 3.2 * sin(open * 3.1416);
  float d = slab(p - at, half_, min(30., min(half_.x, half_.y))) + wave(p) * 1.7 * loose, deep = 24.;
  d += 40. * (1. - smoothstep(.02, .14, K));                    // there is a drop before there is anything under it
  float h, r = Q.z * rise * mix(1.18, 1., open);
  if (r > 1.) {
    float b = length((p - Q.xy) * vec2(1., mix(.9, 1., open))) - r + wave(p * 2.1 + 40.) * 1.5;
    d = sm(d, b, 10., h); deep = mix(r, deep, h);
    vec2 u = vec2(Q.x, Q.y), v = vec2(Q.x, B.y + 16.); float t = clamp(dot(p - u, v - u) / dot(v - u, v - u), 0., 1.);
    float n = length(p - mix(u, v, t)) - mix(r * .5, Q.w, t);
    d = sm(d, n, 30., h); deep = mix(max(Q.w, 12.), deep, h);
  }
  return vec2(d, max(deep, 6.));
}
float up(vec2 p) { vec2 s = shape(p); float t = clamp(-s.x / s.y, 0., 1.); float z = s.y * sqrt(1. - (1. - t) * (1. - t));
  if (W.w > 0.) { float a = length(p - W.xy), w = a - W.z * 420.; z += W.w * 5. * exp(-w * w / 900.) * sin(a * .11 - W.z * 26.) * exp(-W.z * 2.4); }
  return z; }

float box(vec3 d, vec3 c, vec3 u, vec3 v, float w, float h, float s) { float t = dot(d, c); if (t <= 0.) return 0.; vec3 q = d / t - c; return smoothstep(w + s, w - s, abs(dot(q, u))) * smoothstep(h + s, h - s, abs(dot(q, v))); }
// The room it lies in: a window up to the left, a tube to the right, a little pink and a little sea at its foot.
vec3 room(vec3 d) {
  vec3 c = D * .16 * smoothstep(-.3, 1., d.y);
  c += vec3(4.6) * box(d, normalize(vec3(-.55, .92, .62)), normalize(vec3(.86, .5, 0.)), normalize(vec3(-.3, .5, -.8)), .62, .17, .05);
  c += mix(L, vec3(1.), .35) * 2.6 * box(d, normalize(vec3(1., .30, .34)), normalize(vec3(-.2, 1., 0.)), normalize(vec3(.3, 0., -1.)), .95, .06, .04);
  c += vec3(1., .40, .42) * 1.0 * box(d, normalize(vec3(-1., -.32, .25)), vec3(0., 1., 0.), normalize(vec3(.3, 0., 1.)), .7, .10, .10);
  c += vec3(.12, .85, .84) * 1.0 * box(d, normalize(vec3(.35, -1., .30)), vec3(1., 0., 0.), normalize(vec3(0., .3, 1.)), 1.1, .13, .12);
  return c;
}
void main() {
  vec2 p = vec2(gl_FragCoord.x, R.y * S - gl_FragCoord.y) / S;
  vec2 s = shape(p);
  float in_ = smoothstep(.5, -.5, s.x * S);
  // No further than the room there is round the card (engine.ts SIDE), or it ends in a straight line.
  float shade = (1. - P.w) * G * .26 * pow(smoothstep(10., -8., shape(p - vec2(0., 3.)).x), 1.4) * (1. - in_);
  if (in_ <= 0.) { o = vec4(D * .3, 1.) * shade; return; }
  float down = clamp((p.y - B.y) / B.w, 0., 1.);
  if (P.w > .5) {
    // Flat, as the tiles are: the app's own drop, turning into the card's colour as it runs in.
    vec3 drop = mix(P.rgb, mix(P.rgb, vec3(1.), .5), smoothstep(Q.z * 1.5, 0., length(p - Q.xy + Q.z * vec2(.35, .45))));
    vec3 c = mix(drop, M, smoothstep(Q.z * .7, Q.z * 2.1, length(p - Q.xy)));
    c = pow(clamp(c, 0., 1.), vec3(1. / 2.2)); o = vec4(c * in_, in_); return;
  }
  float z = up(p); vec2 g = vec2(up(p + vec2(1., 0.)) - z, up(p + vec2(0., 1.)) - z);
  vec3 N = normalize(vec3(-g.x, g.y, 1.));                       // y up, as light is thought of
  float nv = N.z, F = .04 + .96 * pow(1. - nv, 5.);
  vec3 e = room(reflect(vec3(0., 0., -1.), N));
  float lit = dot(N, normalize(vec3(-.42, .74, .62)));
  // Flat in the middle, it is the card's own colour, for the words: only near the rim does it go deep and bright.
  float rim = 1. - smoothstep(0., 1., clamp(-s.x / (s.y * .95), 0., 1.));
  float ray = .5 + .5 * sin((p.x + p.y * .55) * .010 + T * .35 + 1.2 * sin(p.y * .006 + T * .2));
  vec3 c = M * mix(1.06, .88, down) * mix(.96, 1.04, ray * ray);
  // Under the drop it is deeper: it stands on what it has poured.
  c *= 1. - .16 * exp(-pow(length((p - vec2(Q.x, B.y + 22.)) * vec2(1., 1.25)) / (Q.z * 1.5), 2.)) * K;
  c = mix(c, mix(D, L, smoothstep(-.25, 1., lit)), rim * .80);
  c += L * .16 * pow(clamp(1. - nv, 0., 1.), 2.);
  // The window is seen at the near end of the slab, and whole in the drop.
  float near_ = mix(smoothstep(.72, .10, (p.x - B.x) / B.z), 1., smoothstep(B.y + 4., B.y - 8., p.y));
  c = c * (1. - F * .8) + e * (F * .55 + .16) * mix(.22, 1., max(near_, smoothstep(.5, 1., down)));
  c = pow(clamp(c, 0., 1.), vec3(1. / 2.2));
  o = vec4(c * in_, in_) + vec4(D * .3, 1.) * shade;
}`;
