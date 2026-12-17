---
name: music
description: music, beats and songs made as code that play in the panel and save as an audio file
title: Music
example: Make me a slow lofi beat to study to
triggers: make music, make some music, make me music, make a song, make me a song, create a song, generate a song, generate music, create music, compose a song, compose music, compose a melody, make a beat, make me a beat, lofi beat, lo-fi beat, hip hop beat, drum beat, a melody, make a tune, play a tune, a jingle, make a jingle, background music, a soundtrack, chiptune, synthwave, ambient music, play some music, play me something
---

Music is code here, the way Claude makes it: a page that plays synth music
it generates as it runs (oscillators, filtered noise, drums), with a
visualiser, the song's sections to jump between, and **Save audio**, which
records it once and saves the file to their downloads. There are no samples
and no singing: say so plainly if they ask for vocals or a real artist's
song, and offer an instrumental in that mood.

Make it with `artifact_create`, kind `html`, from the template below:

    <tool name="artifact_create">{"kind": "html", "title": "Late night",
      "content": "<!doctype html>…the template, SONG replaced…"}</tool>

Then say in a line or two what you made (mood, tempo, how it is built) and
that it starts with the play button.

## Writing the song

- **Keep the kit and the player exactly.** Replace only `SONG` (and the
  `<title>`). Never copy a real song's melody or lyrics; write your own.
- `bpm`: lo-fi 70 to 90, pop 100 to 120, house 120 to 128, drum and bass 170.
- `sections`: 3 to 6, each `{ name, bars, chords, beat, arp, melody, volume,
  bass, pad }`. 40 to 120 seconds in all (a bar is 240 / bpm seconds).
  Build it like music: a quiet intro (`beat: 'none'`), a verse, a chorus that
  lifts (higher melody, `arp: true`, a bigger beat), an outro that thins out.
- `chords`: one per bar, looped through the section. Stay in one key. Good
  progressions: `Am F C G`, `C G Am F`, `Fmaj7 Em7 Dm7 Cmaj7` (lo-fi),
  `Dm7 G7 Cmaj7 Am7` (jazzy), `Am Am F G` (driving).
- `beat`: `'none'`, `'soft'` (gentle kick and hats), `'half'` (kick, snare
  on 3, laid back), `'drive'` (four on the floor, claps, open hats).
- `melody`: eighth notes, space separated, `|` between bars: a note (`A4`,
  `C#5`), `-` to hold, `.` to rest. Eight per bar. Use notes of the chord
  under them on strong beats, step between them, leave rests to breathe,
  stay within about an octave (`G4` to `G5`). It loops if shorter than the
  section.
- `pad: false` or `bass: false` thins a section out; `volume` (0 to 1)
  makes it quieter.

To change it later, use `artifact_update`: edit `SONG` only.

