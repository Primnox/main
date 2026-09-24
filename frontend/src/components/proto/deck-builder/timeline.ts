/* Scene -> cursor actions. Pure: no React, no clock, no Math.random.
 *
 * The cursor is the progress. Every action here stands for something that
 * really happened — a box the layout engine placed, text the model wrote, a
 * finding the checker made — so the animation cannot run ahead of the build
 * or keep going after it stops. What IS invented is only the manner: the
 * arc, the pauses, the small overshoot that makes it read as a hand rather
 * than a tween.
 *
 * Speed is a parameter, not a constant, because the animation must never
 * slow the build down. When finished slides queue up faster than they can be
 * drawn, the caller raises `speed` (see catchUpSpeed) instead of making the
 * next slide wait.
 */
import type { Finding, SceneBox, SceneSlide } from './scene';

export type Point = { x: number; y: number };

export type Action =
  | { kind: 'move'; to: Point; ms: number; arc: number }
  | { kind: 'press'; ms: number }
  | { kind: 'drag'; boxId: string; ms: number }
  | { kind: 'type'; boxId: string; units: number; ms: number }
  | { kind: 'pause'; ms: number }
  | { kind: 'circle'; boxId: string; label: string; ms: number }
  | { kind: 'clear'; boxId: string }
  // Boxes that appear together beside a visited one, without a trip each.
  | { kind: 'burst'; boxIds: string[]; ms: number };

/* Tunables in the real build (decks.cursor_*). Named here so nothing below
   is a bare number. */
export const PACE = {
  moveBase: 180,
  movePerPt: 0.45,
  moveMax: 520,
  press: 70,
  dragBase: 180,
  dragPerPt: 0.4,
  dragMax: 420,
  titleCharsPerSec: 55,
  wordsPerSec: 12,
  pauseMin: 80,
  pauseMax: 240,
  endOfSlide: 350,
  circle: 520,
  arcMin: 0.06,
  arcMax: 0.14,
  jitter: 2,
  minSpeed: 0.75,
  maxSpeed: 4,
  // A slide's drawing should take about this share of the time the model
  // takes to write the next one: the cursor is never idle for long and never
  // falls behind.
  fillShare: 0.9,
  // No box is typed for longer than this: a long paragraph is revealed a
  // word at a time but faster, rather than holding up the slide.
  typeCap: 900,
  // Most the cursor visits on one slide; everything else arrives in bursts.
  maxVisits: 5,
  burst: 260,
} as const;

/* One slide queued: normal pace. Each extra one waiting adds 75%. */
export function catchUpSpeed(queued: number): number {
  return Math.min(PACE.maxSpeed, 1 + 0.75 * Math.max(0, queued - 1));
}

/* The speed to draw one slide at.
 *
 * Measured in the prototype: a ten-box KPI slide takes ~13 s to draw at
 * normal pace, while a local 9B delivers a slide every 2-3 s. A fixed pace
 * with catch-up still fell four slides behind. So the pace follows the
 * build: the drawing is stretched or squeezed to fill the time the model
 * is taking per slide (an average of the gaps actually seen), and catch-up
 * still applies on top when slides are already waiting. */
export function paceFor(drawMsAtNormal: number, slideGapMs: number, queued: number,
                        actionCount = 0): number {
  // Each action costs at least a frame whatever its duration; measured, that
  // is ~0.3 s a slide that otherwise piles up as drift.
  const budget = Math.max(slideGapMs * 0.4, slideGapMs * PACE.fillShare - actionCount * FRAME_MS);
  const fit = drawMsAtNormal / budget;
  return Math.min(PACE.maxSpeed, Math.max(PACE.minSpeed, fit, catchUpSpeed(queued)));
}

/* Same actions, played faster or slower. Built once at normal pace so the
   random choices (arc, pauses) do not change with the speed. */
export function atSpeed(actions: Action[], speed: number): Action[] {
  return actions.map((a) => ('ms' in a ? { ...a, ms: a.ms / speed } : a));
}

/* Moving average of the gaps between slides arriving. The first guess is a
   local 9B's typical pace; it corrects itself after one slide. */
export function nextGap(previous: number, observed: number): number {
  return previous * 0.6 + observed * 0.4;
}
export const FIRST_GAP_GUESS = 3000;
export const FRAME_MS = 16.7;

/* Reading order: top to bottom, then left to right, with a tolerance so two
   boxes on the same row are not ordered by a 2pt difference in their tops. */
export function readingOrder(boxes: SceneBox[]): SceneBox[] {
  const ROW = 24;
  return [...boxes].sort((a, b) =>
    Math.abs(a.y - b.y) > ROW ? a.y - b.y : a.x - b.x);
}

function clamp(v: number, lo: number, hi: number) {
  return Math.max(lo, Math.min(hi, v));
}

/* Deterministic stand-in for Math.random, so a test can assert on a
   timeline and the same scene always animates the same way. */
export function seeded(seed: number): () => number {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 0x100000000;
  };
}

function wordCount(box: SceneBox): number {
  const text = box.text ?? (box.lines ?? []).join(' ');
  return text.split(/\s+/).filter(Boolean).length;
}

/* Which boxes the cursor visits, and which appear alongside them.
 *
 * Visiting every box does not scale with a designed slide. Measured on the
 * sample deck: the richer layouts have 14-16 boxes each, 15-18 s of drawing
 * at normal pace, and still 5-6 s at 4x against a model that delivers a
 * slide every ~2.6 s — ten seconds behind by the last slide. So the cursor
 * visits at most PACE.maxVisits things per slide: the title, then the
 * heaviest elements (the big figure, the chart, the timeline). Every other
 * box arrives in a quick burst beside whichever of those it sits nearest.
 * The slide still visibly assembles; the cursor just does not fetch every
 * label by hand. */
