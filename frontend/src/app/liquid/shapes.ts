/* Shapes for a Painted (Painted.tsx): what the drop is made of, in a canvas's own terms. */
export type Ball = { x: number; y: number; r: number };

export function ball(pen: CanvasRenderingContext2D, b: Ball, colour: string) {
  pen.fillStyle = colour;
  pen.beginPath();
  pen.arc(b.x, b.y, Math.max(0, b.r), 0, Math.PI * 2);
  pen.fill();
}

/** Two balls joined as liquid joins them: wide where it leaves each, `thin` pixels in the middle, one colour turning into
 *  the other. The balls themselves are drawn by whoever has them, after. */
export function neck(pen: CanvasRenderingContext2D, a: Ball, b: Ball, colours: [string, string], thin = 10) {
  const [dx, dy] = [b.x - a.x, b.y - a.y];
  const d = Math.hypot(dx, dy);
  if (d < 1) return;
  const [ux, uy, nx, ny] = [dx / d, dy / d, -dy / d, dx / d];
  // Where it leaves a ball: a third of the way round from the line between them.
  const lean = 0.95;
  const on = (o: Ball, along: number, side: number) => [o.x + (ux * along * Math.cos(lean) + nx * side * Math.sin(lean)) * o.r, o.y + (uy * along * Math.cos(lean) + ny * side * Math.sin(lean)) * o.r] as const;
  const gap = Math.max(0, d - a.r - b.r);
  const m = { x: a.x + ux * (a.r + gap / 2), y: a.y + uy * (a.r + gap / 2) };
  const half = Math.min(thin / 2, a.r, b.r);
  const [a1, a2, b1, b2] = [on(a, 1, 1), on(a, 1, -1), on(b, -1, 1), on(b, -1, -1)];
  const waist = (s: number) => [m.x + nx * half * s, m.y + ny * half * s] as const;
  const pull = Math.min(gap / 2, 60) * 0.7;
  const fill = pen.createLinearGradient(a.x, a.y, b.x, b.y);
  fill.addColorStop(Math.min(0.95, a.r / d), colours[0]);
  fill.addColorStop(Math.max(0.05, 1 - b.r / d), colours[1]);
  pen.fillStyle = fill;
  pen.beginPath();
  pen.moveTo(...a1);
  pen.quadraticCurveTo(waist(1)[0] - ux * pull, waist(1)[1] - uy * pull, ...waist(1));
  pen.quadraticCurveTo(waist(1)[0] + ux * pull, waist(1)[1] + uy * pull, ...b1);
  pen.lineTo(...b2);
  pen.quadraticCurveTo(waist(-1)[0] + ux * pull, waist(-1)[1] + uy * pull, ...waist(-1));
  pen.quadraticCurveTo(waist(-1)[0] - ux * pull, waist(-1)[1] - uy * pull, ...a2);
  pen.closePath();
  pen.fill();
}

/** A colour part of the way to another: "#3FB8AE", "#0c0c14", 0.2. */
export const towards = (a: string, b: string, t: number) =>
  `#${[1, 3, 5].map((i) => Math.round(parseInt(a.slice(i, i + 2), 16) + (parseInt(b.slice(i, i + 2), 16) - parseInt(a.slice(i, i + 2), 16)) * t).toString(16).padStart(2, '0')).join('')}`;