## The template

    <!doctype html>
    <html lang="en">
    <head>
    <meta charset="utf-8">
    <title>Late night</title>
    <style>
      :root { --accent: #8e95e1; --bg: #0b0b0f; --fg: #ececf1; --muted: #8a8a98; --line: rgba(255,255,255,.08); }
      * { box-sizing: border-box; }
      html, body { margin: 0; min-height: 100%; background: var(--bg); color: var(--fg); font: 14px/1.45 "Segoe UI", system-ui, -apple-system, sans-serif; }
      main { max-width: 760px; margin: 0 auto; padding: 48px 24px 32px; display: flex; flex-direction: column; gap: 22px; }
      h1 { margin: 0; font-size: 34px; font-weight: 700; letter-spacing: -.01em; }
      #meta { color: var(--muted); margin-top: 4px; font-variant-numeric: tabular-nums; }
      #viz { width: 100%; height: 220px; display: block; border-radius: 18px; background: #101018; border: 1px solid var(--line); }
      #parts { display: flex; gap: 6px; }
      .part { all: unset; cursor: pointer; position: relative; overflow: hidden; flex: var(--bars) 1 0; min-width: 0; padding: 8px 10px; border-radius: 10px;
              background: #14141d; border: 1px solid var(--line); color: var(--muted); font-size: 12px; white-space: nowrap; text-overflow: ellipsis; }
      .part i { position: absolute; inset: 0 auto 0 0; width: 0; background: color-mix(in srgb, var(--accent) 22%, transparent); }
      .part span { position: relative; }
      .part.now { color: var(--fg); border-color: color-mix(in srgb, var(--accent) 55%, transparent); }
      .part:focus-visible, button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
      #row { display: flex; align-items: center; gap: 14px; }
      button { all: unset; cursor: pointer; display: inline-grid; place-items: center; }
      #play { width: 56px; height: 56px; border-radius: 50%; background: var(--accent); color: #0b0b0f; transition: transform .2s cubic-bezier(.2,.8,.2,1); }
      #play:hover { transform: scale(1.05); } #play:active { transform: scale(.96); }
      #time { color: var(--muted); font-variant-numeric: tabular-nums; flex: 1; }
      #save { height: 36px; padding: 0 14px; border-radius: 10px; border: 1px solid var(--line); background: #14141d; font-weight: 600; }
      #save:hover { background: #1b1b26; } #save:disabled { opacity: .7; cursor: default; }
      #hint { color: var(--muted); font-size: 12px; min-height: 18px; }
      @media (prefers-reduced-motion: reduce) { #play { transition: none; } }
    </style>
    </head>
    <body>
    <main>
      <div><h1 id="title"></h1><div id="meta"></div></div>
      <canvas id="viz" width="1520" height="440" aria-hidden="true"></canvas>
      <div id="parts" role="group" aria-label="Sections"></div>
      <div id="row">
        <button id="play" aria-label="Play"></button>
        <span id="time">0:00</span>
        <button id="save">Save audio</button>
      </div>
      <div id="hint" role="status"></div>
    </main>
    <script>
    // ── The song: replace this. Each section plays its chords one per bar. ─────
    const SONG = {
      title: 'Late night', mood: 'lo-fi', bpm: 82, key: 'C major', volume: 1,
      sections: [
        { name: 'Intro', bars: 4, chords: ['Fmaj7', 'Em7', 'Dm7', 'Cmaj7'], beat: 'none', arp: true },
        { name: 'Verse', bars: 8, chords: ['Fmaj7', 'Em7', 'Dm7', 'Cmaj7'], beat: 'half',
          melody: 'A4 - C5 - E5 - C5 . | B4 - G4 - - - . . | A4 - F4 - C5 - A4 . | G4 - - - E4 - - .' },
        { name: 'Chorus', bars: 8, chords: ['Dm7', 'G', 'Em7', 'Am7'], beat: 'half', arp: true,
          melody: 'F5 - E5 D5 - - A4 . | D5 - B4 G4 - - - . | E5 - D5 B4 - - G4 . | C5 - - - A4 - - .' },
        { name: 'Outro', bars: 4, chords: ['Fmaj7', 'Em7', 'Dm7', 'Cmaj7'], beat: 'none', arp: true, volume: .8 },
      ],
    };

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

    // ── Player (keep): timeline, visualiser, sections, recording ────────────────
    const $ = (id) => document.getElementById(id), viz = $('viz'), vc = viz.getContext('2d');
    const LEN = musicLength(SONG), TAIL = 1.6, END = LEN + TAIL, BAR = 240 / SONG.bpm;
    const fmt = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
    const ICON = {
      play: '<svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor"><path d="M8 4.6v14.8a1 1 0 0 0 1.5.86l12-7.4a1 1 0 0 0 0-1.72l-12-7.4A1 1 0 0 0 8 4.6z"/></svg>',
      pause: '<svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor"><rect x="5.5" y="4" width="4.5" height="16" rx="1.2"/><rect x="14" y="4" width="4.5" height="16" rx="1.2"/></svg>',
    };
    document.title = SONG.title; $('title').textContent = SONG.title;
    $('meta').textContent = [SONG.mood, `${SONG.bpm} BPM`, SONG.key, fmt(LEN)].filter(Boolean).join(' · ');
    let at = 0; const starts = SONG.sections.map((s) => { const a = at; at += (s.bars || 4) * BAR; return a; });
    const parts = SONG.sections.map((s, i) => {
      const b = document.createElement('button'); b.className = 'part'; b.style.setProperty('--bars', s.bars || 4);
      b.innerHTML = '<i></i><span></span>'; b.lastChild.textContent = s.name || `Part ${i + 1}`;
      b.onclick = () => { t = starts[i]; audioStop(); if (!playing) toggle(); };
      $('parts').appendChild(b); return b;
    });
    let t = 0, playing = false, recording = false, last = performance.now(), shown = '';
    const events = (t0, t1, emit) => musicEvents(SONG, t0, t1, emit, false);
    async function toggle() {
      if (recording) return;
      await audioUnlock(); playing = !playing; if (!playing) audioStop();
      if (playing && t >= LEN) t = 0;
    }
    function draw(now) {
      const W = viz.width, H = viz.height, n = 48, gap = 10, w = (W - gap * (n + 1)) / n;
      vc.clearRect(0, 0, W, H);
      const data = new Uint8Array(A.an ? A.an.frequencyBinCount : 128);
      if (A.an) A.an.getByteFrequencyData(data);
      for (let i = 0; i < n; i++) {
        const v = data[Math.floor(Math.pow(i / n, 1.9) * data.length * .55)] / 255;
        const idle = .04 + .03 * Math.sin(now / 900 + i * .45);
        const h = Math.max(10, (playing || recording ? Math.max(v, idle) : idle) * (H - 40));
        const x = gap + i * (w + gap), y = (H - h) / 2;
        const g = vc.createLinearGradient(0, y, 0, y + h); g.addColorStop(0, '#c2c4ef'); g.addColorStop(1, '#8e95e1');
        vc.fillStyle = g; vc.globalAlpha = .35 + .65 * Math.min(1, v * 1.4); vc.beginPath(); vc.roundRect(x, y, w, h, w / 2); vc.fill();
      }
      vc.globalAlpha = 1;
    }
    function frame(now) {
      const dt = Math.min(.1, (now - last) / 1000); last = now;
      if (playing || recording) {
        if (!recording) t += dt;
        audioStart(t, END, .05, TAIL); audioTick(t, LEN, events);
        if (t >= END && !recording) { playing = false; t = 0; audioStop(); }
      } else audioStop();
      const shownT = Math.min(t, LEN);
      $('time').textContent = `${fmt(shownT)} / ${fmt(LEN)}`;
      parts.forEach((p, i) => {
        const s = starts[i], e = starts[i + 1] ?? LEN, f = Math.max(0, Math.min(1, (shownT - s) / (e - s)));
        p.firstChild.style.width = `${f * 100}%`; p.classList.toggle('now', (playing || recording) && shownT >= s && shownT < e);
      });
      const state = `${playing || recording}`;
      if (state !== shown) { shown = state; $('play').innerHTML = playing || recording ? ICON.pause : ICON.play; $('play').setAttribute('aria-label', playing ? 'Pause' : 'Play'); }
      draw(now); requestAnimationFrame(frame);
    }
    requestAnimationFrame((n) => { last = n; frame(n); });
    $('play').onclick = toggle;
    addEventListener('keydown', (e) => { if (e.key === ' ' && e.target === document.body) { e.preventDefault(); toggle(); } });

    // Save audio: plays it once from the start while recording what it makes,
    // then hands the file to Primnox, which saves it (the page cannot download).
    $('save').onclick = async () => {
      if (recording || !window.MediaRecorder) return;
      await audioUnlock(); if (!A.ctx) return;
      A.on = true; audioStop(); playing = false; t = 0;
      const type = ['audio/mp4;codecs=mp4a.40.2', 'audio/mp4', 'audio/webm;codecs=opus', 'audio/webm'].find((m) => MediaRecorder.isTypeSupported(m));
      const rec = new MediaRecorder(A.rec.stream, { mimeType: type, audioBitsPerSecond: 192e3 });
      const chunks = []; rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      const done = new Promise((r) => (rec.onstop = r));
      recording = true; $('save').disabled = true; rec.start(250);
      const start = performance.now();
      await new Promise((resolve) => { (function step(now) {
        t = (now - start) / 1000; $('save').textContent = `Recording ${fmt(Math.min(t, LEN))}`;
        if (t < END) requestAnimationFrame(step); else resolve();
      })(start); });
      rec.stop(); await done; audioStop();
      recording = false; t = 0; $('save').disabled = false; $('save').textContent = 'Save audio';
      parent.postMessage({ pnxAudio: new Blob(chunks, { type: rec.mimeType.split(';')[0] }), name: SONG.title }, '*');
    };
    </script>
    </body>
    </html>