function weight(b: SceneBox): number {
  if (b.kind === 'shape') return b.w * b.h;
  if (b.kind === 'metric') return b.size * b.size * Math.max(1, (b.text ?? '').length);
  if (b.kind === 'bullets') return b.w * b.h * 0.5;
  return b.w * b.h * 0.25;
}

export function choreograph(all: SceneBox[]): { lead: SceneBox; burst: SceneBox[] }[] {
  // Deck furniture is there from the start; the cursor only builds content.
  const boxes = all.filter((b) => !b.chrome);
  if (!boxes.length) return [];
  const title = boxes.find((b) => b.kind === 'title');
  const rest = boxes.filter((b) => b !== title);
  const anchors = [...rest].sort((a, b) => weight(b) - weight(a))
    .slice(0, PACE.maxVisits - (title ? 1 : 0));
  const leads = readingOrder([...(title ? [title] : []), ...anchors]);
  const centre = (b: SceneBox) => ({ x: b.x + b.w / 2, y: b.y + b.h / 2 });
  const inside = (c: SceneBox, b: SceneBox) =>
    b.x >= c.x && b.y >= c.y && b.x + b.w <= c.x + c.w && b.y + b.h <= c.y + c.h;
  const bursts = new Map<SceneBox, SceneBox[]>(leads.map((l) => [l, []]));
  for (const b of rest) {
    if (leads.includes(b)) continue;
    // A label inside a bar belongs to that bar; otherwise, the nearest lead.
    const owner = leads.find((l) => l.kind === 'shape' && inside(l, b))
      ?? leads.reduce((best, l) => {
        const d = Math.hypot(centre(l).x - centre(b).x, centre(l).y - centre(b).y);
        const bd = Math.hypot(centre(best).x - centre(b).x, centre(best).y - centre(b).y);
        return d < bd ? l : best;
      });
    bursts.get(owner)!.push(b);
  }
  return leads.map((lead) => ({ lead, burst: readingOrder(bursts.get(lead)!) }));
}

function typeAction(box: SceneBox, speed: number): Action | null {
  if (box.kind === 'shape') return null;
  // Titles and figures are typed letter by letter; body text a word at a time.
  const byChar = box.kind === 'title' || box.kind === 'metric';
  const units = byChar ? (box.text ?? '').length : wordCount(box);
  const rate = byChar ? PACE.titleCharsPerSec : PACE.wordsPerSec;
  const ms = Math.min((units / rate) * 1000, PACE.typeCap);
  return { kind: 'type', boxId: box.id, units, ms: ms / speed };
}

export function actionsForSlide(
  slide: SceneSlide,
  from: Point,
  opts: { speed: number; rand: () => number },
): Action[] {
  const { speed, rand } = opts;
  const out: Action[] = [];
  let at = from;
  const between = () =>
    PACE.pauseMin + rand() * (PACE.pauseMax - PACE.pauseMin);
  const jitter = () => (rand() * 2 - 1) * PACE.jitter;

  for (const { lead, burst } of choreograph(slide.boxes)) {
    // Aim at the box's top-left corner, where a drag would start. A shape
    // that starts off the canvas is aimed at where it enters it.
    const target = { x: Math.max(8, lead.x) + jitter(), y: Math.max(8, lead.y) + jitter() };
    const dist = Math.hypot(target.x - at.x, target.y - at.y);
    out.push({
      kind: 'move',
      to: target,
      ms: clamp(PACE.moveBase + dist * PACE.movePerPt, PACE.moveBase, PACE.moveMax) / speed,
      arc: (rand() < 0.5 ? -1 : 1) * (PACE.arcMin + rand() * (PACE.arcMax - PACE.arcMin)),
    });
    out.push({ kind: 'press', ms: PACE.press / speed });
    out.push({
      kind: 'drag',
      boxId: lead.id,
      ms: clamp(PACE.dragBase + Math.sqrt(lead.w * lead.h) * PACE.dragPerPt,
                PACE.dragBase, PACE.dragMax) / speed,
    });
    at = { x: Math.min(952, lead.x + lead.w), y: Math.min(532, lead.y + lead.h) };
    const typed = typeAction(lead, speed);
    if (typed) out.push(typed);
    if (burst.length) out.push({ kind: 'burst', boxIds: burst.map((b) => b.id), ms: PACE.burst / speed });
    out.push({ kind: 'pause', ms: between() / speed });
  }
  out.push({ kind: 'pause', ms: PACE.endOfSlide / speed });
  return out;
}

/* The checker found problems: circle each one, then clear it so the fixed
   version can be drawn in its place. */
export function actionsForFindings(
  slide: SceneSlide,
  findings: Finding[],
  opts: { speed: number },
): Action[] {
  const out: Action[] = [];
  for (const f of findings) {
    const box = slide.boxes.find((b) => b.id === f.boxId);
    if (!box) continue;
    out.push({ kind: 'move', to: { x: box.x + box.w - 12, y: box.y - 10 }, ms: 380 / opts.speed, arc: 0.1 });
    out.push({ kind: 'circle', boxId: box.id, label: f.detail, ms: PACE.circle / opts.speed });
    out.push({ kind: 'pause', ms: 700 / opts.speed });
    out.push({ kind: 'clear', boxId: box.id });
  }
  return out;
}

export function totalMs(actions: Action[]): number {
  return actions.reduce((sum, a) => sum + ('ms' in a ? a.ms : 0), 0);
}
