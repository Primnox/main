/* The week as a wave: high over a day that is full, low over one with nothing on it, and the drop at rest on today's
 * crest. In a canvas's own terms, for a Painted (liquid/Painted.tsx); how high each day is comes from the page
 * (WeekWave.tsx), which measures what stands in it, so no pill is ever taller than its wave. */
import { INK } from '../desk/colours';
import { ball, neck, towards, type Ball } from '../liquid/shapes';

export type Crest = { /** The middle of the day, and how wide it is. */ x: number; wide: number; /** How far up from the bottom the wave is over it. */ high: number };
export type Water = { crests: Crest[]; /** Where along it the drop rests, which is today; null in a week without today. */ drop: number | null; r: number };

const BUMP = 26;
/** The larger of two, without a corner where they meet. */
const over = (a: number, b: number) => {
  const h = Math.max(BUMP - Math.abs(a - b), 0) / BUMP;
  return Math.max(a, b) + h * h * BUMP * 0.25;
};
const smooth = (t: number) => { const c = Math.min(1, Math.max(0, t)); return c * c * (3 - 2 * c); };

/** How far up the wave is at `x`. Level over a day's own pills, a little higher in the middle, and gone a day away. */
export function height(water: Pick<Water, 'crests'>, x: number): number {
  const low = Math.min(...water.crests.map((c) => c.high));
  let up = 0;
  for (const c of water.crests) {
    const rise = c.high - low;
    if (rise <= 0) continue;
    const from = Math.abs(x - c.x) - c.wide * 0.4;
    const round = Math.min(10, rise * 0.12) * Math.cos(Math.min(1, Math.abs(x - c.x) / (c.wide / 2)) * (Math.PI / 2));
    up = over(up, rise * (1 - smooth(from / (c.wide * 0.85))) + round);
  }
  // Water with nothing in it is calm, and not a ruled line.
  return low + up + Math.sin(x / 74 + 0.8) * 2.4 + Math.sin(x / 31) * 1.1;
}

/** Part of the way from one to another: the water rises and falls, and the drop, which is on it, goes along. */
export function between(a: Water, b: Water, k: number): Water {
  const mix = (p: number, q: number) => p + (q - p) * k;
  return {
    crests: b.crests.map((c, i) => ({ ...c, high: mix(a.crests[i]?.high ?? c.high, c.high) })),
    drop: b.drop === null || a.drop === null ? b.drop : mix(a.drop, b.drop),
    r: a.drop === null ? Math.max(0, mix(0, b.r)) : b.r,
  };
}
const near = (p: number, q: number) => Math.abs(p - q) < 0.5;
/** In the same place across, whatever is in it: the page was not made wider or narrower. */
export const level = (a: Water, b: Water) => a.crests.length === b.crests.length && a.crests.every((c, i) => near(c.x, b.crests[i].x) && near(c.wide, b.crests[i].wide));
export const same = (a: Water, b: Water) => level(a, b) && a.r === b.r && (a.drop === null || b.drop === null ? a.drop === b.drop : near(a.drop, b.drop)) && a.crests.every((c, i) => near(c.high, b.crests[i].high));

const STEP = 4;
function surface(pen: CanvasRenderingContext2D, w: number, at: (x: number) => number) {
  pen.moveTo(0, at(0));
  for (let x = STEP; x < w + STEP; x += STEP) pen.lineTo(Math.min(w, x), at(Math.min(w, x)));
}

export type Look = { ground: string | null; water: string; lines: string | null; brand: string; lit: boolean };
const EDGE = 24;

export function paintWave(pen: CanvasRenderingContext2D, w: number, h: number, water: Water, look: Look) {
  const top = (x: number) => h - height(water, x);
  pen.save();
  pen.beginPath();
  pen.roundRect(0, 0, w, h, EDGE);
  pen.clip();
  if (look.ground) {
    pen.fillStyle = look.ground;
    pen.fillRect(0, 0, w, h);
  }
  pen.fillStyle = look.water;
  pen.beginPath();
  surface(pen, w, top);
  pen.lineTo(w, h);
  pen.lineTo(0, h);
  pen.closePath();
  pen.fill();
  if (look.lines) {
    // As the water gets deeper it gets calmer. Above the names of the days, and behind the pills.
    const low = Math.min(...water.crests.map((c) => c.high));
    pen.lineWidth = 2;
    pen.lineCap = 'round';
    pen.strokeStyle = look.lines;
    [0.5, 0.3, 0.16].forEach((alpha, i) => {
      pen.globalAlpha = alpha;
      pen.beginPath();
      surface(pen, w, (x) => h - (low + (height(water, x) - low) * (1 - 0.13 * (i + 1))) + 9 * (i + 1));
      pen.stroke();
    });
    pen.globalAlpha = 1;
  }
  pen.restore();
  if (water.drop === null || water.r <= 0) return;
  const crest = top(water.drop);
  drop(pen, { x: water.drop, y: crest - water.r * 0.82, r: water.r }, crest, look);
}

function drop(pen: CanvasRenderingContext2D, b: Ball, crest: number, look: Look) {
  if (look.lit) {
    // Liquid runs together where it touches.
    neck(pen, b, { x: b.x, y: crest + b.r * 0.9, r: b.r * 1.2 }, [look.brand, look.water], b.r * 1.5);
    ball(pen, b, look.brand);
    return;
  }
  const glow = pen.createRadialGradient(b.x, b.y, b.r * 0.9, b.x, b.y, b.r * 2.3);
  glow.addColorStop(0, `${look.brand}66`);
  glow.addColorStop(1, `${look.brand}00`);
  pen.fillStyle = glow;
  pen.beginPath();
  pen.arc(b.x, b.y, b.r * 2.3, 0, Math.PI * 2);
  pen.fill();
  const round = pen.createRadialGradient(b.x - b.r * 0.34, b.y - b.r * 0.42, b.r * 0.05, b.x, b.y, b.r * 1.05);
  round.addColorStop(0, '#ffffff');
  round.addColorStop(0.34, towards(look.brand, '#ffffff', 0.35));
  round.addColorStop(0.7, look.brand);
  round.addColorStop(1, towards(look.brand, INK, 0.28));
  pen.fillStyle = round;
  pen.beginPath();
  pen.arc(b.x, b.y, b.r, 0, Math.PI * 2);
  pen.fill();
}
