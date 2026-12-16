import type { Mood } from './dropMood';

/* The drop's soft body: a ring of points round a middle, each held to where it should be and
 * to its neighbours. It can be bulged, dented, pulled out, broken and put back together.
 * Each mood is a handful of numbers it eases to. No drawing here (Drop.tsx), so it can be
 * tested by the numbers.
 *
 * Everything is pulled home hard enough to get there and damped enough to stop there: it gives,
 * and comes back, and never swings past (DESIGN.md: nothing overshoots). */
export const REST = 35;
/** Pulled out this far from its middle, a piece comes off. */
export const SNAP = 104;
const LEAD = 132;
const N = 48;
const STIFF = 190;
const DAMP = 2 * Math.sqrt(STIFF);
const TAU = Math.PI * 2;

export type Bead = { x: number; y: number; r: number; vx: number; vy: number; age: number; hold: number; leaving?: boolean };

/* size, how much it wobbles, how quickly, a wave rolling round it, how square, how flat, where
   it leans (down is +), small drops circling it, how far out, how fast, how far one travels. */
type Look = { size: number; wob: number; quick: number; roll: number; square: number; flat: number; lean: number; moons: number; far: number; turn: number; reach: number };
const CALM: Look = { size: 1, wob: 1, quick: 1, roll: 0, square: 0, flat: 0, lean: 0, moons: 1, far: 50, turn: 0.55, reach: 0 };
const LOOKS: Record<Mood, Partial<Look>> = {
  home: {},
  idle: { size: 0.95, moons: 0 },
  night: { size: 0.92, quick: 0.45, flat: 0.16, lean: 5, moons: 0 },
  listening: { size: 1.04, quick: 1.5, lean: 9, moons: 0 },
  waiting: { size: 0.84, quick: 0.6, moons: 1, far: 46, turn: 0.9 },
  gathering: { size: 0.9, quick: 1.4, moons: 0 },
  thinking: { size: 0.88, wob: 2.1, quick: 3.4, moons: 2, far: 52, turn: 2.6 },
  writing: { size: 0.96, quick: 1.6, roll: 1, moons: 0 },
  tools: { size: 0.74, quick: 1.8, moons: 3, far: 52, turn: 3.1 },
  web: { size: 0.9, quick: 1.4, moons: 1, far: 40, turn: 1.1, reach: 56 },
  sandbox: { size: 0.92, wob: 0.4, square: 1, moons: 1, far: 56, turn: 2 },
  needs: { size: 1.1, quick: 0.8, moons: 0 },
  done: { size: 1, moons: 0 },
  error: { size: 0.92, quick: 1.6, moons: 0 },
  stopped: { size: 0.88, wob: 0.5, quick: 0.4, flat: 0.3, lean: 8, moons: 0 },
  forget: { size: 0.9, moons: 0 },
  bored: { size: 0.95, flat: 0.08, lean: 4, moons: 3, far: 56, turn: 1.5 },
  birth: { moons: 0 },
  proud: { size: 1.1, wob: 1.3, moons: 3, far: 58, turn: 1 },
};
const KEYS = Object.keys(CALM) as (keyof Look)[];
type Pt = { x: number; y: number };

const wrap = (a: number) => a - TAU * Math.round(a / TAU);
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));

export class DropBody {
  /** How far each point is from the middle. */
  r = new Float64Array(N).fill(REST);
  private v = new Float64Array(N);
  private t = 0;
  /** The middle, which leans. */
  at: Pt = { x: 0, y: 0 };
  beads: Bead[] = [];
  /** Where the pointer is, from the drop's own resting middle; null when away. */
  pointer: Pt | null = null;
  held = false;
  /** Holding the piece that came off. */
  carried: Bead | null = null;
  /** Less of it while pieces are out. */
  private mass = 1;
  private waves: { a: number; t: number }[] = [];
  /** 0 to 1: pressed or just touched, for the glow. */
  heat = 0;
  /** 0 to 1: how fast words are arriving, for the wave while writing. */
  rate = 0.2;
  mood: Mood = 'home';
  private look: Look = { ...CALM };
  /** The small drops circling it. */
  moons = [0, 1, 2].map(() => ({ x: 0, y: 0, r: 0 }));
  private orbit = 0;
  private shake = 0;
  private beat = 0;
  private taps = 0;

