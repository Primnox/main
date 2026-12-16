// @ts-nocheck -- see strip.ts
/* What the strip does in each mood. The movements are the sketch's (labs/memory-strip);
 * which one plays is decided from real facts in faceMood.ts. `name` and `about` are read by
 * people, in the full-screen face. */

export const MOOD_INFO = {
  home: { name: 'At home', about: 'Half open and breathing, slowly turning itself inside out.' },
  rest: { name: 'Resting', about: 'Folded into one thread of light.' },
  idle: { name: 'Standing by', about: 'A little open, waiting for what you say next.' },
  night: { name: 'Sleepy', about: 'Late at night it dims and slows down.' },
  listening: { name: 'Listening', about: 'It leans in while you type.' },
  waiting: { name: 'Waiting its turn', about: 'Another reply is going first.' },
  gathering: { name: 'Remembering', about: 'It unfolds and weaves through what it knows.' },
  found: { name: 'Found it', about: 'It locks on to the memory it was after.' },
  thinking: { name: 'Thinking', about: 'Pulses run fast and the twist drifts round.' },
  writing: { name: 'Writing', about: 'It ripples as fast as the words arrive.' },
  tools: { name: 'Using tools', about: 'The strands braid around each other.' },
  web: { name: 'Searching the web', about: 'A strand reaches out and comes back.' },
  sandbox: { name: 'Running code', about: 'Code runs in its own glass box.' },
  needs: { name: 'Needs you', about: 'It turns to face you, taps twice and waits.' },
  done: { name: 'Done', about: 'It snaps shut with one ring of light.' },
  error: { name: 'Lost the thread', about: 'It glitches, then steadies.' },
  stopped: { name: 'Stopped', about: 'The strands go slack, then settle.' },
  incognito: { name: 'Incognito', about: 'A dotted outline: it is not remembering.' },
  local: { name: 'On this device', about: 'The loop around it is closed. Nothing leaves.' },
  cloud: { name: 'Asking a cloud model', about: 'A strand leaves through a gate.' },
  backup: { name: 'Backing up', about: 'A scrambled copy drifts away.' },
  saved: { name: 'Remembered', about: 'A small glint, and nothing more.' },
  forget: { name: 'Forgetting', about: 'A strand is cut and breaks into light.' },
  update: { name: 'Changing its mind', about: 'A cell flips over when a newer fact replaces an old one.' },
  topics: { name: 'By topic', about: 'Each strand takes its own colour.' },
  unsure: { name: 'Not sure', about: 'Shaky strands fray and flicker.' },
  time: { name: 'Time machine', about: 'Drag around the loop to travel back.' },
  ideas: { name: 'Brainstorming', about: 'Ideas sit on the loop like beads.' },
  week: { name: 'Your week', about: 'The twist is now; plans are still unwoven.' },
  loose: { name: 'Loose ends', about: 'Open tasks hang off the edge until they are tied.' },
  busy: { name: 'Working in the background', about: 'Small loops orbit, then merge back.' },
  curious: { name: 'Curious', about: 'One strand reaches for your pointer.' },
  cheeky: { name: 'Cheeky', about: 'You poked it too many times.' },
  laughing: { name: 'Laughing', about: 'A quick double pulse.' },
  serious: { name: 'Serious', about: 'It goes still and looks straight at you.' },
  proud: { name: 'Proud', about: 'Warm and bright, for something finished.' },
  confused: { name: 'Confused', about: 'It loops back on itself.' },
  bored: { name: 'Bored', about: 'Left alone, it ties and unties a knot.' },
  birth: { name: 'Waking up', about: 'It spins itself out of a point of light.' },
  growing: { name: 'Growing up', about: 'It gains strands as time goes by.' },
  inverted: { name: 'Inverted', about: 'The whole strip turns over.' },
  anniversary: { name: 'Anniversary', about: 'One small gold knot.' },
};

