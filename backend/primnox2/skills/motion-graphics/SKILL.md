---
name: motion-graphics
description: animated explainers and motion graphics that play in the panel and save as a video
triggers: motion graphics, motion graphic, make a video, make me a video, create a video, generate a video, a video about, video explaining, video that shows, explainer video, animated explainer, animate this, animate it, animate how, animated video, animated diagram, an animation, animation of, animation that, animation showing, animation explaining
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

- **Keep the kit and the engine exactly.** Replace only the `SCENES` array
  (and the `<title>`, which names the saved file). The engine runs the
  timeline, the controls, the keyboard and the recording.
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
      <button id="play" aria-label="Pause">❚❚</button>
      <input id="seek" type="range" min="0" max="1000" value="0" aria-label="Position">
      <span id="time">0.0 / 0.0s</span>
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

    // ── Engine (keep): timeline, controls, recording ────────────────────────────
    const TOTAL = SCENES.reduce((s, x) => s + x.dur, 0);
    function render(t) {
      ctx.save(); ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H);
      let at = 0;
      for (const s of SCENES) { if (t < at + s.dur || s === SCENES[SCENES.length - 1]) { s.draw(Math.min(t - at, s.dur), s.dur); break; } at += s.dur; }
      ctx.restore();
    }
    let t = 0, playing = !matchMedia('(prefers-reduced-motion: reduce)').matches, last = performance.now(), recording = false;
    const $ = (id) => document.getElementById(id), play = $('play'), seek = $('seek'), time = $('time'), save = $('save');
    function sync() { seek.value = Math.round(t / TOTAL * 1000); time.textContent = `${t.toFixed(1)} / ${TOTAL.toFixed(1)}s`;
                      play.textContent = playing ? '❚❚' : '▶'; play.setAttribute('aria-label', playing ? 'Pause' : 'Play'); }
    function frame(now) {
      const dt = Math.min(.1, (now - last) / 1000); last = now;
      if (playing && !recording) { t += dt; if (t >= TOTAL) t = 0; }
      render(t); sync(); requestAnimationFrame(frame);
    }
    requestAnimationFrame((n) => { last = n; frame(n); });
    play.onclick = () => { playing = !playing; };
    seek.oninput = () => { t = seek.value / 1000 * TOTAL; playing = false; };
    addEventListener('keydown', (e) => {
      if (e.key === ' ') { e.preventDefault(); playing = !playing; }
      if (e.key === 'ArrowRight') t = Math.min(TOTAL, t + 1);
      if (e.key === 'ArrowLeft') t = Math.max(0, t - 1);
    });
    let idle; addEventListener('pointermove', () => { document.body.classList.remove('idle'); clearTimeout(idle);
      idle = setTimeout(() => !recording && document.body.classList.add('idle'), 2200); });

    // Save video: plays it once from the start in real time while recording the
    // canvas, then hands the file to Primnox, which saves it (the page itself can
    // neither download nor reach the network).
    save.onclick = async () => {
      if (recording || !window.MediaRecorder) return;
      const type = ['video/mp4;codecs=avc1.640028', 'video/mp4', 'video/webm;codecs=vp9', 'video/webm'].find((m) => MediaRecorder.isTypeSupported(m));
      const rec = new MediaRecorder(document.getElementById('c').captureStream(60), { mimeType: type, videoBitsPerSecond: 12e6 });
      const chunks = []; rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      recording = true; save.disabled = true; $('rec').classList.add('on');
      const done = new Promise((r) => (rec.onstop = r));
      rec.start(250);
      const start = performance.now();
      await new Promise((resolve) => { (function step(now) {
        t = Math.min(TOTAL, (now - start) / 1000);
        $('rec').lastChild.textContent = `Recording ${t.toFixed(1)} / ${TOTAL.toFixed(1)}s`;
        if (t < TOTAL) requestAnimationFrame(step); else resolve();
      })(start); });
      await new Promise((r) => setTimeout(r, 120)); rec.stop(); await done;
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
