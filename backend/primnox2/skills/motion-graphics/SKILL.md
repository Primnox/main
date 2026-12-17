---
name: motion-graphics
description: animated explainers and motion graphics that play in the panel and save as a video
title: Motion graphics
example: Make a video about how rain forms
triggers: motion graphics, motion graphic, make a video, make me a video, create a video, generate a video, a video about, video explaining, video that shows, explainer video, animated explainer, animate this, animate it, animate how, animated video, animated diagram, an animation, animation of, animation that, animation showing, animation explaining, video with music, video with sound, mp4 with music, mp4 with sound, animation with music, animation with sound
---

An animated piece is a page: one `<canvas>` that draws each frame from the
time, with a play bar under it. It plays at once in the panel beside the chat,
the user can scrub through it, and its **Save video** button records it and
saves an `.mp4` (or `.webm`) to their downloads. Make it with
`artifact_create`, kind `html`, starting from the template below:

    <tool name="artifact_create">{"kind": "html", "title": "How a request flows",
      "content": "<!doctype html>…the template, scenes replaced…"}</tool>

Then say in one or two lines what it shows and that Save video makes a file.
Do not describe every scene; they can watch it.

## How to write it

- **Keep the kits and the engine exactly.** Replace only `SCENES`, `MUSIC`
  and `CUES` (and the `<title>`, which names the saved file). The engine runs
  the timeline, the controls, the keyboard, the sound and the recording.
- **A scene is a pure function of time.** `draw(t, dur)` paints one frame `t`
  seconds into the scene and must give the same picture for the same `t`; no
  state kept between frames, no `setTimeout`, no `Math.random()` at draw time
  (seed positions once, outside `draw`). Scrubbing and recording depend on it.
- **Plan it like a short film.** 3 to 7 scenes, 20 to 60 seconds in all, one
  idea per scene. A title scene first, a closing line last.
- **Move with purpose.** Bring things in with `appear(t, start)` staggered a
  quarter to half a second apart, fade a scene out with `leave(t, dur)`, use
  `spring` for things that land, `easeInOut` for things that travel. Nothing
  linear, nothing that pops in.
- **Readable at a glance.** The canvas is 1920x1080: titles 90 to 110 px,
  labels 44 to 56, captions 36 to 40. At most about 12 words on screen at
  once. Text over shapes needs an opaque box behind it.
- **Draw it, don't screenshot it.** Shapes, lines with heads, glows, numbers
  counting up (`Math.round(lerp(0, 940, appear(t, 1, 1.5)))`), bars growing,
  dots travelling along a path. Charts are drawn with the same calls.
- **Colours:** the `C` palette (near-black, off-white, lavender accent). One
  accent colour per scene; red only for what went wrong.
- Nothing outside the page loads: no images by URL, no web fonts, no
  libraries. Everything is drawn.

## Sound

Like the pictures, the sound is code: the kit plays synth music and effects
in the page as it runs, and Save video records them into the file. Give
every piece sound unless they asked for silence (then `MUSIC = null` and
`CUES = []`, and the sound button goes away).

- `MUSIC`: background music. `bpm` 80 to 110 for explainers; `chords` play
  one per bar and loop (four is plenty: `['Am7', 'Fmaj7', 'C', 'G']`;
  majors, `m`, `7`, `maj7`, `sus2`, `sus4`); `beat` is `'none'`, `'soft'`,
  `'half'` or `'drive'`; `arp: true` adds a gentle plucked pattern. Calm
  pieces: `'soft'` or `'none'`. Upbeat: `'drive'`. Keep `volume` at or under 1:
  it sits under the effects.
- `CUES`: an effect on a moment, `{ at: seconds from the start, sound }`.
  Sounds: `pop` (something appears), `whoosh` (a title or a move), `tick`,
  `click`, `chime` (a reveal), `success`, `error`, `hit` (a big number),
  `rise` (a build-up, `dur` seconds), `type` (typing, `dur` seconds). Put
  them where the matching scene's `appear` starts. One per moment, not one
  per letter.
