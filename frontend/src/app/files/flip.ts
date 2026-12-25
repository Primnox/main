/* How the shelf moves (FilesShelf.tsx): where each file stands, and the push that brings the next one to the middle.
 * No React in here. The shelf is redrawn sixty times a second while it moves, and only `transform` and `opacity` are
 * written, straight on the elements: asked of React, 800 files flipped past at the pace of a held key fell behind. */
import { prefersReducedMotion } from '../../lib/motionPrefs';

export type Spot = { x: number; z: number; turn: number; seen: number; shade: number; over: number };

/** Where a file stands that is `d` places from the middle, on cards `w` wide. The first place to each side is a turn
 *  and a step away; past it they stand close, like records in a crate. `reach` is how many are seen to each side. */
export function spot(d: number, w: number, reach: number): Spot {
  const near = Math.max(-1, Math.min(1, d));
  const far = d - near;
  const away = Math.abs(near);
  return {
    x: near * w * 0.74 + far * w * 0.27,
    z: -away * w * 0.16,
    turn: -near * 56,
    // The last one fades, so none is cut by the edge of the screen.
    seen: Math.max(0, Math.min(1, reach + 0.55 - Math.abs(d))),
    shade: away * 0.34 + Math.min(0.24, Math.abs(far) * 0.12),
    over: 100 - Math.round(Math.abs(d) * 2),
  };
}

/** Which files are in the page: those that can be seen and one more each side, and all between where the shelf is and
 *  where it is going. */
export function inPage(mid: number, at: number, reach: number, count: number): [from: number, to: number] {
  if (!count) return [0, -1];
  return [Math.max(0, Math.min(mid, at) - reach - 1), Math.min(count - 1, Math.max(mid, at) + reach + 1)];
}

/** Where a shelf let go of comes to rest: a flick carries it a few further, and always at least one. */
export function landing(pos: number, speed: number, from: number, count: number): number {
  const by = Math.max(-6, Math.min(6, speed * 0.16));
  let to = Math.round(pos + by);
  if (to === from && Math.abs(speed) > 1.1) to = from + Math.sign(speed);
  return Math.max(0, Math.min(count - 1, to));
}

/** Further than this isn't flipped through: it starts again this near, and arrives. */
const RUN = 6;
/** How hard it is pulled. It never swings past: there with no bounce in about a third of a second. */
const PULL = 15;

export class Flip {
  pos = 0;
  to = 0;
  count = 0;
  /** Someone has hold of it, and at which place they took it. */
  held: number | null = null;
  /** What was taken out of the middle leaves its place empty, and the shelf closes up. Below nought, from the left. */
  hole = 0;
  private speed = 0;
  private frame = 0;
  private last = 0;

  constructor(
    private readonly draw: (flip: Flip) => void,
    private readonly rested: () => void,
  ) {}

  /** To a place, with nothing in between. */
  jump(to: number) {
    this.pos = this.to = to;
    this.speed = 0;
    this.stop();
    this.draw(this);
    this.rested();
  }

  go(to: number) {
    this.to = to;
    if (prefersReducedMotion()) return this.jump(to);
    if (Math.abs(to - this.pos) > RUN) this.pos = to - Math.sign(to - this.pos) * RUN;
    this.run();
  }

  /** Files came or went on the left: everything stays where it is on the screen. */
  shift(by: number) {
    this.pos += by;
    this.to += by;
    if (this.held !== null) this.held += by;
    this.draw(this);
  }

  close(from: 1 | -1) {
    if (prefersReducedMotion()) return;
    this.hole = from;
    this.run();
  }

  take() {
    this.held = this.pos;
    this.speed = 0;
    this.stop();
  }

  /** Follows the hand, by so many places. Past either end it gives a little, and no more. */
  follow(by: number) {
    if (this.held === null) return;
    const to = this.held + by;
    const end = Math.max(0, Math.min(this.count - 1, to));
    this.pos = end + (to - end) * 0.28;
    this.draw(this);
  }

  let(speed: number): number {
    const from = Math.round(this.held ?? this.pos);
    this.held = null;
    this.to = landing(this.pos, speed, from, this.count);
    this.speed = speed;
    this.run();
    return this.to;
  }

  stop() {
    cancelAnimationFrame(this.frame);
    this.frame = 0;
  }

  /** One step of the pull. True while there is further to go. */
  step(dt: number): boolean {
    const t = Math.min(0.034, dt);
    this.speed += (PULL * PULL * (this.to - this.pos) - 2 * PULL * this.speed) * t;
    this.pos += this.speed * t;
    this.hole *= Math.exp(-t * 11);
    if (Math.abs(this.hole) < 0.004) this.hole = 0;
    if (Math.abs(this.to - this.pos) < 0.002 && Math.abs(this.speed) < 0.02) {
      this.pos = this.to;
      this.speed = 0;
    }
    return this.pos !== this.to || this.hole !== 0;
  }

  private run() {
    if (this.frame) return;
    this.last = performance.now();
    const tick = (now: number) => {
      this.frame = 0;
      const on = this.step((now - this.last) / 1000);
      this.last = now;
      this.draw(this);
      if (on) this.frame = requestAnimationFrame(tick);
      else this.rested();
    };
    this.frame = requestAnimationFrame(tick);
  }
}