  feel(m: Mood, random: () => number = Math.random) {
    if (m === this.mood) return;
    this.mood = m;
    this.beat = 0;
    this.taps = 0;
    if (m === 'birth') {
      this.r.fill(1);
      this.v.fill(0);
      this.look.size = 0.02;
    }
    if (m === 'error') this.shake = 1;
    if (m === 'done' || m === 'proud') this.ring();
    if (m === 'forget') this.beads.push({ x: 18, y: -18, r: 10, vx: 60 + random() * 30, vy: -95, age: 0, hold: 0, leaving: true });
  }
  /** One ring from the top, all the way round. */
  private ring() {
    this.ripple({ x: this.at.x, y: this.at.y - REST });
  }
  /** What a mood does over and over. */
  private act(dt: number) {
    this.beat -= dt;
    if (this.beat > 0) return;
    this.beat = 1;
    if (this.mood === 'gathering') {
      const a = Math.random() * TAU;
      this.beat = 0.3;
      if (this.beads.length < 7) this.beads.push({ x: Math.cos(a) * 92, y: Math.sin(a) * 92, r: 5.4 + Math.random() * 2, vx: 0, vy: 0, age: 0, hold: 0 });
    } else if (this.mood === 'needs') {
      // Two taps, then it waits.
      this.ring();
      this.beat = this.taps++ % 2 ? 2.6 : 0.34;
    }
  }

  angle = (i: number) => (i / N) * TAU;

  press(p: Pt) {
    this.pointer = p;
    this.held = true;
  }
  move(p: Pt | null) {
    this.pointer = p;
  }
  /** Let go: what was pulled off floats home. */
  release() {
    this.held = false;
    if (this.carried) this.carried.hold = 0.12;
    this.carried = null;
  }
  /** A ring runs round it from where it was touched. */
  ripple(p: Pt) {
    this.waves.push({ a: Math.atan2(p.y - this.at.y, p.x - this.at.x), t: 0 });
    if (this.waves.length > 4) this.waves.shift();
    this.heat = 1;
  }
  /** Into pieces, which gather again. */
  burst(random: () => number = Math.random) {
    const n = 9;
    for (let i = 0; i < n; i++) {
      const a = (i / n) * TAU + random() * 0.5;
      const s = 230 + random() * 130;
      this.beads.push({ x: this.at.x + Math.cos(a) * 20, y: this.at.y + Math.sin(a) * 20, r: 7 + random() * 6, vx: Math.cos(a) * s, vy: Math.sin(a) * s, age: 0, hold: 0.45 + random() * 0.35 });
    }
    this.heat = 1;
  }
  /** A small drop rises from below, where the typing is, and is drunk. */
  sip(random: () => number = Math.random) {
    if (this.beads.length > 8) return;
    this.beads.push({ x: (random() - 0.5) * 54, y: 64 + random() * 8, r: 5 + random() * 2, vx: 0, vy: -30, age: 0, hold: 0 });
  }

