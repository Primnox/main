// Synthesises the showreel score: 120 BPM, 15 s, 48 kHz stereo WAV.
//   node tools/showreel-score.mjs            -> public/showreel/score.wav
//
// No samples, no dependencies — every kick, whoosh and blip is generated here
// and placed on the same frame grid as src/showreel (60 fps, 30 frames/beat).
// The frame numbers below mirror src/showreel/tokens.ts (CUT) and the scene
// files; if a scene is re-timed, move its cue here too.
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";

const SR = 48000;
const DUR = 15.0;
const N = Math.round(SR * DUR);
const FPS = 60;
const BEAT = 0.5;
const F = (frame) => frame / FPS;

const CUT = {
  boot: 0,
  logo: 90,
  scrub: 210,
  sandbox: 390,
  local: 540,
  verify: 690,
  outro: 780,
  end: 900,
};

// ── buses ────────────────────────────────────────────────────────────────
const bus = () => [new Float32Array(N), new Float32Array(N)];
const drums = bus(); // kick/snare/hats: not ducked
const tonal = bus(); // bass/pad/arp: ducked by the kick, filtered on "network off"
const sfx = bus();
const verb = bus(); // reverb send
const last = bus(); // the CRT power-off: sits on top of the fade-out

let seed = 0x5eed;
const rand = () => {
  seed |= 0;
  seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const noise = () => rand() * 2 - 1;

const put = (b, i, v, pan = 0, send = 0) => {
  if (i < 0 || i >= N) return;
  const a = ((pan + 1) * Math.PI) / 4;
  const l = Math.cos(a) * Math.SQRT2;
  const r = Math.sin(a) * Math.SQRT2;
  b[0][i] += v * l;
  b[1][i] += v * r;
  if (send) {
    verb[0][i] += v * l * send;
    verb[1][i] += v * r * send;
  }
};

const each = (t0, dur, fn) => {
  const i0 = Math.floor(t0 * SR);
  const n = Math.floor(dur * SR);
  for (let k = 0; k < n; k++) fn(k / SR, i0 + k, k);
};

/** Chamberlin state-variable filter. */
const svf = () => {
  let low = 0;
  let band = 0;
  return (x, fc, q = 0.7) => {
    const f = 2 * Math.sin((Math.PI * Math.min(fc, SR / 6.5)) / SR);
    const high = x - low - q * band;
    band += f * high;
    low += f * band;
    return { low, band, high };
  };
};
const onePoleLP = () => {
  let y = 0;
  return (x, fc) => {
    const a = 1 - Math.exp((-2 * Math.PI * fc) / SR);
    y += a * (x - y);
    return y;
  };
};
const onePoleHP = () => {
  const lp = onePoleLP();
  return (x, fc) => x - lp(x, fc);
};

const hz = (midi) => 440 * Math.pow(2, (midi - 69) / 12);

// ── instruments ──────────────────────────────────────────────────────────
const kickTimes = [];

function kick(t0, gain = 1, decay = 0.26, b = drums) {
  kickTimes.push(t0);
  let ph = 0;
  each(t0, decay * 3, (t, i, k) => {
    const f = 43 + 125 * Math.exp(-t / 0.026);
    ph += (2 * Math.PI * f) / SR;
    let v = Math.tanh(Math.sin(ph) * Math.exp(-t / decay) * 1.8);
    if (k < 0.004 * SR) v += noise() * 0.35 * (1 - k / (0.004 * SR));
    put(b, i, v * gain);
  });
}

function snare(t0, gain = 0.35) {
  const bp = svf();
  let ph = 0;
  each(t0, 0.35, (t, i) => {
    ph += (2 * Math.PI * 185) / SR;
    const body = Math.sin(ph) * Math.exp(-t / 0.045);
    const n = bp(noise(), 2100, 0.9).band * Math.exp(-t / 0.11);
    put(drums, i, (body * 0.6 + n * 1.4) * gain, 0, 0.25);
  });
}

function hat(t0, gain = 0.1, decay = 0.028, pan = 0.25) {
  const hp = onePoleHP();
  each(t0, decay * 6, (t, i) =>
    put(drums, i, hp(noise(), 7500) * Math.exp(-t / decay) * gain, pan),
  );
}

function bassNote(t0, dur, freq, gain = 0.3) {
  const lp = onePoleLP();
  const lp2 = onePoleLP();
  let ph = 0;
  let ph2 = 0;
  each(t0, dur + 0.05, (t, i) => {
    ph = (ph + freq / SR) % 1;
    ph2 += (2 * Math.PI * freq) / SR;
    const saw = ph * 2 - 1;
    const cutoff = 180 + 1400 * Math.exp(-t / 0.05);
    const v = lp2(lp(saw, cutoff), cutoff * 1.4) * 1.6 + Math.sin(ph2) * 0.7;
    const env =
      Math.min(1, t / 0.004) * (t > dur ? Math.exp(-(t - dur) / 0.012) : 1);
    put(tonal, i, v * env * gain);
  });
}

function pad(t0, dur, midis, gain = 0.08) {
  midis.forEach((m, j) => {
    [-0.09, 0.09].forEach((det, d) => {
      const lp = onePoleLP();
      const lp2 = onePoleLP();
      let ph = rand();
      const f = hz(m + det);
      const pan = (j - 1) * 0.35 + (d ? 0.2 : -0.2);
      each(t0, dur + 0.5, (t, i) => {
        ph = (ph + f / SR) % 1;
        const env =
          Math.min(1, t / 0.25) * (t > dur ? Math.exp(-(t - dur) / 0.18) : 1);
        put(tonal, i, lp2(lp(ph * 2 - 1, 900), 1400) * env * gain, pan, 0.35);
      });
    });
  });
}

function arp(t0, midi, gain = 0.06, pan = 0, decay = 0.07) {
  const lp = onePoleLP();
  let ph = 0;
  const f = hz(midi);
  each(t0, decay * 5, (t, i) => {
    ph = (ph + f / SR) % 1;
    const sq = ph < 0.5 ? 1 : -1;
    put(tonal, i, lp(sq, 3200) * Math.exp(-t / decay) * gain, pan, 0.2);
  });
}

function blip(
  t0,
  freq,
  gain = 0.14,
  decay = 0.05,
  pan = 0,
  send = 0.15,
  b = sfx,
) {
  let ph = 0;
  each(t0, decay * 6, (t, i) => {
    ph += (2 * Math.PI * freq) / SR;
    put(
      b,
      i,
      Math.sin(ph) * Math.exp(-t / decay) * Math.min(1, t / 0.001) * gain,
      pan,
      send,
    );
  });
}

function click(t0, gain = 0.07, pan = 0, b = sfx) {
  const hp = onePoleHP();
  each(t0, 0.006, (t, i) =>
    put(b, i, hp(noise(), 3000) * Math.exp(-t / 0.0012) * gain, pan),
  );
}

function whoosh(
  t0,
  dur,
  gain = 0.3,
  f0 = 300,
  f1 = 4500,
  pan0 = 0,
  pan1 = 0,
  q = 0.6,
) {
  const bp = svf();
  each(t0, dur, (t, i) => {
    const p = t / dur;
    const fc = f0 * Math.pow(f1 / f0, Math.sin(p * Math.PI * 0.5));
    const env = Math.pow(Math.sin(p * Math.PI), 1.6);
    put(
      sfx,
      i,
      bp(noise(), fc, q).band * env * gain,
      pan0 + (pan1 - pan0) * p,
      0.3,
    );
  });
}

function riser(t0, dur, gain = 0.3) {
  const bp = svf();
  let ph = 0;
  each(t0, dur, (t, i) => {
    const p = t / dur;
    const fc = 400 * Math.pow(18, p);
    ph += (2 * Math.PI * (180 * Math.pow(6, p))) / SR;
    const env = Math.pow(p, 2.2);
    put(
      sfx,
      i,
      (bp(noise(), fc, 0.5).band * 1.2 + Math.sin(ph) * 0.18) * env * gain,
      Math.sin(p * 9) * 0.3,
      0.2,
    );
  });
}

function impact(t0, gain = 1, tail = 1) {
  kick(t0, 1.15 * gain, 0.55 * tail, sfx);
  const lp = onePoleLP();
  let ph = 0;
  each(t0, 2.2 * tail, (t, i) => {
    ph += (2 * Math.PI * 43) / SR;
    const sub = Math.sin(ph) * Math.exp(-t / (0.8 * tail)) * 0.55;
    const n = lp(noise(), 1400) * Math.exp(-t / (0.22 * tail)) * 1.3;
    put(sfx, i, (sub + n) * gain, 0, 0.6);
  });
}

function stab(t0, midis, gain = 0.16) {
  midis.forEach((m, j) => {
    const lp = onePoleLP();
    let ph = 0;
    const f = hz(m);
    each(t0, 0.9, (t, i) => {
      ph = (ph + f / SR) % 1;
      const cutoff = 400 + 5000 * Math.exp(-t / 0.08);
      put(
        sfx,
        i,
        lp(ph * 2 - 1, cutoff) * Math.exp(-t / 0.28) * gain,
        (j - 1) * 0.5,
        0.5,
      );
    });
  });
}

function metal(t0, fc, gain = 0.22, pan = 0) {
  let ph = 0;
  let mph = 0;
  each(t0, 0.45, (t, i) => {
    mph += (2 * Math.PI * fc * 1.414) / SR;
    ph += (2 * Math.PI * fc) / SR;
    const idx = 5 * Math.exp(-t / 0.03);
    const v = Math.sin(ph + idx * Math.sin(mph)) * Math.exp(-t / 0.09);
    const tick = t < 0.003 ? noise() * 0.6 : 0;
    put(sfx, i, (v + tick) * gain, pan, 0.35);
  });
}

function sweep(t0, dur, f0, f1, gain = 0.15, pan = 0, shape = 1, b = sfx) {
  let ph = 0;
  each(t0, dur, (t, i) => {
    const p = t / dur;
    const f = f0 * Math.pow(f1 / f0, p);
    ph += (2 * Math.PI * f) / SR;
    const env = Math.pow(1 - p, shape) * Math.min(1, t / 0.003);
    put(b, i, Math.sin(ph) * env * gain, pan, 0.2);
  });
}

function glitch(t0, dur, gain = 0.22) {
  let hold = 0;
  let held = 0;
  let f = 300;
  let ph = 0;
  each(t0, dur, (t, i, k) => {
    if (hold-- <= 0) {
      hold = 20 + Math.floor(rand() * 400);
      held = noise();
      f = 120 + rand() * 2400;
    }
    ph += (2 * Math.PI * f) / SR;
    const sq = Math.sin(ph) > 0 ? 1 : -1;
    const gate = Math.floor(k / 1200) % 3 === 1 ? 0.2 : 1;
    put(sfx, i, (held * 0.6 + sq * 0.35) * gain * gate, rand() - 0.5);
  });
}

// ── arrangement ──────────────────────────────────────────────────────────
// Chords per 2-second bar from the ident onward: Am  F  C  G  Am  F  →  Am
const A1 = 33,
  F1 = 29,
  C2 = 36,
  G1 = 31;
const BARS = [
  { t: 1.5, root: A1, chord: [57, 60, 64] },
  { t: 3.5, root: F1, chord: [53, 57, 60] },
  { t: 5.5, root: C2, chord: [55, 60, 64] },
  { t: 7.5, root: G1, chord: [55, 59, 62] },
  { t: 9.5, root: A1, chord: [57, 60, 64] },
  { t: 11.5, root: F1, chord: [53, 57, 60] },
];
const MUSIC_END = F(CUT.outro); // 13.0 s

// BOOT ─────────────────────────────────────────────────────────────────────
blip(F(4), 55, 0.5, 0.18, 0, 0); // power-on thump
click(F(4), 0.3);
sweep(F(4), 1.3, 7800, 7600, 0.012); // CRT whine
sweep(F(8), 0.24, 140, 1900, 0.09); // the tear
[28, 36, 44, 52, 60].forEach((at, li) => {
  for (let k = 0; k < 6; k++) click(F(at + k), 0.05, -0.3 + rand() * 0.2);
  blip(F(at + 7), [1568, 1175, 1175, 1568, 784][li], 0.1, 0.04, 0.3);
});
blip(F(70), 1760, 0.1, 0.03);
blip(F(73), 2349, 0.1, 0.05);
riser(F(54), F(36), 0.28);
sweep(F(84), 0.1, 500, 3200, 0.1); // launch

// IDENT ───────────────────────────────────────────────────────────────────
impact(F(CUT.logo), 1.0, 1.0);
stab(F(CUT.logo), [45, 52, 57, 64]);
for (let i = 0; i < 7; i++)
  click(F(CUT.logo + i * 1.6 + 6), 0.06, (i - 3) * 0.12);
blip(F(CUT.logo + 12), 2637, 0.12, 0.05); // the dot lands
whoosh(F(CUT.logo + 94), 0.42, 0.34, 400, 6000, -0.6, 0.6); // slice exit

// SCRUB ───────────────────────────────────────────────────────────────────
whoosh(F(CUT.scrub - 4), 0.3, 0.16, 800, 3000);
for (let fr = 224; fr < 257; fr += 2) click(F(fr), 0.045, -0.2 + rand() * 0.4);
whoosh(F(264), F(34), 0.1, 900, 3500, -0.4, 0.4, 1.2); // scanner
[269.5, 276.3, 283.1, 289.9].forEach((fr, k) => {
  blip(F(fr), 220, 0.18, 0.05, 0, 0.1);
  blip(F(fr), 1320 + k * 180, 0.08, 0.03);
  click(F(fr), 0.12);
});
whoosh(F(302), 0.22, 0.2, 600, 5000, -0.3, 0.3);
blip(F(310), 1568, 0.1, 0.04, 0.2);
blip(F(313), 2093, 0.1, 0.06, 0.2);
for (let fr = 314; fr < 336; fr += 3) click(F(fr), 0.03, 0.4);
for (let fr = 326; fr < 348; fr += 3) click(F(fr), 0.025, -0.4);
whoosh(F(371), 0.36, 0.5, 250, 7000, 0.8, -0.8, 0.5); // whip pan

// SANDBOX ─────────────────────────────────────────────────────────────────
sweep(F(390), 0.33, 300, 900, 0.05);
for (let fr = 396; fr < 408; fr += 1.5) click(F(fr), 0.04, -0.3);
[0, 1, 2, 3, 4, 5].forEach((i) => {
  const at = 420 + i * 8;
  sweep(F(at), F(5), 2400, 600, 0.03, 0.4);
  metal(
    F(at + 5),
    [660, 740, 880, 587, 523, 494][i],
    0.2,
    [-0.5, -0.2, 0.3, 0.6, 0.2, -0.3][i],
  );
});
for (let fr = 474; fr < 490; fr += 1.5) click(F(fr), 0.035, -0.3);
whoosh(F(516), F(24), 0.26, 5000, 250, 0.2, 0, 0.6); // collapse
blip(F(CUT.local), 1320, 0.14, 0.03);

// ROUTE ───────────────────────────────────────────────────────────────────
for (let i = 0; i < 5; i++) click(F(544 + i * 3), 0.06, -0.6 + i * 0.3);
[560, 568, 576, 584, 592].forEach((fr, i) =>
  blip(F(fr), hz(76 + [0, 3, 7, 10, 12][i]), 0.1, 0.04, -0.6 + i * 0.3),
);
click(F(604), 0.35); // the switch
sweep(F(604), 0.4, 700, 70, 0.14, 0, 1.4); // cloud powers down
whoosh(F(612), F(18), 0.3, 3000, 400, 0.6, -0.6); // recalled to local
kick(F(628), 0.5, 0.12, sfx);
blip(F(628), 1760, 0.1, 0.05, -0.6);
for (let fr = 632; fr < 682; fr += 2.4) click(F(fr), 0.028, 0.1);
glitch(F(682), F(9), 0.22);

// VERIFY ──────────────────────────────────────────────────────────────────
for (let k = 0; k < 28; k++)
  blip(
    F(698 + k * 2),
    hz(72 + (k % 7) * 2 + Math.floor(k / 7) * 2),
    0.045,
    0.025,
    ((k % 4) - 1.5) * 0.3,
    0.05,
  );
[726, 733.5, 741, 748.5].forEach((fr, i) =>
  blip(F(fr), hz(81 + [0, 3, 7, 12][i]), 0.1, 0.06, 0, 0.2),
);
riser(F(752), F(28), 0.32);

// END ─────────────────────────────────────────────────────────────────────
impact(F(CUT.outro), 1.15, 1.25);
stab(F(CUT.outro), [45, 52, 57, 60, 64], 0.13);
pad(F(CUT.outro), 1.6, [57, 60, 64, 69], 0.07);
blip(F(792), 2637, 0.1, 0.05);
whoosh(F(794), 0.4, 0.2, 500, 4500, -0.4, 0.5);
for (let fr = 810; fr < 830; fr += 2) click(F(fr), 0.028, 0);
[824, 831.5, 839, 846.5].forEach((fr, i) =>
  blip(F(fr), hz([81, 84, 88, 93][i]), 0.09, 0.07, (i - 1.5) * 0.3, 0.3),
);
sweep(F(878), F(14), 2600, 45, 0.3, 0, 0.7, last); // CRT off
click(F(892), 0.3, 0, last);
blip(F(892), 1320, 0.08, 0.02, 0, 0, last);

// MUSIC BED 01.50 → 13.00 ─────────────────────────────────────────────────
for (let t = CUT.logo / FPS + BEAT; t < MUSIC_END - 0.01; t += BEAT)
  kick(t, 0.7, 0.2);
for (let t = 3.5; t < MUSIC_END - 0.01; t += 1.0) snare(t + BEAT, 0.3);
for (let t = 3.5; t < MUSIC_END - 0.01; t += BEAT / 2) {
  const off = Math.abs(((t - 3.5) / BEAT) % 1) > 0.01;
  if (t < 9.0 && !off) continue;
  hat(t, off ? 0.1 : 0.05, off ? 0.035 : 0.02, off ? 0.3 : -0.3);
}
for (let t = 11.5; t < MUSIC_END - 0.01; t += BEAT / 4)
  hat(t + BEAT / 8, 0.05, 0.018, 0.5); // verify: 32nds

BARS.forEach((bar, b) => {
  const end = b + 1 < BARS.length ? BARS[b + 1].t : MUSIC_END;
  pad(bar.t, end - bar.t - 0.05, bar.chord, 0.06);
  for (let t = bar.t; t < end - 0.01; t += BEAT / 2) {
    const up = Math.round((t - bar.t) / (BEAT / 2)) % 2 === 1;
    bassNote(t, BEAT / 2 - 0.04, hz(bar.root + (up ? 12 : 0)), 0.42);
  }
  if (bar.t >= 5.5) {
    const notes = [...bar.chord, bar.chord[0] + 12];
    let k = 0;
    for (let t = bar.t; t < end - 0.01; t += BEAT / 4, k++) {
      const n = notes[k % notes.length] + (bar.t >= 11.5 ? 12 : 0);
      arp(t, n + 12, 0.065, k % 2 ? 0.45 : -0.45);
    }
  }
});

// ── mix ──────────────────────────────────────────────────────────────────
// Sidechain: tonal bus ducks under every kick.
const duck = new Float32Array(N).fill(1);
kickTimes.forEach((t0) => {
  each(t0, 0.3, (t, i) => {
    if (i < N) duck[i] = Math.min(duck[i], 1 - 0.65 * Math.exp(-t / 0.08));
  });
});

// "Network off" (f604 → f628): the tonal bus loses its top end, then returns
// when the local model takes over.
const cutoffAt = (t) => {
  const a = F(604);
  const b = F(608);
  const c = F(622);
  const d = F(630);
  if (t < a || t > d) return 16000;
  if (t < b) return 16000 * Math.pow(320 / 16000, (t - a) / (b - a));
  if (t < c) return 320;
  return 320 * Math.pow(16000 / 320, (t - c) / (d - c));
};
for (let ch = 0; ch < 2; ch++) {
  const lp1 = onePoleLP();
  const lp2 = onePoleLP();
  for (let i = 0; i < N; i++) {
    const fc = cutoffAt(i / SR);
    const x = tonal[ch][i] * duck[i];
    tonal[ch][i] = fc >= 16000 ? x : lp2(lp1(x, fc), fc);
  }
}

// Schroeder reverb on the send bus.
const reverb = (input, offset) => {
  const out = new Float32Array(N);
  const combs = [1557, 1617, 1491, 1422].map(
    (d) => Math.round((d * SR) / 44100) + offset,
  );
  combs.forEach((d) => {
    const buf = new Float32Array(d);
    let idx = 0;
    let damp = 0;
    for (let i = 0; i < N; i++) {
      const y = buf[idx];
      damp = y * 0.6 + damp * 0.4;
      buf[idx] = input[i] + damp * 0.82;
      idx = (idx + 1) % d;
      out[i] += y * 0.25;
    }
  });
  [225, 556].forEach((d0) => {
    const d = Math.round((d0 * SR) / 44100);
    const buf = new Float32Array(d);
    let idx = 0;
    for (let i = 0; i < N; i++) {
      const b = buf[idx];
      const y = -out[i] + b;
      buf[idx] = out[i] + b * 0.5;
      out[i] = y;
      idx = (idx + 1) % d;
    }
  });
  return out;
};
const wet = [reverb(verb[0], 0), reverb(verb[1], 23)];
if (process.env.SCORE_STATS) {
  const stat = (name, b) => {
    let p = 0;
    let e = 0;
    const i0 = Math.floor(2 * SR);
    const i1 = Math.floor(13 * SR);
    for (let i = i0; i < i1; i++) {
      p = Math.max(p, Math.abs(b[0][i]));
      e += b[0][i] * b[0][i];
    }
    console.log(
      `${name.padEnd(6)} peak ${p.toFixed(2)}  rms ${Math.sqrt(e / (i1 - i0)).toFixed(3)}`,
    );
  };
  stat("drums", drums);
  stat("tonal", tonal);
  stat("sfx", sfx);
  stat(
    "wet",
    wet.map((w) => w),
  );
}

const MIX = 0.5; // headroom into the soft clipper: only the impacts saturate
const master = [new Float32Array(N), new Float32Array(N)];
let peak = 0;
let pre = 0;
let hot = 0;
for (let ch = 0; ch < 2; ch++) {
  for (let i = 0; i < N; i++) {
    const t = i / SR;
    // Everything but the power-off sinks under it, and the last frames are silent.
    const tailGain = t < 14.5 ? 1 : Math.max(0.12, 1 - (t - 14.5) / 0.25);
    const x =
      ((drums[ch][i] * 0.9 + tonal[ch][i] + sfx[ch][i] + wet[ch][i] * 0.28) *
        tailGain +
        last[ch][i]) *
      MIX;
    pre = Math.max(pre, Math.abs(x));
    if (Math.abs(x) > 0.8) hot++;
    const y = Math.tanh(x * 1.2);
    master[ch][i] = y;
    peak = Math.max(peak, Math.abs(y));
  }
}
const norm = 0.89 / peak;
// 5 ms fade at both ends.
const fade = Math.round(0.005 * SR);

const data = Buffer.alloc(N * 4);
for (let i = 0; i < N; i++) {
  const g = Math.min(1, i / fade, (N - 1 - i) / fade);
  for (let ch = 0; ch < 2; ch++) {
    const s = Math.max(-1, Math.min(1, master[ch][i] * norm * g));
    data.writeInt16LE(Math.round(s * 32767), i * 4 + ch * 2);
  }
}
const header = Buffer.alloc(44);
header.write("RIFF", 0);
header.writeUInt32LE(36 + data.length, 4);
header.write("WAVE", 8);
header.write("fmt ", 12);
header.writeUInt32LE(16, 16);
header.writeUInt16LE(1, 20); // PCM
header.writeUInt16LE(2, 22); // stereo
header.writeUInt32LE(SR, 24);
header.writeUInt32LE(SR * 4, 28);
header.writeUInt16LE(4, 32);
header.writeUInt16LE(16, 34);
header.write("data", 36);
header.writeUInt32LE(data.length, 40);

const out = resolve(import.meta.dirname, "../public/showreel/score.wav");
mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, Buffer.concat([header, data]));
console.log(
  `✓ ${out}  (${DUR}s, ${SR} Hz, pre-clip peak ${pre.toFixed(2)}, ${((hot / (2 * N)) * 100).toFixed(2)}% hot samples)`,
);
