import type { BrandVariants } from '@fluentui/react-components';

/* A palette from one colour of the person's own.
 *
 * The same way the other palettes were made (scripts/gen-palette-ramps.mjs): the lightness and chroma
 * of Lavender's ramp, which Microsoft's Theme Designer drew, stretched to land on three colours. Here
 * the three come from one: its hue throughout, as strong as it is, at the lightness those roles have
 * in the nine palettes. So a colour too dark or too pale to read is moved until it can be, and any
 * colour is one the app can be drawn in. tests/own-colour.test.tsx tries all round the wheel. */

type Lch = [L: number, C: number, H: number];
const STEPS = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160] as const;
const LAVENDER = ['#020204', '#16161D', '#222331', '#2D2E42', '#383A54', '#434667', '#4F527B', '#5B5F8F', '#676CA3', '#737AB8', '#8087CE', '#8E95E1', '#A0A4E6', '#B1B4EB', '#C2C4EF', '#D3D3F4'];

export const isHex = (v: unknown): v is string => typeof v === 'string' && /^#[0-9a-f]{6}$/i.test(v);

// sRGB <-> OKLab, after Björn Ottosson.
const toLin = (c: number) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const toGam = (c: number) => (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);
export function hexToLch(hex: string): Lch {
  const [r, g, b] = [1, 3, 5].map((i) => toLin(parseInt(hex.slice(i, i + 2), 16) / 255));
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
  const B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, Math.hypot(A, B), Math.atan2(B, A)];
}
/** The strongest of that hue there is at that lightness, up to C: never a channel cut short. */
export function lchToHex([L, C, H]: Lch): string {
  for (let c = C; c >= 0; c -= 0.002) {
    const [A, B] = [c * Math.cos(H), c * Math.sin(H)];
    const l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3;
    const m = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3;
    const s = (L - 0.0894841775 * A - 1.291485548 * B) ** 3;
    const rgb = [
      4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
      -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
      -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    ];
    if (rgb.every((v) => v >= -1e-4 && v <= 1 + 1e-4)) {
      return `#${rgb.map((v) => Math.round(toGam(Math.min(1, Math.max(0, v))) * 255).toString(16).padStart(2, '0')).join('')}`.toUpperCase();
    }
  }
  return lchToHex([Math.max(0, Math.min(1, L)), 0, 0]);
}

const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
/* Where the main step may be: bright enough to be read on a raised dark surface, not so bright that
   the light step above it has nowhere to go. */
const MAIN_L = [0.7, 0.8] as const;
const DEEP_L = 0.43;
const LIGHT_L = 0.885;
const MOST_C = 0.17;

const T = LAVENDER.map(hexToLch);
const at = (step: number) => T[step / 10 - 1];

export function ownRamp(hex: string): BrandVariants {
  const [L, C, H] = hexToLch(isHex(hex) ? hex : LAVENDER[11]);
  const strength = Math.min(C, MOST_C);
  const pins: Record<90 | 120 | 150, Lch> = {
    90: [DEEP_L, strength * 0.72, H],
    120: [clamp(L, ...MAIN_L), strength, H],
    150: [LIGHT_L, strength * 0.5, H],
  };
  const out: Record<number, string> = {};
  for (const step of STEPS) {
    let l: number;
    let c: number;
    if (step <= 90) {
      l = at(step)[0] * (pins[90][0] / at(90)[0]);
      c = at(step)[1] * (pins[90][1] / at(90)[1]);
    } else if (step > 150) {
      const k = (at(step)[0] - at(150)[0]) / (1 - at(150)[0]);
      l = pins[150][0] + k * (1 - pins[150][0]);
      c = pins[150][1] * (at(step)[1] / at(150)[1]);
    } else {
      const [a, b] = step <= 120 ? ([90, 120] as const) : ([120, 150] as const);
      const k = (at(step)[0] - at(a)[0]) / (at(b)[0] - at(a)[0]);
      l = pins[a][0] + (pins[b][0] - pins[a][0]) * k;
      c = pins[a][1] + (pins[b][1] - pins[a][1]) * k;
    }
    out[step] = lchToHex([l, c, H]);
  }
  return out as unknown as BrandVariants;
}

/** White on a colour, as a contrast ratio. */
export const whiteOn = (hex: string): number => {
  const [r, g, b] = [1, 3, 5].map((i) => toLin(parseInt(hex.slice(i, i + 2), 16) / 255));
  return 1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05);
};

/** Whether the colour had to be moved to be readable: said beside it, so it isn't a surprise. */
export const wasMoved = (hex: string): boolean => {
  const [L, C] = hexToLch(hex);
  return L < MAIN_L[0] - 0.015 || L > MAIN_L[1] + 0.015 || C > MOST_C + 0.01;
};