  step(dt: number) {
    this.act(dt);
    const to = { ...CALM, ...LOOKS[this.mood] };
    const settle = 1 - Math.exp(-dt * (this.mood === 'birth' ? 2.6 : 4.5));
    for (const k of KEYS) this.look[k] += (to[k] - this.look[k]) * settle;
    const L = this.look;
    this.t += dt * L.quick;
    this.orbit += dt * L.turn;
    this.shake *= Math.exp(-dt * 3.2);
    this.heat *= Math.exp(-dt * 3);
    const p = this.pointer;
    const far = p ? Math.hypot(p.x, p.y) : 0;

    // The middle leans towards the pointer, and follows a little when pulled.
    const pull = p && far ? (this.held && !this.carried ? 0.16 * Math.min(far, SNAP) : 9 * (1 - Math.exp(-far / 260))) : 0;
    const ease = 1 - Math.exp(-dt * 9);
    this.at.x += ((p && far ? (p.x / far) * pull : 0) + this.shake * 13 * Math.sin(this.shake * 26) - this.at.x) * Math.min(1, ease + this.shake * 0.4);
    this.at.y += ((p && far ? (p.y / far) * pull : 0) + L.lean - this.at.y) * ease;

    const dx = p ? p.x - this.at.x : 0;
    const dy = p ? p.y - this.at.y : 0;
    const d = Math.hypot(dx, dy);
    const pa = Math.atan2(dy, dx);

    if (this.held && !this.carried && d > SNAP && p) {
      this.carried = { x: (p.x / far) * SNAP, y: (p.y / far) * SNAP, r: 12, vx: 0, vy: 0, age: 0, hold: 0 };
      this.beads.push(this.carried);
      this.heat = 1;
    }

    const out = this.beads.reduce((s, b) => s + b.r * b.r, 0) / (REST * REST);
    this.mass += (Math.sqrt(Math.max(0.35, 1 - out * 0.8)) - this.mass) * (1 - Math.exp(-dt * 10));

    const want = new Float64Array(N);
    for (let i = 0; i < N; i++) {
      const a = this.angle(i);
      // Breathing, never the same twice.
      let w = REST * this.mass * L.size * (1 + L.wob * (0.035 * Math.sin(a * 2 + this.t * 0.9) + 0.028 * Math.sin(a * 3 - this.t * 1.25) + 0.015 * Math.sin(this.t * 1.4)));
      w *= 1 + L.roll * (0.03 + 0.1 * this.rate) * Math.sin(a * 4 - this.t * 4.2);
      w *= 1 - 0.1 * L.square * Math.cos(a * 4) - L.flat * Math.sin(a) ** 2 + 0.5 * L.flat * Math.cos(a) ** 2;
      if (p && !this.carried) {
        const off = wrap(a - pa);
        if (this.held) {
          if (d > REST) {
            // Pulled: a neck that thins as it gets longer.
            const reach = Math.min(d, SNAP) - w;
            const wide = 0.62 - 0.42 * clamp((d - REST) / (SNAP - REST), 0, 1);
            w += reach * Math.exp(-(off * off) / (2 * wide * wide)) - 4 * clamp((d - REST) / 60, 0, 1);
          } else {
            // Pressed: it gives there and swells all round.
            w += -15 * Math.exp(-(off * off) / 0.5) * clamp(d / 14, 0.25, 1) + 3.2;
          }
        } else {
          const near = clamp(1 - (d - REST) / 62, 0, 1);
          if (d > REST * 0.7) w += 13 * near * near * Math.exp(-(off * off) / 0.22);
        }
      }
      for (const wave of this.waves) {
        const off = Math.abs(wrap(a - wave.a)) - wave.t * 5.5;
        w += -7 * Math.exp(-wave.t * 2.2) * Math.exp(-(off * off) / 0.09);
      }
      // Drops about to join are met half way.
      for (const b of this.beads) {
        if (b === this.carried) continue;
        const bx = b.x - this.at.x;
        const by = b.y - this.at.y;
        const bd = Math.hypot(bx, by);
        const close = clamp(1 - (bd - REST) / 26, 0, 1);
        if (close && b.hold <= 0 && !b.leaving) {
          const off = wrap(a - Math.atan2(by, bx));
          w += Math.min(8, b.r) * 0.8 * close * Math.exp(-(off * off) / 0.12);
        }
      }
      want[i] = w;
    }
    // In small steps: one long frame must not throw it across the room.
    const steps = Math.max(1, Math.ceil(dt / 0.008));
    const h = dt / steps;
    for (let s = 0; s < steps; s++) {
      for (let i = 0; i < N; i++) {
        const mates = (this.r[(i + 1) % N] + this.r[(i + N - 1) % N]) / 2 - this.r[i];
        this.v[i] += (STIFF * (want[i] - this.r[i]) + 120 * mates - DAMP * this.v[i]) * h;
        this.r[i] = clamp(this.r[i] + this.v[i] * h, 1, SNAP + 8);
      }
    }
    for (const w of this.waves) w.t += dt;
    this.waves = this.waves.filter((w) => w.t < 1.1);

    for (const b of this.beads) {
      b.age += dt;
      if (b === this.carried) {
        if (p) {
          // On a lead: past the room it is drawn in, it would be cut off.
          const lead = Math.min(1, LEAD / Math.max(1, far));
          b.x += (p.x * lead - b.x) * (1 - Math.exp(-dt * 22));
          b.y += (p.y * lead - b.y) * (1 - Math.exp(-dt * 22));
        }
        continue;
      }
      if (b.leaving) {
        b.r *= Math.exp(-dt * 1.5);
        b.vx *= Math.exp(-dt * 0.8);
        b.vy *= Math.exp(-dt * 0.8);
      } else if (b.hold > 0) {
        b.hold -= dt;
        const slow = Math.exp(-dt * 4.2);
        b.vx *= slow;
        b.vy *= slow;
      } else {
        // Home, faster as it gets nearer, with no swinging round it.
        const bx = this.at.x - b.x;
        const by = this.at.y - b.y;
        const bd = Math.hypot(bx, by) || 1;
        const speed = 70 + 2200 / Math.max(14, bd) + b.age * 60;
        const turn = 1 - Math.exp(-dt * 8);
        b.vx += ((bx / bd) * speed - b.vx) * turn;
        b.vy += ((by / bd) * speed - b.vy) * turn;
      }
      b.x += b.vx * dt;
      b.y += b.vy * dt;
    }
    this.moons.forEach((m, i) => {
      const a = this.orbit + (i / 3) * TAU;
      const out = L.far + L.reach * Math.max(0, Math.sin(this.orbit * 0.9)) ** 2;
      // One tilted ring, evenly spaced: on rings of their own two of them kept meeting.
      const tilt = -0.5;
      const ox = Math.cos(a) * out;
      const oy = Math.sin(a) * out * 0.78;
      m.x = this.at.x + ox * Math.cos(tilt) - oy * Math.sin(tilt);
      m.y = this.at.y + ox * Math.sin(tilt) + oy * Math.cos(tilt);
      const r = L.moons > i + 0.5 ? 7.4 - i * 0.8 : 0;
      m.r += (r - m.r) * (1 - Math.exp(-dt * 6));
    });
    this.beads = this.beads.filter((b) => {
      if (b.leaving) return b.r > 0.6;
      const home = b !== this.carried && b.hold <= 0 && Math.hypot(b.x - this.at.x, b.y - this.at.y) < REST * 0.72;
      if (home && b.r > 7.5) this.waves.push({ a: Math.atan2(b.y - this.at.y, b.x - this.at.x), t: 0.12 });
      return !home && b.age < 12;
    });
  }

