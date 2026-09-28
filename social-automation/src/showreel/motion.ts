// Frame-pure motion helpers. No CSS transitions anywhere: every value is a
// function of the frame so the render is deterministic.
import { Easing, interpolate } from "remotion";

export const EXPO_OUT = Easing.bezier(0.16, 1, 0.3, 1);
export const QUART_OUT = Easing.bezier(0.25, 1, 0.5, 1);
export const QUART_IN = Easing.bezier(0.5, 0, 0.75, 0);
export const EXPO_IN = Easing.bezier(0.7, 0, 0.84, 0);
export const WHIP = Easing.bezier(0.8, 0, 0.2, 1);
export const IN_OUT = Easing.bezier(0.65, 0, 0.35, 1);
export const BACK_OUT = Easing.bezier(0.34, 1.56, 0.64, 1);
export const LINEAR = (x: number) => x;

/** Clamped 0→1 (or a→b) progress between two frames. */
export const tween = (
  frame: number,
  start: number,
  end: number,
  ease: (x: number) => number = EXPO_OUT,
  from = 0,
  to = 1,
) =>
  interpolate(frame, [start, end], [from, to], {
    easing: ease,
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

/** Deterministic hash → [0, 1). */
export const hash = (n: number) => {
  const s = Math.sin(n * 127.1 + 311.7) * 43758.5453123;
  return s - Math.floor(s);
};

/** Smooth 1-D value noise → [-1, 1]. */
export const noise = (x: number, seed = 0) => {
  const i = Math.floor(x);
  const f = x - i;
  const u = f * f * (3 - 2 * f);
  return lerp(hash(i + seed * 101.3), hash(i + 1 + seed * 101.3), u) * 2 - 1;
};

/** Decaying camera shake that starts at `at`. */
export const shake = (frame: number, at: number, dur: number, amp: number) => {
  const t = frame - at;
  if (t < 0 || t > dur) return { x: 0, y: 0, r: 0 };
  const k = Math.pow(1 - t / dur, 2) * amp;
  return {
    x: noise(t * 0.9, 1) * k,
    y: noise(t * 0.9, 2) * k,
    r: noise(t * 0.7, 3) * k * 0.02,
  };
};

/** Zero-pad without String.prototype.padStart (tsconfig targets es2015 libs). */
export const pad = (n: number, len: number) => {
  let s = String(Math.floor(n));
  while (s.length < len) s = "0" + s;
  return s;
};

const GLYPHS = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789#%&*+=/<>";

/**
 * Decode effect: resolved characters sweep left→right, a band of cycling
 * glyphs leads them, and untouched characters stay blank (spaces keep width
 * so monospace layout never jumps).
 */
export const scramble = (
  text: string,
  progress: number,
  frame: number,
  seed = 0,
  band = 5,
) => {
  if (progress >= 1) return text;
  const n = text.length;
  const resolved = Math.floor(progress * (n + band));
  let out = "";
  for (let i = 0; i < n; i++) {
    const ch = text[i];
    if (ch === " ") {
      out += " ";
    } else if (i < resolved - band) {
      out += ch;
    } else if (i < resolved) {
      const g = Math.floor(
        hash(i * 7.13 + Math.floor(frame / 2) * 3.7 + seed) * GLYPHS.length,
      );
      out += GLYPHS[g];
    } else {
      out += " ";
    }
  }
  return out;
};

/** Typewriter slice. */
export const typed = (
  text: string,
  frame: number,
  start: number,
  cps: number,
) => text.slice(0, Math.max(0, Math.floor((frame - start) * cps)));

/** On/off flicker for CRT-style appear/disappear. */
export const flicker = (frame: number, start: number, seed = 0) => {
  const t = frame - start;
  if (t < 0) return 0;
  if (t > 6) return 1;
  return hash(t * 13.7 + seed) > 0.45 ? 1 : 0.15;
};

/** Velocity-driven squash & stretch for a moving square. */
export const smear = (vx: number, vy: number, k = 0.06, max = 6) => {
  const v = Math.sqrt(vx * vx + vy * vy);
  const stretch = Math.min(1 + v * k, max);
  const angle = (Math.atan2(vy, vx) * 180) / Math.PI;
  return { stretch, squash: 1 / Math.sqrt(stretch), angle };
};