- Browsers start sound only after a click in the page; the play bar's
  speaker button turns it on. Say so in your reply in a few words.

To change it later, use `artifact_update` with its id: edits to the scenes
only, the rest stays.

## The template

    <!doctype html>
    <html lang="en">
    <head>
    <meta charset="utf-8">
    <title>Motion</title>
    <style>
      :root { --accent: #8e95e1; --bg: #0b0b0f; --fg: #ececf1; }
      * { box-sizing: border-box; }
      html, body { margin: 0; height: 100%; background: #000; color: var(--fg); font: 14px/1.4 "Segoe UI", system-ui, sans-serif; overflow: hidden; }
      #stage { position: absolute; inset: 0; display: grid; place-items: center; }
      canvas { width: min(100vw, calc(100vh * 16 / 9)); aspect-ratio: 16 / 9; display: block; background: var(--bg); }
      #bar { position: absolute; left: 50%; bottom: 14px; transform: translateX(-50%); width: min(720px, calc(100vw - 28px));
             display: flex; align-items: center; gap: 10px; padding: 8px 12px; border-radius: 14px;
             background: rgba(20, 20, 26, .82); backdrop-filter: blur(12px); border: 1px solid rgba(255,255,255,.08);
             transition: opacity .35s cubic-bezier(.2,.8,.2,1), transform .35s cubic-bezier(.2,.8,.2,1); }
      body.idle #bar { opacity: 0; transform: translate(-50%, 8px); pointer-events: none; }
      button { all: unset; cursor: pointer; display: grid; place-items: center; min-width: 30px; height: 30px; padding: 0 8px; border-radius: 8px; color: var(--fg); }
      button:hover { background: rgba(255,255,255,.08); }
      button:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
      #save { background: var(--accent); color: #0b0b0f; font-weight: 600; }
      #save:disabled { opacity: .6; cursor: default; }
      input[type=range] { flex: 1; accent-color: var(--accent); }
      #time { font-variant-numeric: tabular-nums; opacity: .75; min-width: 84px; text-align: right; }
      #rec { position: absolute; top: 14px; left: 50%; transform: translateX(-50%); padding: 6px 12px; border-radius: 999px;
             background: rgba(20,20,26,.85); display: none; gap: 8px; align-items: center; }
      #rec.on { display: flex; }
      #rec i { width: 8px; height: 8px; border-radius: 50%; background: #ff5a5f; animation: blink 1s steps(1) infinite; }
      @keyframes blink { 50% { opacity: 0; } }
    </style>
    </head>
    <body>
    <div id="stage"><canvas id="c" width="1920" height="1080" aria-label="Animation"></canvas></div>
    <div id="rec" role="status"><i></i><span>Recording</span></div>
    <div id="bar">
      <button id="play" aria-label="Pause"></button>
      <input id="seek" type="range" min="0" max="1000" value="0" aria-label="Position">
      <span id="time">0.0 / 0.0s</span>
      <button id="snd" aria-label="Sound"></button>
      <button id="save">Save video</button>
    </div>
    <script>
    // ── Kit: timing, easing, drawing helpers (keep) ─────────────────────────────
    const W = 1920, H = 1080;
    const ctx = document.getElementById('c').getContext('2d');
    const C = { bg: '#0b0b0f', fg: '#ececf1', muted: '#8a8a98', accent: '#8e95e1', accent2: '#c2c4ef' };
    const FONT = '"Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif';
    const clamp = (t) => Math.max(0, Math.min(1, t));
    const lerp = (a, b, t) => a + (b - a) * t;
    const easeOut = (t) => 1 - Math.pow(1 - clamp(t), 3);
    const easeInOut = (t) => { t = clamp(t); return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };
    const spring = (t) => { t = clamp(t); return 1 - Math.cos(t * 4.5 * Math.PI) * Math.exp(-t * 6); };
    const appear = (t, start, len = 0.6) => easeOut((t - start) / len);     // 0 → 1 from `start` s
    const leave = (t, dur, len = 0.45) => 1 - easeInOut((t - (dur - len)) / len);  // 1 → 0 at the end
    function text(s, x, y, { size = 64, weight = 600, color = C.fg, alpha = 1, align = 'center', base = 'middle' } = {}) {
      ctx.save(); ctx.globalAlpha *= alpha; ctx.fillStyle = color; ctx.textAlign = align; ctx.textBaseline = base;
      ctx.font = `${weight} ${size}px ${FONT}`; ctx.fillText(s, x, y); ctx.restore();
    }
    function roundRect(x, y, w, h, r, { fill, stroke, width = 3, alpha = 1 } = {}) {
      ctx.save(); ctx.globalAlpha *= alpha; ctx.beginPath(); ctx.roundRect(x, y, w, h, r);
      if (fill) { ctx.fillStyle = fill; ctx.fill(); }
      if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = width; ctx.stroke(); }
      ctx.restore();
    }
    function line(x0, y0, x1, y1, p, { color = C.muted, width = 4, head = true, alpha = 1 } = {}) {
      if (p <= 0) return;
      const x = lerp(x0, x1, p), y = lerp(y0, y1, p), a = Math.atan2(y1 - y0, x1 - x0);
      ctx.save(); ctx.globalAlpha *= alpha; ctx.strokeStyle = ctx.fillStyle = color; ctx.lineWidth = width; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x, y); ctx.stroke();
      if (head) { ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x - 18 * Math.cos(a - .45), y - 18 * Math.sin(a - .45));
                  ctx.lineTo(x - 18 * Math.cos(a + .45), y - 18 * Math.sin(a + .45)); ctx.closePath(); ctx.fill(); }
      ctx.restore();
    }
    function glow(x, y, r, color = C.accent, alpha = .35) {
      const g = ctx.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, color); g.addColorStop(1, 'transparent');
      ctx.save(); ctx.globalAlpha *= alpha; ctx.fillStyle = g; ctx.fillRect(x - r, y - r, r * 2, r * 2); ctx.restore();
    }

    // ── Scenes: replace these. Each draws ONE frame at t seconds into the scene. ─
    const SCENES = [
      { dur: 3.2, draw(t, dur) {
          const out = leave(t, dur);
          glow(W / 2, H / 2, 700, C.accent, .18 * appear(t, 0, 1.2) * out);
          text('How a request flows', W / 2, H / 2 - 30 + 30 * (1 - appear(t, .15)), { size: 104, weight: 700, alpha: appear(t, .15) * out });
          text('three hops, a few milliseconds', W / 2, H / 2 + 70, { size: 40, weight: 400, color: C.muted, alpha: appear(t, .6) * out });
      } },
      { dur: 6, draw(t, dur) {
          const out = leave(t, dur), names = ['Browser', 'Server', 'Database'], xs = [400, 960, 1520], y = H / 2;
          const k = easeInOut(((t - 2.2) * .45) % 1);                       // a packet travelling the path
          if (t > 2.2) { glow(lerp(xs[0], xs[2], k), y, 60, C.accent2, .8 * out);
                         ctx.save(); ctx.globalAlpha = out; ctx.fillStyle = C.accent2; ctx.beginPath(); ctx.arc(lerp(xs[0], xs[2], k), y, 12, 0, 7); ctx.fill(); ctx.restore(); }
          names.forEach((n, i) => {
            const a = appear(t, .2 + i * .35) * out, s = lerp(.92, 1, spring((t - .2 - i * .35) / .9));
            if (i) line(xs[i - 1] + 190, y, xs[i] - 190, y, appear(t, .7 + i * .35, .5), { alpha: out });
            ctx.save(); ctx.translate(xs[i], y + 24 * (1 - a)); ctx.scale(s, s);
            roundRect(-170, -80, 340, 160, 28, { fill: '#17172a', stroke: C.accent, alpha: a });
            text(n, 0, 0, { size: 48, weight: 650, alpha: a });
            ctx.restore();
          });
      } },
    ];

    // Sound: background music and effects on moments. Set MUSIC to null for none.
    const MUSIC = { bpm: 96, volume: 0.9, sections: [{ bars: 4, chords: ['Am7', 'Fmaj7', 'C', 'G'], beat: 'soft', arp: true }] };
    const CUES = [
      { at: 0.12, sound: 'whoosh' },
      { at: 3.4, sound: 'pop' }, { at: 3.75, sound: 'pop' }, { at: 4.1, sound: 'pop' },
      { at: 5.4, sound: 'chime' },
    ];

    // ── Sound kit (keep): music and effects, made in the page as it plays ───────
    // Nothing is a recording: every note is an oscillator or filtered noise,
    // scheduled against the same clock the pictures use, so scrubbing, looping and
    // Save stay in step. Browsers start sound only after a click in the page.
    const NOTE = { C: 0, 'C#': 1, Db: 1, D: 2, 'D#': 3, Eb: 3, E: 4, F: 5, 'F#': 6, Gb: 6, G: 7, 'G#': 8, Ab: 8, A: 9, 'A#': 10, Bb: 10, B: 11 };
    const hz = (midi) => 440 * Math.pow(2, (midi - 69) / 12);
    function chord(name) {                       // 'Am7' → MIDI notes around C3
      const m = /^([A-G][#b]?)(m(?!aj))?(maj7|7|sus4|sus2)?$/.exec(String(name).trim()) || [0, 'C'];
      const r = 48 + (NOTE[m[1]] ?? 0), third = m[3] === 'sus4' ? 5 : m[3] === 'sus2' ? 2 : m[2] ? 3 : 4;
      return [r, r + third, r + 7].concat(m[3] === '7' ? [r + 10] : m[3] === 'maj7' ? [r + 11] : []);
    }
    function midiOf(tok) { const m = /^([A-G][#b]?)(\d)$/.exec(tok); return m ? 12 * (+m[2] + 1) + NOTE[m[1]] : null; }

    const A = { ctx: null, on: true, bus: null, until: 0 };
    function audioInit() {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (A.ctx || !AC) return;
      const c = (A.ctx = new AC());
      const comp = c.createDynamicsCompressor(); comp.threshold.value = -16; comp.ratio.value = 4;
      A.out = c.createGain(); A.out.gain.value = 0.7; A.out.connect(comp); comp.connect(c.destination);
      A.rec = c.createMediaStreamDestination(); comp.connect(A.rec);          // what Save records
      A.an = c.createAnalyser(); A.an.fftSize = 256; comp.connect(A.an);       // for visualisers
      const n = c.createBuffer(1, c.sampleRate, c.sampleRate), d = n.getChannelData(0); let s = 7;
      for (let i = 0; i < d.length; i++) { s = (s * 16807) % 2147483647; d[i] = s / 1073741823.5 - 1; }
      A.noise = n;
    }
    function audioUnlock() { audioInit(); if (A.ctx && A.ctx.state !== 'running') return A.ctx.resume(); return Promise.resolve(); }
    const audioLive = () => !!(A.ctx && A.ctx.state === 'running' && A.on);
    function audioStart(t, end, fadeIn = 0.6, fadeOut = 1.2) {
      if (!audioLive() || A.bus) return;
      A.bus = A.ctx.createGain(); A.bus.connect(A.out); A.until = t - 1e-4;
      const g = A.bus.gain, now = A.ctx.currentTime + 0.03;
      g.setValueAtTime(Math.min(1, t / fadeIn), now);
      if (t < fadeIn) g.linearRampToValueAtTime(1, now + fadeIn - t);
      if (t < end - fadeOut) g.setValueAtTime(1, now + end - fadeOut - t);
      g.linearRampToValueAtTime(0, now + Math.max(0.05, end - t));
    }
    function audioStop() {
      if (!A.bus) return;
      const b = A.bus, now = A.ctx.currentTime; A.bus = null;
      b.gain.cancelScheduledValues(now); b.gain.setValueAtTime(b.gain.value, now); b.gain.linearRampToValueAtTime(0, now + 0.08);
      setTimeout(() => b.disconnect(), 200);
    }
    // Schedule what falls in the next 0.3 s of the timeline. Call every frame.
    function audioTick(t, end, events) {
      if (!A.bus) return;
      const t1 = Math.min(end, t + 0.3); if (t1 <= A.until) return;
      const now = A.ctx.currentTime;
      events(A.until, t1, (at, play) => play(now + 0.03 + Math.max(0, at - t)));
      A.until = t1;
    }

    // Instruments. `at` is audio time; v is loudness, 1 = normal.
    function env(g, at, a, peak, hold, rel) {
      peak = Math.max(peak, 1e-4); g.gain.setValueAtTime(1e-4, at); g.gain.exponentialRampToValueAtTime(peak, at + a);
      g.gain.setValueAtTime(peak, at + a + hold); g.gain.exponentialRampToValueAtTime(1e-4, at + a + hold + rel);
    }
    function level(v, to) { const g = A.ctx.createGain(); g.gain.value = v; g.connect(to); return g; }
    function vca(to = A.bus) { const g = A.ctx.createGain(); g.gain.value = 0; g.connect(to); return g; }
    function osc(type, f, at, end, to) { const o = A.ctx.createOscillator(); o.type = type; o.frequency.value = f; o.connect(to); o.start(at); o.stop(end); return o; }
    function lowpass(f, to = A.bus) { const b = A.ctx.createBiquadFilter(); b.type = 'lowpass'; b.frequency.value = f; b.connect(to); return b; }
    const I = {
      pad(at, notes, dur, v = 1) {
        // Held into the next chord, so the bars flow instead of pulsing.
        const g = vca(lowpass(1100)); env(g, at, 0.35, 0.05 * v, Math.max(0, dur - 0.35), 1.4);
        notes.forEach((m) => [-7, 7].forEach((dt) => { osc('sawtooth', hz(m), at, at + dur + 1.5, g).detune.value = dt; }));
      },
      bass(at, midi, dur, v = 1) { const g = vca(lowpass(600)); env(g, at, 0.01, 0.18 * v, dur * 0.6, dur * 0.5); osc('triangle', hz(midi), at, at + dur * 1.2, g); osc('sine', hz(midi - 12), at, at + dur * 1.2, level(0.6, g)); },
      pluck(at, midi, v = 1) { const g = vca(lowpass(2600)); env(g, at, 0.004, 0.1 * v, 0, 0.4); osc('triangle', hz(midi), at, at + 0.5, g); osc('square', hz(midi), at, at + 0.5, level(0.3, g)); },
      lead(at, midi, dur, v = 1) {
        const end = at + dur + 0.3, g = vca(lowpass(2200)); env(g, at, 0.02, 0.09 * v, Math.max(0, dur - 0.15), 0.25);
        const o = osc('triangle', hz(midi), at, end, g); osc('sawtooth', hz(midi), at, end, level(0.25, g));
        osc('sine', 5.5, at, end, level(6, o.detune));                       // vibrato
      },
      bell(at, midi, v = 1) { [1, 2.01, 3.98].forEach((k, i) => { const g = vca(); env(g, at, 0.003, (0.07 / (i + 1)) * v, 0, 1.6 / (i + 1)); osc('sine', hz(midi) * k, at, at + 1.8, g); }); },
      noise(at, dur, type, freq, peak, attack = 0.002) {
        const s = A.ctx.createBufferSource(); s.buffer = A.noise;
        const f = A.ctx.createBiquadFilter(); f.type = type; f.frequency.value = freq;
        const g = vca(); s.connect(f); f.connect(g); env(g, at, attack, peak, 0, dur);
        s.start(at, (at * 7.31) % 0.5); s.stop(at + attack + dur + 0.05); return f;
      },
      kick(at, v = 1) { const g = vca(); env(g, at, 0.003, 0.8 * v, 0.02, 0.32); const o = osc('sine', 150, at, at + 0.45, g); o.frequency.exponentialRampToValueAtTime(42, at + 0.26); },
      snare(at, v = 1) { I.noise(at, 0.16, 'bandpass', 1800, 0.3 * v); const g = vca(); env(g, at, 0.002, 0.2 * v, 0, 0.1); osc('triangle', 190, at, at + 0.15, g); },
      clap(at, v = 1) { [0, 0.012, 0.024].forEach((d) => I.noise(at + d, 0.12, 'bandpass', 1300, 0.22 * v)); },
      hat(at, v = 1, open = false) { I.noise(at, open ? 0.22 : 0.045, 'highpass', 8000, 0.1 * v); },
    };
    // Sound effects for moments in a piece: { at: 1.2, sound: 'pop' }.
    const SFX = {
      pop(at) { const g = vca(); env(g, at, 0.004, 0.22, 0, 0.12); const o = osc('sine', 520, at, at + 0.2, g); o.frequency.exponentialRampToValueAtTime(1250, at + 0.07); },
      tick(at) { I.noise(at, 0.025, 'highpass', 3500, 0.35); },
      click(at) { const g = vca(); env(g, at, 0.001, 0.25, 0, 0.03); osc('square', 1800, at, at + 0.05, g); },
      chime(at) { [72, 79, 84].forEach((m, i) => I.bell(at + i * 0.07, m, 1.4)); },
      whoosh(at, dur = 0.7) { const f = I.noise(at, dur * 0.6, 'bandpass', 350, 0.32, dur * 0.4); f.Q.value = 1.4; f.frequency.exponentialRampToValueAtTime(3800, at + dur * 0.7); },
      rise(at, dur = 1.5) { const f = I.noise(at, 0.25, 'bandpass', 250, 0.22, dur); f.Q.value = 2; f.frequency.exponentialRampToValueAtTime(6000, at + dur); },
      hit(at) { I.kick(at, 1.3); I.noise(at, 0.6, 'lowpass', 500, 0.35); },
      success(at) { [[72, 0], [76, 0.09], [79, 0.18], [84, 0.27]].forEach(([m, d]) => I.pluck(at + d, m, 1.6)); },
      error(at) { [0, 0.14].forEach((d) => { const g = vca(lowpass(900)); env(g, at + d, 0.005, 0.12, 0.06, 0.1); osc('square', 140, at + d, at + d + 0.3, g); }); },
      type(at, dur = 1) { for (let k = 0; k < dur / 0.07; k++) I.noise(at + k * 0.07 + (k * 37 % 7) * 0.004, 0.02, 'highpass', 2500 + (k * 53 % 5) * 400, 0.12); },
    };
    function cueEvents(cues, t0, t1, emit) {
      for (const c of cues || []) if (c.at > t0 && c.at <= t1 && SFX[c.sound]) emit(c.at, (a) => SFX[c.sound](a, c.dur));
    }
    // Music: { bpm, volume, sections: [{ bars, chords, beat, arp, melody, bass, pad }] }.
    // Each bar plays the next chord. beat: 'none' | 'soft' | 'drive' | 'half'.
    // melody: eighth notes, space separated: 'A4 - C5 . | E5 - - .' ('-' holds, '.' rests, '|' marks a bar).
    function musicEvents(M, t0, t1, emit, loop = true) {
      if (!M || !M.sections || !M.sections.length) return;
      const e = 60 / (M.bpm || 96) / 2, per = M.sections.reduce((s, x) => s + (x.bars || 4) * 8, 0), vol = M.volume ?? 1;
      for (let i = Math.max(0, Math.floor(t0 / e)); i * e <= t1; i++) {
        const at = i * e; if (at <= t0) continue;
        let k = loop ? i % per : i; if (k >= per) return;
        let sec = M.sections[0];
        for (const s of M.sections) { if (k < (s.bars || 4) * 8) { sec = s; break; } k -= (s.bars || 4) * 8; }
        const p = k % 8, bar = Math.floor(k / 8), chords = sec.chords && sec.chords.length ? sec.chords : ['C'];
        const ch = chord(chords[bar % chords.length]), v = vol * (sec.volume ?? 1);
        if (p === 0 && sec.pad !== false) emit(at, (a) => I.pad(a, ch, e * 8, v));
        if ((p === 0 || p === 4 || (sec.beat === 'drive' && p === 7)) && sec.bass !== false) emit(at, (a) => I.bass(a, ch[0] - 12, p === 7 ? e : e * 3, v));
        if (sec.arp) emit(at, (a) => I.pluck(a, ch[[0, 1, 2, 3 % ch.length, 2, 1, 2, 3 % ch.length][p]] + 12, 0.8 * v));
        const b = sec.beat || 'none';
        if (b === 'soft') { if (p === 0 || p === 4) emit(at, (a) => I.kick(a, 0.7 * v)); if (p % 2) emit(at, (a) => I.hat(a, 0.6 * v)); }
        if (b === 'half') { if (p === 0) emit(at, (a) => I.kick(a, 0.8 * v)); if (p === 4) emit(at, (a) => I.snare(a, 0.8 * v)); if (p % 2 === 0) emit(at, (a) => I.hat(a, 0.5 * v)); }
        if (b === 'drive') { if (p % 2 === 0) emit(at, (a) => I.kick(a, v)); if (p === 2 || p === 6) emit(at, (a) => I.clap(a, v)); emit(at, (a) => I.hat(a, (p % 2 ? 0.9 : 0.5) * v, p === 7)); }
        if (sec.melody) {
          const toks = sec.melody.trim().split(/\s+/).filter((x) => x !== '|'), j = k % toks.length, m = midiOf(toks[j]);
          if (m != null) { let len = 1; while (toks[(j + len) % toks.length] === '-' && len < toks.length) len++; emit(at, (a) => I.lead(a, m, len * e * 0.95, v)); }
        }
      }
    }
    const musicLength = (M) => M ? M.sections.reduce((s, x) => s + (x.bars || 4) * 8, 0) * 60 / (M.bpm || 96) / 2 : 0;

    // ── Engine (keep): timeline, controls, sound, recording ────────────────────────────
    const TOTAL = SCENES.reduce((s, x) => s + x.dur, 0);
    function render(t) {
      ctx.save(); ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H);
      let at = 0;
      for (const s of SCENES) { if (t < at + s.dur || s === SCENES[SCENES.length - 1]) { s.draw(Math.min(t - at, s.dur), s.dur); break; } at += s.dur; }
      ctx.restore();
    }
    let t = 0, playing = !matchMedia('(prefers-reduced-motion: reduce)').matches, last = performance.now(), recording = false;
    const $ = (id) => document.getElementById(id), play = $('play'), seek = $('seek'), time = $('time'), save = $('save');
    const ICON = {
      play: '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M7 4.6v14.8a1 1 0 0 0 1.5.86l12-7.4a1 1 0 0 0 0-1.72l-12-7.4A1 1 0 0 0 7 4.6z"/></svg>',
      pause: '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><rect x="5.5" y="4" width="4.5" height="16" rx="1.2"/><rect x="14" y="4" width="4.5" height="16" rx="1.2"/></svg>',
      on: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg>',
      off: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="m16 9.5 5 5M21 9.5l-5 5"/></svg>',
    };
    const hasSound = !!(MUSIC || CUES.length), snd = $('snd');
    if (!hasSound) snd.remove();
    const soundEvents = (t0, t1, emit) => { musicEvents(MUSIC, t0, t1, emit); cueEvents(CUES, t0, t1, emit); };
    let shown = '';
    function sync() {
      seek.value = Math.round(t / TOTAL * 1000); time.textContent = `${t.toFixed(1)} / ${TOTAL.toFixed(1)}s`;
      const state = `${playing || recording}${audioLive()}`;
      if (state === shown) return; shown = state;
      play.innerHTML = playing || recording ? ICON.pause : ICON.play; play.setAttribute('aria-label', playing ? 'Pause' : 'Play');
      if (hasSound) { snd.innerHTML = audioLive() ? ICON.on : ICON.off; snd.setAttribute('aria-label', audioLive() ? 'Mute' : 'Sound on'); }
    }
    function frame(now) {
      const dt = Math.min(.1, (now - last) / 1000); last = now;
      if (playing && !recording) { t += dt; if (t >= TOTAL) { t = 0; audioStop(); } }
      if (hasSound) { if (playing || recording) { audioStart(t, TOTAL); audioTick(t, TOTAL, soundEvents); } else audioStop(); }
      render(t); sync(); requestAnimationFrame(frame);
    }
    // Sound starts with the first click or key in the page (the browser's rule).
    if (hasSound) {
      addEventListener('pointerdown', () => audioUnlock(), true);
      addEventListener('keydown', () => audioUnlock(), true);
      snd.onclick = () => { if (!A.ctx || A.ctx.state !== 'running') { A.on = true; audioUnlock(); } else { A.on = !A.on; if (!A.on) audioStop(); } shown = ''; };
    }
    requestAnimationFrame((n) => { last = n; frame(n); });
    play.onclick = () => { playing = !playing; };
    seek.oninput = () => { t = seek.value / 1000 * TOTAL; playing = false; audioStop(); };
    addEventListener('keydown', (e) => {
      if (e.key === ' ') { e.preventDefault(); playing = !playing; }
      if (e.key === 'ArrowRight') { t = Math.min(TOTAL, t + 1); audioStop(); }
      if (e.key === 'ArrowLeft') { t = Math.max(0, t - 1); audioStop(); }
    });
    let idle; addEventListener('pointermove', () => { document.body.classList.remove('idle'); clearTimeout(idle);
      idle = setTimeout(() => !recording && document.body.classList.add('idle'), 2200); });

    // Save video: plays it once from the start in real time while recording the
    // canvas, then hands the file to Primnox, which saves it (the page itself can
    // neither download nor reach the network).
    save.onclick = async () => {
      if (recording || !window.MediaRecorder) return;
      if (hasSound) { await audioUnlock(); audioStop(); }
      const withSound = hasSound && audioLive();
      const tracks = document.getElementById('c').captureStream(60).getVideoTracks().concat(withSound ? A.rec.stream.getAudioTracks() : []);
      const type = (withSound ? ['video/mp4;codecs=avc1.640028,mp4a.40.2', 'video/mp4', 'video/webm;codecs=vp9,opus', 'video/webm']
                              : ['video/mp4;codecs=avc1.640028', 'video/mp4', 'video/webm;codecs=vp9', 'video/webm']).find((m) => MediaRecorder.isTypeSupported(m));
      const rec = new MediaRecorder(new MediaStream(tracks), { mimeType: type, videoBitsPerSecond: 12e6, audioBitsPerSecond: 192e3 });
      const chunks = []; rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      t = 0; recording = true; save.disabled = true; $('rec').classList.add('on');
      const done = new Promise((r) => (rec.onstop = r));
      rec.start(250);
      const start = performance.now();
      await new Promise((resolve) => { (function step(now) {
        t = Math.min(TOTAL, (now - start) / 1000);
        $('rec').lastChild.textContent = `Recording ${t.toFixed(1)} / ${TOTAL.toFixed(1)}s`;
        if (t < TOTAL) requestAnimationFrame(step); else resolve();
      })(start); });
      await new Promise((r) => setTimeout(r, 120)); rec.stop(); await done; audioStop();
      const blob = new Blob(chunks, { type: rec.mimeType.split(';')[0] });
      parent.postMessage({ pnxVideo: blob, name: document.title }, '*');
      recording = false; save.disabled = false; $('rec').classList.remove('on'); t = 0;
    };
    </script>
    </body>
    </html>

## If they want a file in the chat right away

Save video records in real time, so a 40-second piece takes 40 seconds and
needs the panel open. If they ask for the video file itself to be attached
here ("send me the mp4"), render the frames in Python with `run_python`
instead (Pillow frames, imageio-ffmpeg to MP4); the file shows in the chat
with a player.