  /** Nothing is happening to it: it can be drawn half as often. */
  get calm() {
    return !this.held && !this.beads.length && this.heat < 0.05 && this.shake < 0.02 && ['home', 'idle', 'night', 'stopped'].includes(this.mood);
  }

  /** Whether a point is on it. */
  has(p: Pt): boolean {
    const x = p.x - this.at.x;
    const y = p.y - this.at.y;
    const i = Math.round(((Math.atan2(y, x) + TAU) % TAU) / (TAU / N)) % N;
    return Math.hypot(x, y) <= this.r[i] + 6;
  }

  /** Its outline as a smooth closed SVG path. */
  path(): string {
    const x = (i: number) => this.at.x + Math.cos(this.angle(i)) * this.r[i % N];
    const y = (i: number) => this.at.y + Math.sin(this.angle(i)) * this.r[i % N];
    const f = (n: number) => n.toFixed(1);
    let d = `M${f((x(0) + x(N - 1)) / 2)} ${f((y(0) + y(N - 1)) / 2)}`;
    for (let i = 0; i < N; i++) d += `Q${f(x(i))} ${f(y(i))} ${f((x(i) + x((i + 1) % N)) / 2)} ${f((y(i) + y((i + 1) % N)) / 2)}`;
    return `${d}Z`;
  }
}

/** Five taps in under two seconds. */
export function tappedOut(times: number[], now: number): boolean {
  while (times.length && now - times[0] > 1800) times.shift();
  times.push(now);
  return times.length >= 5;
}