export function addMoods({ S, P, C, LANES, NOW, TAU, go, put, later, pose, flashPlane, flashAt, debrisAt, sfx, stripPoint, uBack, easeBack, easeOut, V }) {
  /* Runs `fn`, which says when it wants to be run again. */
  const loop = (delay, fn) => later(delay, function again() { later(fn(), again); });
  const M = {};

  M.home = { pose: { e: 0.62, r: 1.12, yaw: 0.14, grow: 0.8 }, turn: 0.16,
    enter() { loop(3, () => { S.glints.push({ u: Math.random() * TAU, t: 0 }); go('e', 0.5 + Math.random() * 0.22, 3.2); return 3.4; }); } };
  M.rest = { pose: {} };
  M.idle = { pose: { e: 0.5, r: 1.12, yaw: 0.07, speed: 0.6 }, turn: 0.08 };
  M.night = { pose: { e: 0.4, r: 1.12, dim: 1, alpha: 0.85, yaw: 0.04, speed: 0.4, grow: 0.8 }, turn: 0.05,
    enter() { loop(1, () => { go('e', P.e > 0.36 ? 0.3 : 0.42, 3.6); return 3.8; }); } };
  M.listening = { pose: { e: 0.7, r: 1.12, yaw: 0.07, speed: 1.7, lean: 0.4, grow: 0.8 }, turn: 0.1 };
  M.waiting = { pose: { e: 0.12, r: 1.12, dim: 0.6, speed: 0.5, yaw: 0.06 } };
  M.gathering = { pose: { e: 1, search: 1, yaw: 0.12 },
    enter() { sfx('unfold'); put('r', 0); const sweep = () => { put('r', 0); go('r', 1.12, 1.5); later(2.6, () => go('r', 0, 0.7)); return 3.4; }; later(0.2, () => loop(0, sweep)); } };
  M.found = { pose: { e: 1, r: 1.12, yaw: 0.05 }, enter() { later(0.25, () => { go('lock', 1, 0.6, easeBack); sfx('lock'); }); } };
  M.thinking = { pose: { e: 0.42, r: 1.12, speed: 2.4, yaw: 0.18 }, turn: 0.35 };
  M.writing = { pose: { e: 0.48, r: 1.12, ripple: 0.4, yaw: 0.16 }, turn: 0.12,
    enter() { S.burst = 0.3; },
    tick(dt, age) { if (age < 0.9) return; S.burst += (S.rate - S.burst) * Math.min(1, dt * 8); put('speed', 0.5 + 3 * S.burst); put('ripple', 0.15 + 0.95 * S.burst); } };
  M.tools = { pose: { e: 0.55, r: 1.12, braid: 1, speed: 1.6, yaw: 0.1 } };
  M.web = { pose: { e: 0.45, r: 1.12, yaw: 0.08 }, enter() { S.ovT.web = 1; S.webT = 0; } };
  M.sandbox = { pose: { e: 0.45, r: 1.12, cube: 1, yaw: 0.08 }, enter() { S.ovT.sandbox = 1; } };
  M.needs = { pose: { e: 0.4, r: 1.12, face: 1, speed: 0.35, yaw: 0.02 },
    enter() { loop(0.8, () => { S.poke = 1; sfx('pop'); later(0.22, () => { S.poke = 1; }); return 2.8; }); } };
  M.done = { pose: { e: 0.6, r: 1.12, yaw: 0.1 },
    enter() { later(0.15, () => { go('e', 0, 0.5, easeBack); later(0.35, () => { flashPlane(); sfx('lock'); }); }); } };
  M.error = { pose: { e: 0.5, r: 1.12, yaw: 0.1 }, enter() { put('glitch', 1); go('glitch', 0, 1.6, easeOut); sfx('glitch'); } };
  M.stopped = { pose: { e: 0.5, r: 1.12, yaw: 0.1 },
    enter() { go('fray', 1, 0.4); go('alpha', 0.55, 0.6); go('speed', 0, 0.5); later(1.4, () => pose({ e: 0 })); } };

  M.incognito = { pose: { e: 0.5, r: 1.12, ghost: 1, alpha: 0.9, yaw: 0.08 } };
  M.local = { pose: { e: 0.4, r: 1.12, boundary: 1, local: 1, yaw: 0.06 } };
  M.cloud = { pose: { e: 0.4, r: 1.12, boundary: 1, yaw: 0.06 }, enter() { S.ovT.cloud = 1; } };
  M.backup = { pose: { e: 0.35, r: 1.12, boundary: 0.5, yaw: 0.06 }, enter() { S.ovT.copy = 1; S.copyT = 0; } };

  M.saved = { pose: { e: 0.3, r: 1.12 }, enter() { loop(0.4, () => { S.glints.push({ u: Math.random() * TAU, t: 0 }); sfx('glint'); return 1.4 + Math.random() * 1.8; }); } };
  M.forget = { pose: { e: 1, r: 1.12, yaw: 0.05 },
    enter() { loop(0.5, () => { S.cutU = uBack(0.15 + Math.random() * 0.6); put('cut', 0); later(0.4, () => { go('cut', 1, 0.25); debrisAt(S.cutU); sfx('cut'); }); later(3.2, () => go('cut', 0, 1)); return 5.2; }); } };
  M.update = { pose: { e: 1, r: 1.12, yaw: 0.05 },
    enter() { loop(0.4, () => { put('flip', 0); S.flipU = uBack(0.15 + Math.random() * 0.6); go('flipShow', 1, 0.3); later(0.4, () => { go('flip', 1, 1.2); sfx('flip'); }); later(3.4, () => go('flipShow', 0, 0.6)); return 4.6; }); } };
  M.topics = { pose: { e: 1, r: 1.12, topic: 1, yaw: 0.06 } };
  M.unsure = { pose: { e: 1, r: 1.12, fray: 1, yaw: 0.05 } };
  M.time = { pose: { e: 1, r: 1.12, lock: 1, yaw: 0 },
    enter() { S.at = S.tmGoal; S.ovT.cal = 1; }, tick(dt) { S.cal = S.marks ?? []; S.at += (S.tmGoal - S.at) * Math.min(1, dt * 9); S.target.set(uBack(S.at), LANES[2]); } };

  M.ideas = { pose: { e: 1, r: 1.12, yaw: 0.035 },
    enter() {
      S.beads = [0, 1, 2, 3, 4, 5].map((i) => ({ d: 0.06 + i * 0.15, v: i % 2 ? 0.55 : -0.55, a: 0, col: C.hi, pulled: 0 }));
      S.ovT.beads = 1;
      later(2.5, () => { S.knots = [[1, 2], [1, 0], [2, 0]]; [0, 1, 2].forEach((i) => { S.beads[i].col = C.peach; }); S.target.set(uBack(S.beads[1].d), S.beads[1].v); go('lock', 1, 0.6, easeBack); });
    } };
  M.week = { pose: { e: 1, r: 1.12, future: 1, yaw: 0.025 },
    enter() { S.phiLock = Math.PI / 2 - 0.5 * NOW; S.ovT.cal = 1; S.cal = [[0.07, 0.5], [0.2, -0.5], [0.96, 0.5, true], [0.91, -0.5, true], [0.84, 0.5, true]].map(([d, v, f]) => ({ d, v, f })); } };
  M.loose = { pose: { e: 0.3, r: 1.12, yaw: 0.06 },
    enter() {
      const hang = () => { S.ends = [0, 1, 2].map((i) => ({ u: uBack(0.12 + i * 0.27), len: 0, tlen: 0.5 + i * 0.12, ph: i * 1.7, tied: false })); };
      hang(); S.ovT.loose = 1;
      loop(2.6, () => { const e = S.ends.find((x) => !x.tied); if (!e) { hang(); return 2.6; } e.tied = true; e.tlen = 0; later(0.5, () => { flashAt(stripPoint(e.u, 1), C.gold); sfx('lock'); }); return 2.4; });
    } };
  M.busy = { pose: { e: 0.3, r: 1.12, yaw: 0.08 },
    enter() { S.ovT.bg = 1; S.bg = [0.3, 3.4].map((th, i) => ({ th, prog: 0.2 + i * 0.35, rate: 0.17 - i * 0.05, merge: -1, pos: V() })); } };

  M.curious = { pose: { e: 0.4, r: 1.12, lean: 1, yaw: 0.04 }, enter() { S.ovT.curious = 1; } };
  M.cheeky = { pose: { e: 0.4, r: 1.12, yaw: 0.1 },
    enter() { go('k', 3, 0.3, easeBack); go('knot', 0.7, 0.3, easeBack); put('glitch', 0.35); go('glitch', 0, 0.8); S.poke = 1; sfx('glitch'); later(1.9, () => { go('k', 1, 1.4); go('knot', 0, 1.4); }); } };
  M.laughing = { pose: { e: 0.4, r: 1.12, yaw: 0.12 },
    enter() { loop(0.3, () => { S.poke = 1; put('speed', 3); go('speed', 1, 0.8); later(0.2, () => { S.poke = 1; }); sfx('pop'); return 2.4; }); } };
  M.serious = { pose: { e: 0.4, r: 1.12, yaw: 0, speed: 0.12, size: 1.08, face: 0.25 }, turn: 0 };
  M.proud = { pose: { e: 0.55, r: 1.12, gold: 0.75, speed: 1.8, yaw: 0.12 }, enter() { loop(0.6, () => { flashPlane(C.gold); sfx('lock'); return 3.2; }); } };
  M.confused = { pose: { e: 0.25, r: 1.12, yaw: 0.08 }, enter() { loop(0.2, () => { go('knot', 0.55, 1.6); go('k', 3, 1.6); later(1.9, () => { go('knot', 0, 1.6); go('k', 1, 1.6); }); return 4.2; }); } };
  M.bored = { pose: { e: 0.06, yaw: 0.04, speed: 0.45 }, enter() { loop(0.8, () => { go('knot', 0.6, 2.2); later(2.6, () => go('knot', 0, 2.2)); return 6; }); } };

  M.birth = { pose: { e: 0, yaw: 0.14, grow: 0.8 }, turn: 0.16,
    enter() {
      put('draw', 0); put('spark', 0); put('e', 0); put('r', 0); go('spark', 1, 0.35);
      later(0.3, () => go('draw', 1, 1.3));
      later(1.5, () => { go('spark', 0, 0.5); flashPlane(); sfx('lock'); go('e', 0.62, 1.2, easeOut); go('r', 1.12, 1.4); });
    } };
  M.growing = { pose: { e: 0, yaw: 0.1 }, enter() { put('grow', 0); }, tick(dt) { put('grow', P.grow >= 1.15 ? 0 : P.grow + dt * 0.14); } };
  M.inverted = { pose: { e: 0.8, r: 1.12, yaw: 0.1 }, turn: 0.3, enter() { go('invert', 1, 1.6); loop(4.5, () => { go('invert', P.invert > 0.5 ? 0 : 1, 1.6); return 4.5; }); } };
  M.anniversary = { pose: { e: 0.4, r: 1.12, gold: 0.45, yaw: 0.08 }, enter() { S.ovT.knot = 1; loop(0.6, () => { flashAt(stripPoint(NOW, 0), C.gold); sfx('lock'); return 3.4; }); } };
  return M;
}
