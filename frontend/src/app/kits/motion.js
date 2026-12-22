/* Primnox motion kit: fast-cut motion graphics on one canvas.
 *
 * A page asks for it with <script src="https://primnox.tech/kit/motion.js"></script>
 * and Primnox writes this file into the page (artifactLibs.ts), so it works offline
 * under the artifact CSP. The page then calls Motion.film({...}) with its scenes.
 *
 * Why a kit: asked for "a video of the whole app" on 2026-12-21, DeepSeek wrote
 * 30,000 characters of Pillow drawing code and got a slide show. With the drawing,
 * the cuts and the sound here, a film is a list of scenes, and every cut lands on
 * the beat of the music because scenes are measured in beats.
 *
 * Every frame is a pure function of time, so the play bar can scrub, Save video
 * can record, and Motion.render(t) / Motion.audioWav() can export it headless.
 * Creative rules follow /brag (github.com/latent-spaces/brag, MIT).
 */
(function () {
  'use strict';

  // ── Canvas, palette, type ─────────────────────────────────────────────────
  const SIZES = { landscape: [1920, 1080], vertical: [1080, 1920], square: [1080, 1080] };
  let W = 1920, H = 1080, ctx = null, main = null, off = null;
  const FONT = '"Segoe UI Variable Display", "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif';
  const MONO = '"Cascadia Code", "Cascadia Mono", Consolas, "SF Mono", Menlo, monospace';
  const BASE = { bg: '#0b0b10', fg: '#ececf1', muted: '#8f90a0', accent: '#8e95e1', accent2: '#c2c4ef',
                 ink: '#0b0b10', panel: '#16161f', panel2: '#1e1e2a', line: 'rgba(255,255,255,.09)',
                 good: '#7fd1a8', bad: '#ff7a7a' };
  let C = { ...BASE };

  const clamp = (t) => Math.max(0, Math.min(1, t));
  const lerp = (a, b, t) => a + (b - a) * t;
  const easeOut = (t) => 1 - Math.pow(1 - clamp(t), 3);
  const easeIn = (t) => Math.pow(clamp(t), 3);
  const easeInOut = (t) => { t = clamp(t); return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };
  const expo = (t) => { t = clamp(t); return t >= 1 ? 1 : 1 - Math.pow(2, -10 * t); };
  const back = (t) => { t = clamp(t); const c = 1.9; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); };
  const spring = (t) => { t = clamp(t); return 1 - Math.cos(t * 4.5 * Math.PI) * Math.exp(-t * 6); };
  const appear = (t, start, len = 0.4) => expo((t - start) / len);

  let BEAT = 0.5, NOW = 0;                    // seconds per beat; global time of this frame
  const pulse = () => Math.exp(-((NOW % BEAT) / BEAT) * 5);   // 1 on every beat, then decays

  function font(size, weight = 700, family = FONT) { ctx.font = `${weight} ${Math.round(size)}px ${family}`; }
  function track(px) { if ('letterSpacing' in ctx) ctx.letterSpacing = `${px}px`; }
  function measure(s, size, weight = 700, family = FONT, tr = 0) { font(size, weight, family); track(tr); const w = ctx.measureText(s).width; track(0); return w; }

  function text(s, x, y, o = {}) {
    const { size = 64, weight = 700, color = C.fg, alpha = 1, align = 'center', base = 'alphabetic',
            family = FONT, tr = 0, maxW = 0 } = o;
    let sz = size;
    if (maxW) while (sz > 18 && measure(s, sz, weight, family, tr) > maxW) sz -= 2;
    ctx.save(); ctx.globalAlpha *= clamp(alpha); ctx.fillStyle = color; ctx.textAlign = align; ctx.textBaseline = base;
    font(sz, weight, family); track(tr); ctx.fillText(s, x, y); track(0); ctx.restore();
    return sz;
  }

  // Thai, Lao, Burmese, Khmer, Japanese and Chinese are written without spaces, so splitting at spaces gave one line
  // for a whole sentence, shrunk to the smallest size and still off the screen.
  const UNSPACED = /[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff]/;
  const RTL = /[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]/;
  const graphemes = (s) => (window.Intl && Intl.Segmenter ? [...new Intl.Segmenter().segment(s)].map((x) => x.segment) : [...s]);
  /** `word` in pieces no wider than maxW. */
  function pieces(word, maxW, size, weight, family, tr) {
    const out = []; let cur = '';
    // Between words where the script marks none, between letters only for a single word that is too long.
    const units = UNSPACED.test(word) && window.Intl && Intl.Segmenter
      ? [...new Intl.Segmenter(undefined, { granularity: 'word' }).segment(word)].flatMap(({ segment: w }) => (measure(w, size, weight, family, tr) > maxW ? graphemes(w) : [w]))
      : graphemes(word);
    for (const g of units) {
      if (cur && measure(cur + g, size, weight, family, tr) > maxW) { out.push(cur); cur = g; } else cur += g;
    }
    return cur ? [...out, cur] : out;
  }
  // `whole`: leave a word too wide for the line as it is, for fit() to try a smaller size before cutting one.
  function wrap(s, maxW, size, weight = 700, family = FONT, tr = 0, whole = false) {
    const words = String(s).split(/\s+/).filter(Boolean).flatMap((w) =>
      (whole && !UNSPACED.test(w)) || measure(w, size, weight, family, tr) <= maxW ? [w] : pieces(w, maxW, size, weight, family, tr));
    const lines = [];
    let cur = '';
    for (const w of words) {
      const next = cur ? cur + ' ' + w : w;
      if (cur && measure(next, size, weight, family, tr) > maxW) { lines.push(cur); cur = w; } else cur = next;
    }
    if (cur) lines.push(cur);
    return lines.length ? lines : [''];
  }

  // The largest size at which `s` fits in maxW on at most maxLines lines.
  function fit(s, maxW, maxSize, maxLines = 2, weight = 800, minSize = 40) {
    for (let size = maxSize; size >= minSize; size -= 4) {
      const lines = wrap(s, maxW, size, weight, FONT, -size * 0.02, true);
      if (lines.length <= maxLines && lines.every((l) => measure(l, size, weight, FONT, -size * 0.02) <= maxW)) {
        // Balance the lines: the narrowest width that still needs no more lines, so a
        // title never ends on one stranded word ("Your AI. On your / PC.").
        let lo = maxW * .4, hi = maxW, best = lines;
        if (lines.length > 1) for (let k = 0; k < 12; k++) {
          const mid = (lo + hi) / 2, l2 = wrap(s, mid, size, weight, FONT, -size * 0.02, true);
          if (l2.length <= lines.length && l2.every((l) => measure(l, size, weight, FONT, -size * 0.02) <= mid)) { best = l2; hi = mid; } else lo = mid;
        }
        return { size, lines: best };
      }
    }
    return { size: minSize, lines: wrap(s, maxW, minSize, weight) };
  }

  // Lines that rise word by word from behind a mask: the kinetic-type reveal.
  function reveal(lines, x, y, size, t, start = 0, o = {}) {
    const { weight = 800, color = C.fg, stagger = BEAT / 4, align = 'center', lh = 1.04, len = 0.45, alpha = 1 } = o;
    const tr = -size * 0.02;
    let j = 0;
    lines.forEach((line, li) => {
      const words = line.split(' '), space = measure(' ', size, weight, FONT, tr);
      const widths = words.map((w) => measure(w, size, weight, FONT, tr));
      const total = widths.reduce((a, b) => a + b, 0) + space * (words.length - 1);
      let wx = align === 'center' ? x - total / 2 : align === 'right' ? x - total : x;
      const by = y + li * size * lh, rtl = RTL.test(line);
      if (rtl) wx += total;                                  // Arabic and Hebrew: the first word is at the right
      ctx.save(); ctx.beginPath(); ctx.rect((rtl ? wx - total : wx) - size, by - size * 1.0, total + size * 2, size * 1.32); ctx.clip();
      words.forEach((w, wi) => {
        const e = expo((t - start - j * stagger) / len);
        if (e > 0) text(w, rtl ? wx - widths[wi] : wx, by + (1 - e) * size * 1.1, { size, weight, color, align: 'left', tr, alpha: alpha * Math.min(1, e * 1.6) });
        wx += (widths[wi] + space) * (rtl ? -1 : 1); j++;
      });
      ctx.restore();
    });
    return j;
  }

  function box(x, y, w, h, r, o = {}) {
    const { fill, stroke, width = 2, alpha = 1, shadow = 0 } = o;
    ctx.save(); ctx.globalAlpha *= clamp(alpha);
    if (shadow) { ctx.shadowColor = 'rgba(0,0,0,.45)'; ctx.shadowBlur = shadow; ctx.shadowOffsetY = shadow / 3; }
    ctx.beginPath(); ctx.roundRect(x, y, w, h, r);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    ctx.shadowColor = 'transparent';
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = width; ctx.stroke(); }
    ctx.restore();
  }
  function glow(x, y, r, color = C.accent, alpha = .3) {
    const g = ctx.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, color); g.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.save(); ctx.globalAlpha *= clamp(alpha); ctx.fillStyle = g; ctx.fillRect(x - r, y - r, r * 2, r * 2); ctx.restore();
  }
  function dot(x, y, r, color = C.accent, alpha = 1) { ctx.save(); ctx.globalAlpha *= clamp(alpha); ctx.fillStyle = color; ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill(); ctx.restore(); }
  function ring(x, y, r, p, o = {}) {
    const { width = 10, color = C.accent, alpha = 1 } = o;
    if (p <= 0) return;
    ctx.save(); ctx.globalAlpha *= clamp(alpha); ctx.strokeStyle = color; ctx.lineWidth = width; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.arc(x, y, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * clamp(p)); ctx.stroke(); ctx.restore();
  }
  function mark(x, y, s, t = 1, alpha = 1) {        // ring and centre dot
    ring(x, y, s, expo(t / 0.5), { width: s * 0.1, color: C.accent, alpha });
    dot(x, y, s * 0.32 * spring(t / 0.7), C.accent, alpha);
  }
  function cursor(x, y, press = 0, alpha = 1) {
    ctx.save(); ctx.globalAlpha *= clamp(alpha); ctx.translate(x, y); const s = 1 - press * 0.15; ctx.scale(s, s);
    ctx.fillStyle = '#fff'; ctx.strokeStyle = '#0b0b10'; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, 46); ctx.lineTo(12, 35); ctx.lineTo(21, 54); ctx.lineTo(29, 50); ctx.lineTo(20, 32); ctx.lineTo(36, 32); ctx.closePath();
    ctx.fill(); ctx.stroke(); ctx.restore();
    if (press > 0) ring(x, y, 30 + 30 * press, 1, { width: 4, color: C.accent2, alpha: (1 - press) * alpha });
  }
  function windowFrame(x, y, w, h, title, a = 1) {
    box(x, y, w, h, 26, { fill: C.panel, stroke: C.line, alpha: a, shadow: 60 });
    [0, 1, 2].forEach((k) => dot(x + 34 + k * 24, y + 32, 7, ['#ff6b6b', '#f5c26b', '#7fd1a8'][k], a * .9));
    if (title) text(title, x + w / 2, y + 41, { size: 24, weight: 600, color: C.muted, alpha: a });
    box(x, y + 64, w, 1, 0, { fill: C.line, alpha: a });
  }

  // ── Scene types ───────────────────────────────────────────────────────────
  const narrow = () => W < H;
  const R = {};

  R.title = (S, t) => {
    const n = narrow(), maxW = W * (n ? .86 : .8);
    const { size, lines } = fit(S.text || '', maxW, S.size || (n ? 150 : 176), S.lines || 3);
    const lh = size * 1.04, block = lines.length * lh + (S.sub ? 90 : 0);
    const y = H / 2 - block / 2 + size * 0.8;
    if (S.kicker) text(String(S.kicker).toUpperCase(), W / 2, y - size - 26, { size: n ? 38 : 34, weight: 700, color: C.accent, tr: 6, alpha: appear(t, 0, .3) });
    const words = reveal(lines, W / 2, y, size, t, .02);
    if (S.sub) {
      const sy = y + (lines.length - 1) * lh + size * 0.35 + 70;
      reveal(wrap(S.sub, maxW, n ? 52 : 46, 500), W / 2, sy, n ? 52 : 46, t, .1 + words * BEAT / 4, { weight: 500, color: C.muted, stagger: BEAT / 8 });
    }
  };
  R.hook = R.title;

  R.words = (S, t, d) => {
    const list = (S.words || []).map(String), n = Math.max(1, list.length);
    const per = d / n, i = Math.min(n - 1, Math.floor(t / per)), tl = t - i * per;
    // Never more than two and a half full-screen changes a second: faster is a strobe, and that can set off a seizure.
    const flip = S.flip !== false && i % 2 === 1 && per >= .4;
    if (flip) inverse(() => paintBg(true));
    const draw = () => {
      const { size, lines } = fit(list[i], W * .86, S.size || (narrow() ? 230 : 280), 2, 900, 60);
      const s = 1 + 0.28 * (1 - expo(tl / .22));
      ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(s, s); ctx.translate(-W / 2, -H / 2);
      const lh = size * 1.0, y = H / 2 - (lines.length * lh) / 2 + size * 0.76;
      lines.forEach((l, k) => text(l, W / 2, y + k * lh, { size, weight: 900, tr: -size * 0.03 }));
      ctx.restore();
      if (S.caption) text(S.caption, W / 2, H - (narrow() ? 420 : 120), { size: 40, weight: 600, color: C.muted, maxW: W * .8 });
    };
    if (flip) inverse(draw); else draw();
  };

  function parseNumber(v) {
    const m = String(v).match(/^(\D*?)(-?[\d,]*\.?\d+)(.*)$/);
    if (!m) return null;
    return { pre: m[1], num: parseFloat(m[2].replace(/,/g, '')), post: m[3], dec: (m[2].split('.')[1] || '').length, commas: m[2].includes(',') };
  }
  function formatNumber(p, x) {
    let s = x.toFixed(p.dec);
    if (p.commas) { const [a, b] = s.split('.'); s = a.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (b ? '.' + b : ''); }
    return p.pre + s + p.post;
  }
  R.stat = (S, t) => {
    const n = narrow(), p = parseNumber(S.value);
    const shown = p ? formatNumber(p, p.num * expo(t / (BEAT * 1.6))) : String(S.value);
    const { size } = fit(String(S.value), W * .84, n ? 230 : 280, 1, 900, 60);
    const y = H / 2 + size * 0.28 - (S.label ? 40 : 0);
    glow(W / 2, y - size * 0.3, size * 2.2, C.accent, .16 + .14 * pulse());
    if (S.kicker) text(String(S.kicker).toUpperCase(), W / 2, y - size - 10, { size: 34, weight: 700, color: C.accent, tr: 6, alpha: appear(t, 0, .3) });
    const s = lerp(.82, 1, back(t / .35)) * (1 + .02 * pulse());
    ctx.save(); ctx.translate(W / 2, y - size * .35); ctx.scale(s, s); ctx.translate(-W / 2, -(y - size * .35));
    text(shown, W / 2, y, { size, weight: 900, tr: -size * 0.03, alpha: appear(t, 0, .2) });
    ctx.restore();
    const bw = Math.min(W * .5, measure(String(S.value), size, 900, FONT, -size * .03)) * expo((t - .15) / (BEAT * 1.2));
    box(W / 2 - bw / 2, y + 34, bw, 10, 5, { fill: C.accent });
    if (S.label) reveal(wrap(S.label, W * .8, n ? 56 : 52, 600), W / 2, y + 130, n ? 56 : 52, t, BEAT / 2, { weight: 600, color: C.muted, stagger: BEAT / 8 });
  };

  R.list = (S, t) => {
    const n = narrow(), items = (S.items || []).map(String);
    let ix, iy, iw;
    if (n) {
      const { size, lines } = fit(S.title || '', W * .84, 110, 3);
      reveal(lines, W / 2, H * .2 + size, size, t, 0);
      ix = W * .08; iw = W * .78; iy = H * .2 + size * (lines.length + 1.2);   // clear of Reels' buttons on the right
    } else {
      const { size, lines } = fit(S.title || '', W * .36, 118, 4);
      reveal(lines, W * .08, H / 2 - (lines.length * size * 1.04) / 2 + size * .8, size, t, 0, { align: 'left' });
      ix = W * .5; iw = W * .42;
    }
    let ih = n ? 112 : 96, gap = n ? 26 : 20, total = items.length * ih + (items.length - 1) * gap;
    const k0 = Math.min(1, (n ? H * .8 - iy : H * .84) / Math.max(1, total));     // more than a screen holds: smaller, not cut off
    ih *= k0; gap *= k0; total *= k0;
    if (!n) iy = H / 2 - total / 2;
    let latest = -1;
    items.forEach((it, k) => {
      const at = BEAT * .5 + k * BEAT / 2, e = expo((t - at) / .32);
      if (e <= 0) return;
      latest = k;
      const x = ix + (1 - e) * 220, y = iy + k * (ih + gap);
      box(x, y, iw, ih, ih / 2, { fill: C.panel2, stroke: C.line, alpha: e });
      dot(x + ih / 2, y + ih / 2, 11 * k0, C.accent, e);
      text(it, x + ih / 2 + 34, y + ih / 2 + (n ? 15 : 13) * k0, { size: (n ? 44 : 38) * k0, weight: 600, align: 'left', alpha: e, maxW: iw - ih - 50 });
    });
    if (latest >= 0) {
      const y = iy + latest * (ih + gap);
      box(ix - 3, y - 3, iw + 6, ih + 6, ih / 2 + 3, { stroke: C.accent, width: 3, alpha: .5 + .5 * pulse() });
    }
  };

  R.cards = (S, t) => {
    const n = narrow(), items = (S.items || []).slice(0, 4), k = items.length || 1;
    let top = n ? H * .16 : H * .14;
    if (S.title) { const f = fit(S.title, W * .86, n ? 100 : 96, 2); reveal(f.lines, W / 2, top + f.size, f.size, t, 0); top += f.size * (f.lines.length + .8); }
    // Vertical: inside 13% to 80% of the height and clear of the right-hand buttons,
    // where Reels, TikTok and Shorts draw their own UI.
    const gap = 30, mx = W * .07;
    const cw = n ? W - mx - W * .14 : (W - mx * 2 - gap * (k - 1)) / k;
    // As tall as the words need: a fixed tall card with one line in it is mostly empty.
    const tsz = n ? 50 : 50, bsz = n ? 36 : 34;
    const need = Math.max(...items.map((it) => 150 + Math.min(2, wrap(it.title || '', cw - 80, tsz, 750).length) * tsz * 1.15
      + Math.min(n ? 3 : 5, wrap(it.text || '', cw - 80, bsz, 500).length) * bsz * 1.35 + 40));
    const ch = n ? Math.min((H * .8 - top - gap * (k - 1)) / k, need) : Math.min(H * .6, H - top - H * .1, need);
    if (!n) top = Math.max(top, (H - ch) / 2 + (S.title ? 60 : 0));
    items.forEach((it, i) => {
      const at = BEAT * .25 + i * BEAT / 2, e = back((t - at) / .45), a = appear(t, at, .25);
      if (a <= 0) return;
      const x = n ? mx : mx + i * (cw + gap), y = (n ? top + i * (ch + gap) : top) + (1 - e) * 120;
      box(x, y, cw, ch, 28, { fill: C.panel, stroke: C.line, alpha: a, shadow: 40 });
      dot(x + 64, y + 66, 30, C.accent, a);
      text(String(i + 1), x + 64, y + 78, { size: 32, weight: 800, color: C.ink, alpha: a });
      const tl = wrap(it.title || '', cw - 80, tsz, 750).slice(0, 2);
      tl.forEach((l, j) => text(l, x + 40, y + 150 + tsz * .8 + j * tsz * 1.15, { size: tsz, weight: 750, align: 'left', alpha: a }));
      wrap(it.text || '', cw - 80, bsz, 500).slice(0, n ? 3 : 5).forEach((l, j) =>
        text(l, x + 40, y + 150 + tl.length * tsz * 1.15 + 20 + bsz * .8 + j * bsz * 1.35, { size: bsz, weight: 500, color: C.muted, align: 'left', alpha: a }));
    });
  };

  R.chat = (S, t) => {
    const n = narrow(), w = n ? W * .9 : Math.min(1240, W * .66), fs0 = n ? 42 : 40;
    // As tall as the whole conversation will be, so the window isn't half empty.
    const convo = (S.messages || []).reduce((sum, m) => sum + wrap(String(m.text || ''), w * .68 - 56, fs0, 500).length * fs0 * 1.3 + 36 + 22, 0);
    const h = Math.min(n ? H * .6 : H * .72, Math.max(H * .4, 64 + convo + 112 + 50));
    const x = (W - w) / 2, y = (H - h) / 2 + (S.caption ? 50 : 0), a = appear(t, 0, .25), s = lerp(.94, 1, expo(t / .35));
    if (S.caption) text(S.caption, W / 2, y - 40, { size: n ? 52 : 44, weight: 700, alpha: a, maxW: W * .86 });
    ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(s, s); ctx.translate(-W / 2, -H / 2);
    windowFrame(x, y, w, h, S.app || 'Primnox', a);
    const fs = n ? 42 : 40, pad = 36, comp = { x: x + pad, y: y + h - 112, w: w - pad * 2, h: 80 };
    box(comp.x, comp.y, comp.w, comp.h, 36, { fill: C.panel2, stroke: C.line, alpha: a });
    // Timeline: you type in the box, then it becomes a bubble; replies stream in word by word.
    let at = .3; const shown = [];
    for (const m of S.messages || []) {
      const you = m.from !== 'ai', body = String(m.text || '');
      const len = you ? Math.max(.35, body.length / 48) : Math.max(.4, body.split(' ').length / 13);
      if (you && t >= at && t < at + len) {
        const k = Math.floor(body.length * (t - at) / len);
        text(body.slice(0, k).replace(/[\ud800-\udbff]$/, '') + ((t * 2) % 1 < .5 ? '|' : ''), comp.x + 32, comp.y + 52, { size: fs * .9, weight: 500, align: 'left', alpha: a, maxW: comp.w - 64 });
      }
      if (t >= at + (you ? len : 0)) shown.push({ you, body: you ? body : body.split(' ').slice(0, Math.max(1, Math.floor((t - at) * 13))).join(' ') });
      at += len + .2;
    }
    if (!shown.length && t < .3 + .2) text(S.placeholder || 'Ask Primnox', comp.x + 32, comp.y + 52, { size: fs * .9, weight: 500, color: C.muted, align: 'left', alpha: a });
    ctx.save(); ctx.beginPath(); ctx.rect(x, y + 66, w, comp.y - y - 70); ctx.clip();
    let by = comp.y - 28;
    for (let i = shown.length - 1; i >= 0; i--) {
      const m = shown[i], maxW = w * .68, lines = wrap(m.body, maxW - 56, fs, 500);
      const bw = Math.max(...lines.map((l) => measure(l, fs, 500))) + 56, bh = lines.length * fs * 1.3 + 36;
      by -= bh;
      const bx = m.you ? x + w - pad - bw : x + pad + 56;
      if (!m.you) mark(x + pad + 22, by + 30, 16, 1, a);
      box(bx, by, bw, bh, 24, { fill: m.you ? C.accent : C.panel2, alpha: a });
      lines.forEach((l, j) => text(l, bx + 28, by + 18 + fs * 1.0 + j * fs * 1.3, { size: fs, weight: 500, color: m.you ? C.ink : C.fg, align: 'left', alpha: a }));
      by -= 22;
    }
    ctx.restore(); ctx.restore();
  };

  R.code = (S, t) => {
    const n = narrow(), fs = n ? 34 : 38, lh = fs * 1.55, count = (S.lines || []).length;
    const w = n ? W * .92 : Math.min(1320, W * .7), h = Math.min(n ? H * .56 : H * .74, 64 + 70 + Math.max(4, count) * lh + 30);
    const x = (W - w) / 2, y = (H - h) / 2 + (S.caption ? 50 : 0), a = appear(t, 0, .25);
    if (S.caption) text(S.caption, W / 2, y - 40, { size: n ? 52 : 44, weight: 700, alpha: a, maxW: W * .86 });
    windowFrame(x, y, w, h, S.title || 'Code', a);
    let at = .2; const out = [];
    for (const raw of S.lines || []) {
      const line = String(raw), cmd = /^[>$]\s/.test(line), len = cmd ? Math.max(.25, line.length / 40) : .1;
      if (t < at) break;
      out.push({ line: cmd ? line.slice(0, Math.floor(line.length * clamp((t - at) / len))) : line, cmd, typing: cmd && t < at + len });
      at += len + (cmd ? .12 : BEAT / 4);
    }
    const rows = Math.max(1, Math.floor((h - 64 - 60) / lh)), view = out.slice(-rows);
    view.forEach((o, i) => {
      const c = /^\+/.test(o.line) ? C.good : /^-/.test(o.line) ? C.bad : /^[✓✔]/.test(o.line) ? C.good : o.cmd ? C.fg : C.muted;
      const ty = y + 64 + 40 + fs + i * lh;
      if (o.cmd) text(o.line.slice(0, 1), x + 40, ty, { size: fs, weight: 700, color: C.accent, align: 'left', family: MONO, alpha: a });
      text(o.cmd ? o.line.slice(1) : o.line, x + (o.cmd ? 40 + fs * .9 : 40), ty, { size: fs, weight: o.cmd ? 600 : 400, color: c, align: 'left', family: MONO, alpha: a, maxW: w - 100 });
      if (o.typing && (t * 2.5) % 1 < .6) box(x + 40 + fs * .9 + measure(o.line.slice(1), fs, 600, MONO) + 4, ty - fs * .8, fs * .55, fs, 2, { fill: C.accent, alpha: a });
    });
  };

  R.split = (S, t) => {
    const n = narrow(), half = n ? H / 2 : W / 2, p = expo(t / .4);
    const L = S.left || {}, Rr = S.right || {};
    const side = (o, cx, cy, at, strong) => {
      text(String(o.label || '').toUpperCase(), cx, cy - 110, { size: 32, weight: 700, color: strong ? C.accent : C.muted, tr: 5, alpha: appear(t, at, .3) });
      const f = fit(o.title || '', (n ? W : W / 2) * .78, n ? 96 : 92, 2, 800);
      reveal(f.lines, cx, cy, f.size, t, at, { color: strong ? C.fg : C.muted });
      if (o.text) text(o.text, cx, cy + f.size * f.lines.length + 10, { size: 36, weight: 500, color: C.muted, alpha: appear(t, at + BEAT / 2, .3), maxW: (n ? W : W / 2) * .8 });
    };
    if (n) {
      box(0, half - 2, W * p, 4, 0, { fill: C.accent });
      side(L, W / 2, half / 2, .05, false); side(Rr, W / 2, half + half / 2, BEAT, true);
    } else {
      box(half - 2, 0, 4, H * p, 0, { fill: C.accent });
      side(L, W / 4, H / 2, .05, false); side(Rr, W * .75, H / 2, BEAT, true);
    }
  };

  R.logo = (S, t) => {
    const n = narrow(), cy = H / 2 - (n ? 160 : 120), s = (n ? 110 : 96) * (1 + .06 * pulse());
    glow(W / 2, cy, s * 6, C.accent, .18 + .12 * pulse());
    mark(W / 2, cy, s, t);
    const name = String(S.name || 'Primnox'), size = fit(name, W * .88, n ? 170 : 168, 1, 800, 48).size;
    // Letter by letter only where letters stand alone: in Arabic, Hindi or Kannada they join, and an emoji is several.
    const letters = /[^\u0020-\u058f]/.test(name) ? [name] : name.split(''), tw = measure(name, size, 800, FONT, -size * .02);
    let lx = W / 2 - tw / 2;
    ctx.save(); ctx.beginPath(); ctx.rect(0, cy + s + 40, W, size * 1.3); ctx.clip();
    letters.forEach((ch, i) => {
      const e = expo((t - .25 - i * .035) / .45);
      text(ch, lx, cy + s + 40 + size * .95 + (1 - e) * size, { size, weight: 800, align: 'left', tr: -size * .02, alpha: e });
      lx += measure(ch, size, 800, FONT, -size * .02);
    });
    ctx.restore();
    // Clear of the name whatever its size, and of the marks that hang below a line of Kannada or Hindi.
    const ly = cy + s + 40 + Math.max(size * 1.5, size * .95 + 84) + (letters.length === 1 && name.length > 1 ? size * .16 : 0);
    if (S.line) text(S.line, W / 2, ly, { size: n ? 48 : 44, weight: 500, color: C.muted, alpha: appear(t, .25 + letters.length * .035 + .2, .35), maxW: W * .84 });
    if (S.url) text(S.url, W / 2, ly + (S.line ? 80 : 0), { size: n ? 46 : 40, weight: 700, color: C.accent, tr: 2, alpha: appear(t, .25 + letters.length * .035 + .45, .35) });
  };
  R.outro = R.logo;

  // ── Backgrounds, grain, palette swap ──────────────────────────────────────
  let grain = null;
  function makeGrain() {
    grain = document.createElement('canvas'); grain.width = grain.height = 256;
    const g = grain.getContext('2d'), img = g.createImageData(256, 256); let s = 9;
    for (let i = 0; i < img.data.length; i += 4) { s = (s * 16807) % 2147483647; const v = s % 255; img.data[i] = img.data[i + 1] = img.data[i + 2] = v; img.data[i + 3] = 255; }
    g.putImageData(img, 0, 0);
  }
  function paintBg(inv) {
    ctx.fillStyle = inv ? BASE.accent : C.bg; ctx.fillRect(0, 0, W, H);
    const k = NOW * .35;
    if (inv) { glow(W * (.3 + .1 * Math.sin(k)), H * .3, W * .7, '#ffffff', .22); return; }
    glow(W * (.28 + .1 * Math.sin(k)), H * (.32 + .08 * Math.cos(k * 1.3)), Math.max(W, H) * .75, C.accent, .16);
    glow(W * (.78 + .08 * Math.cos(k)), H * (.74 + .06 * Math.sin(k)), Math.max(W, H) * .6, C.accent2, .07);
  }
  const INV = { fg: BASE.ink, muted: 'rgba(11,11,16,.62)', accent: BASE.ink, accent2: '#2a2c4a', panel: 'rgba(11,11,16,.10)', panel2: 'rgba(11,11,16,.14)', line: 'rgba(11,11,16,.18)', ink: BASE.accent };
  function inverse(fn) { const saved = C; C = { ...C, ...INV }; try { fn(); } finally { C = saved; } }
  function finish() {
    if (!grain) makeGrain();
    ctx.save(); ctx.globalAlpha = .045; ctx.globalCompositeOperation = 'overlay';
    const o = Math.floor(NOW * 30) * 61 % 256; ctx.translate(-o, -((o * 7) % 256));
    ctx.fillStyle = ctx.createPattern(grain, 'repeat'); ctx.fillRect(0, 0, W + 256, H + 256); ctx.restore();
    const v = ctx.createRadialGradient(W / 2, H / 2, Math.min(W, H) * .35, W / 2, H / 2, Math.max(W, H) * .75);
    v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, 'rgba(0,0,0,.38)');
    ctx.fillStyle = v; ctx.fillRect(0, 0, W, H);
  }

  // ── Timeline and cuts ─────────────────────────────────────────────────────
  let F = null, SCENES = [], TOTAL = 0;
  const CUTS = ['punch', 'whip', 'flash', 'wipe', 'punch', 'zoom'];
  const CUT_LEN = { whip: .22, wipe: .3, zoom: .3, punch: .22, flash: .14, cut: 0 };

  function drawScene(S, t) {
    ctx.save();
    const inv = !!S.inverse;
    const body = () => {
      paintBg(inv);
      const z = 1 + (S.push ?? .04) * easeInOut(t / S.dur);           // a slow push in keeps every hold alive
      ctx.translate(W / 2, H / 2); ctx.scale(z, z); ctx.translate(-W / 2, -H / 2);
      const draw = (!S.broken && S.draw) || R[S.type] || R.title;
      try { draw(S, t, S.dur, Motion); } catch (e) {
        // One scene's drawing code failing stopped the whole film on a black frame. It is still an error, said once
        // so it can be put right; the scene shows its words, or its background, and the film goes on.
        for (let i = 0; i < 40; i++) ctx.restore();          // whatever it had saved, clips above all
        if (!S.broken) setTimeout(() => { throw e; });
        S.broken = true;
      }
    };
    if (inv) inverse(body); else body();
    ctx.restore();
  }
  function onto(target, fn) { const saved = ctx; ctx = target; try { fn(); } finally { ctx = saved; } }

  function render(T) {
    NOW = T = Math.max(0, Math.min(TOTAL - 1e-4, T));
    let i = SCENES.findIndex((s) => T < s.start + s.dur); if (i < 0) i = SCENES.length - 1;
    const S = SCENES[i], t = T - S.start, prev = SCENES[i - 1], cut = S.cut, L = CUT_LEN[cut] || 0;
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.filter = 'none';
    if (!prev || t >= L || cut === 'cut') drawScene(S, t);
    else if (cut === 'punch') {
      const s = 1 + .22 * (1 - expo(t / L));
      ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(s, s); ctx.translate(-W / 2, -H / 2); drawScene(S, t); ctx.restore();
    } else if (cut === 'flash') {
      drawScene(S, t); ctx.save(); ctx.globalAlpha = .9 * (1 - t / L); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H); ctx.restore();
    } else if (cut === 'whip') {
      const p = easeInOut(t / L), oc = off.getContext('2d');
      onto(oc, () => {
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.save(); ctx.translate(-p * W, 0); drawScene(prev, prev.dur - 1e-3); ctx.restore();
        ctx.save(); ctx.translate((1 - p) * W, 0); drawScene(S, t); ctx.restore();
      });
      ctx.save(); ctx.filter = `blur(${Math.round(26 * Math.sin(Math.PI * p))}px)`; ctx.drawImage(off, 0, 0); ctx.restore();
    } else if (cut === 'wipe') {
      const p = easeInOut(t / L), bx = lerp(-W * .2, W * 1.2, p);
      drawScene(prev, prev.dur - 1e-3);
      ctx.save(); ctx.beginPath(); ctx.rect(0, 0, Math.max(0, bx - W * .1), H); ctx.clip(); drawScene(S, t); ctx.restore();
      ctx.save(); ctx.fillStyle = BASE.accent; ctx.beginPath();
      ctx.moveTo(bx - W * .16, H); ctx.lineTo(bx - W * .06, 0); ctx.lineTo(bx + W * .02, 0); ctx.lineTo(bx - W * .08, H); ctx.closePath(); ctx.fill(); ctx.restore();
    } else if (cut === 'zoom') {
      // Old scene rushes at the camera and is gone by 40%; only then does the new one
      // land. A plain crossfade of two busy layouts makes a muddy double image.
      const p = t / L;
      if (p < .4) { const q = p / .4, s0 = 1 + .9 * easeIn(q); ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(s0, s0); ctx.translate(-W / 2, -H / 2); drawScene(prev, prev.dur - 1e-3); ctx.restore();
                    ctx.save(); ctx.globalAlpha = easeIn(q); ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H); ctx.restore(); }
      else { const q = (p - .4) / .6, s1 = lerp(.8, 1, expo(q)); ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(s1, s1); ctx.translate(-W / 2, -H / 2); drawScene(S, t); ctx.restore(); }
    } else drawScene(S, t);
    finish();
  }

  // ── Sound: synth music and effects, on the same beat grid as the cuts ─────
  const NOTE = { C: 0, 'C#': 1, Db: 1, D: 2, 'D#': 3, Eb: 3, E: 4, F: 5, 'F#': 6, Gb: 6, G: 7, 'G#': 8, Ab: 8, A: 9, 'A#': 10, Bb: 10, B: 11 };
  const hz = (midi) => 440 * Math.pow(2, (midi - 69) / 12);
  function chord(name) {
    const m = /^([A-G][#b]?)(m(?!aj))?(maj7|7|sus4|sus2)?$/.exec(String(name).trim()) || [0, 'C'];
    const r = 48 + (NOTE[m[1]] ?? 0), third = m[3] === 'sus4' ? 5 : m[3] === 'sus2' ? 2 : m[2] ? 3 : 4;
    return [r, r + third, r + 7].concat(m[3] === '7' ? [r + 10] : m[3] === 'maj7' ? [r + 11] : []);
  }
  const A = { ctx: null, on: true, bus: null, sfx: null, until: 0, target: null };
  function noiseFor(c) { const n = c.createBuffer(1, c.sampleRate, c.sampleRate), d = n.getChannelData(0); let s = 7; for (let i = 0; i < d.length; i++) { s = (s * 16807) % 2147483647; d[i] = s / 1073741823.5 - 1; } return n; }
  function audioInit() {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (A.ctx || !AC) return;
    const c = (A.ctx = new AC());
    const comp = c.createDynamicsCompressor(); comp.threshold.value = -16; comp.ratio.value = 4;
    A.out = c.createGain(); A.out.gain.value = .7; A.out.connect(comp); comp.connect(c.destination);
    A.rec = c.createMediaStreamDestination(); comp.connect(A.rec);
    A.noise = noiseFor(c);
  }
  function audioUnlock() { audioInit(); if (A.ctx && A.ctx.state !== 'running') return A.ctx.resume(); return Promise.resolve(); }
  const audioLive = () => !!(A.ctx && A.ctx.state === 'running' && A.on);
  function fades(g, now, t, end) {
    g.setValueAtTime(Math.min(1, t / .3), now);
    if (t < .3) g.linearRampToValueAtTime(1, now + .3 - t);
    if (t < end - 1) g.setValueAtTime(1, now + end - 1 - t);
    g.linearRampToValueAtTime(0, now + Math.max(.05, end - t));
  }
  function audioStart(t) {
    if (!audioLive() || A.bus) return;
    A.bus = A.ctx.createGain(); A.bus.connect(A.out); A.until = t - 1e-4;
    A.sfx = A.ctx.createGain(); A.sfx.gain.value = .55; A.sfx.connect(A.bus);
    fades(A.bus.gain, A.ctx.currentTime + .03, t, TOTAL);
  }
  function audioStop() {
    if (!A.bus) return;
    const b = A.bus, now = A.ctx.currentTime; A.bus = null;
    b.gain.cancelScheduledValues(now); b.gain.setValueAtTime(b.gain.value, now); b.gain.linearRampToValueAtTime(0, now + .08);
    setTimeout(() => b.disconnect(), 200);
  }
  function audioTick(t) {
    if (!A.bus) return;
    const t1 = Math.min(TOTAL, t + .3); if (t1 <= A.until) return;
    const now = A.ctx.currentTime;
    soundEvents(A.until, t1, (at, play) => play(now + .03 + Math.max(0, at - t)));
    A.until = t1;
  }
  function env(g, at, a, peak, hold, rel) {
    peak = Math.max(peak, 1e-4); g.gain.setValueAtTime(1e-4, at); g.gain.exponentialRampToValueAtTime(peak, at + a);
    g.gain.setValueAtTime(peak, at + a + hold); g.gain.exponentialRampToValueAtTime(1e-4, at + a + hold + rel);
  }
  function level(v, to) { const g = A.ctx.createGain(); g.gain.value = v; g.connect(to); return g; }
  function vca(to) { const g = A.ctx.createGain(); g.gain.value = 0; g.connect(to || A.target || A.bus); return g; }
  function osc(type, f, at, end, to) { const o = A.ctx.createOscillator(); o.type = type; o.frequency.value = f; o.connect(to); o.start(at); o.stop(end); return o; }
  function lowpass(f, to) { const b = A.ctx.createBiquadFilter(); b.type = 'lowpass'; b.frequency.value = f; b.connect(to || A.target || A.bus); return b; }
  const I = {
    pad(at, notes, dur, v = 1) { const g = vca(lowpass(1200)); env(g, at, .25, .045 * v, Math.max(0, dur - .25), 1.2); notes.forEach((m) => [-7, 7].forEach((dt) => { osc('sawtooth', hz(m), at, at + dur + 1.3, g).detune.value = dt; })); },
    bass(at, midi, dur, v = 1) { const g = vca(lowpass(500)); env(g, at, .008, .2 * v, dur * .5, dur * .4); osc('triangle', hz(midi), at, at + dur * 1.2, g); osc('sine', hz(midi - 12), at, at + dur * 1.2, level(.7, g)); },
    pluck(at, midi, v = 1) { const g = vca(lowpass(2800)); env(g, at, .004, .08 * v, 0, .3); osc('triangle', hz(midi), at, at + .4, g); osc('square', hz(midi), at, at + .4, level(.25, g)); },
    bell(at, midi, v = 1) { [1, 2.01, 3.98].forEach((k, i) => { const g = vca(); env(g, at, .003, (.06 / (i + 1)) * v, 0, 1.4 / (i + 1)); osc('sine', hz(midi) * k, at, at + 1.6, g); }); },
    noise(at, dur, type, freq, peak, attack = .002) {
      const s = A.ctx.createBufferSource(); s.buffer = A.noise; const f = A.ctx.createBiquadFilter(); f.type = type; f.frequency.value = freq;
      const g = vca(); s.connect(f); f.connect(g); env(g, at, attack, peak, 0, dur); s.start(at, (at * 7.31) % .5); s.stop(at + attack + dur + .05); return f;
    },
    kick(at, v = 1) { const g = vca(); env(g, at, .003, .85 * v, .02, .28); const o = osc('sine', 155, at, at + .4, g); o.frequency.exponentialRampToValueAtTime(44, at + .22); },
    snare(at, v = 1) { I.noise(at, .15, 'bandpass', 1900, .28 * v); const g = vca(); env(g, at, .002, .18 * v, 0, .1); osc('triangle', 190, at, at + .15, g); },
    clap(at, v = 1) { [0, .011, .023].forEach((d) => I.noise(at + d, .11, 'bandpass', 1300, .2 * v)); },
    hat(at, v = 1, open = false) { I.noise(at, open ? .2 : .04, 'highpass', 8500, .09 * v); },
  };
  const SFX = {
    pop(at) { const g = vca(); env(g, at, .004, .18, 0, .1); const o = osc('sine', 560, at, at + .18, g); o.frequency.exponentialRampToValueAtTime(1300, at + .06); },
    tick(at) { I.noise(at, .025, 'highpass', 4000, .3); },
    chime(at) { [72, 79, 84].forEach((m, i) => I.bell(at + i * .06, m, 1.3)); },
    whoosh(at, dur = .45) { const f = I.noise(at, dur * .55, 'bandpass', 380, .3, dur * .45); f.Q.value = 1.3; f.frequency.exponentialRampToValueAtTime(4200, at + dur * .7); },
    rise(at, dur = 1.2) { const f = I.noise(at, .2, 'bandpass', 260, .2, dur); f.Q.value = 2; f.frequency.exponentialRampToValueAtTime(6000, at + dur); },
    hit(at) { I.kick(at, 1.1); I.noise(at, .45, 'lowpass', 600, .28); },
    success(at) { [[72, 0], [76, .08], [79, .16], [84, .24]].forEach(([m, d]) => I.pluck(at + d, m, 1.5)); },
    type(at, dur = .6) { for (let k = 0; k < dur / .065; k++) I.noise(at + k * .065 + (k * 37 % 7) * .004, .018, 'highpass', 2600 + (k * 53 % 5) * 400, .1); },
  };
  function musicEvents(M, t0, t1, emit) {
    if (!M || !M.sections || !M.sections.length) return;
    const e = BEAT / 2, per = M.sections.reduce((s, x) => s + (x.bars || 4) * 8, 0), vol = M.volume ?? 1;
    for (let i = Math.max(0, Math.floor(t0 / e)); i * e <= t1; i++) {
      const at = i * e; if (at <= t0) continue;
      let k = i % per, sec = M.sections[0];
      for (const s of M.sections) { if (k < (s.bars || 4) * 8) { sec = s; break; } k -= (s.bars || 4) * 8; }
      const p = k % 8, bar = Math.floor(k / 8), chords = sec.chords && sec.chords.length ? sec.chords : ['Am'];
      const ch = chord(chords[bar % chords.length]), v = vol * (sec.volume ?? 1), b = sec.beat || 'none';
      if (p === 0) emit(at, (a) => I.pad(a, ch, e * 8, v));
      if (b !== 'none' && (p === 0 || p === 3 || p === 4 || (b === 'drive' && p === 6))) emit(at, (a) => I.bass(a, ch[0] - 12, e * 1.6, v));
      if (sec.arp !== false) emit(at, (a) => I.pluck(a, ch[[0, 1, 2, 3 % ch.length, 2, 1, 2, 3 % ch.length][p]] + 12, .7 * v));
      if (b === 'drive') { if (p % 2 === 0) emit(at, (a) => I.kick(a, v)); if (p === 2 || p === 6) emit(at, (a) => I.clap(a, v)); emit(at, (a) => I.hat(a, (p % 2 ? .9 : .45) * v, p === 7)); }
      if (b === 'half') { if (p === 0) emit(at, (a) => I.kick(a, .9 * v)); if (p === 4) emit(at, (a) => I.snare(a, .8 * v)); if (p % 2 === 0) emit(at, (a) => I.hat(a, .5 * v)); }
      if (b === 'soft') { if (p === 0 || p === 4) emit(at, (a) => I.kick(a, .6 * v)); if (p % 2) emit(at, (a) => I.hat(a, .5 * v)); }
    }
  }
  let CUES = [];
  function soundEvents(t0, t1, emit) {
    if (F.music !== null) musicEvents(F.music, t0, t1, emit);
    for (const c of CUES) if (c.at > t0 && c.at <= t1 && SFX[c.sound]) emit(c.at, (a) => { const was = A.target; A.target = A.sfx; try { SFX[c.sound](a, c.dur); } finally { A.target = was; } });
  }
  function autoCues() {
    const out = [], SOUND = { punch: 'hit', flash: 'hit', whip: 'whoosh', wipe: 'whoosh', zoom: 'whoosh', cut: 'tick' };
    SCENES.forEach((S, i) => {
      if (i > 0) { const snd = SOUND[S.cut] || 'tick'; out.push({ at: Math.max(.01, S.start - (snd === 'whoosh' ? .12 : 0)), sound: snd }); }
      if (S.type === 'words') { const n = (S.words || []).length || 1; for (let k = 1; k < n; k++) out.push({ at: S.start + k * S.dur / n, sound: 'tick' }); }
      if (S.type === 'list') (S.items || []).forEach((_, k) => out.push({ at: S.start + BEAT * .5 + k * BEAT / 2, sound: 'pop' }));
      if (S.type === 'chat' || S.type === 'code') out.push({ at: S.start + .3, sound: 'type', dur: Math.min(1, S.dur * .3) });
      if (S.type === 'logo' || S.type === 'outro') out.push({ at: S.start + .3, sound: 'chime' });
    });
    return out;
  }

  // The whole soundtrack, rendered offline (for a headless export).
  async function audioWav(sr = 44100) {
    const OAC = window.OfflineAudioContext || window.webkitOfflineAudioContext;
    const c = new OAC(2, Math.ceil(sr * TOTAL), sr), saved = { ...A };
    try {
      A.ctx = c; A.noise = noiseFor(c);
      const comp = c.createDynamicsCompressor(); comp.threshold.value = -16; comp.ratio.value = 4; comp.connect(c.destination);
      A.out = c.createGain(); A.out.gain.value = .7; A.out.connect(comp);
      A.bus = c.createGain(); A.bus.connect(A.out); A.sfx = c.createGain(); A.sfx.gain.value = .55; A.sfx.connect(A.bus);
      fades(A.bus.gain, 0, 0, TOTAL);
      soundEvents(-1e-4, TOTAL, (at, play) => play(at));
      const buf = await c.startRendering();
      const ch = [buf.getChannelData(0), buf.getChannelData(1)], n = buf.length, dv = new DataView(new ArrayBuffer(44 + n * 4));
      const str = (o, s) => [...s].forEach((x, i) => dv.setUint8(o + i, x.charCodeAt(0)));
      str(0, 'RIFF'); dv.setUint32(4, 36 + n * 4, true); str(8, 'WAVEfmt '); dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 2, true);
      dv.setUint32(24, sr, true); dv.setUint32(28, sr * 4, true); dv.setUint16(32, 4, true); dv.setUint16(34, 16, true); str(36, 'data'); dv.setUint32(40, n * 4, true);
      for (let i = 0, o = 44; i < n; i++) for (const d of ch) { dv.setInt16(o, Math.max(-1, Math.min(1, d[i])) * 32767, true); o += 2; }
      return new Uint8Array(dv.buffer);
    } finally { Object.assign(A, saved); }
  }

  // ── Page: play bar, keyboard, Save video ──────────────────────────────────
  const CSS = `:root{--accent:#8e95e1}*{box-sizing:border-box}html,body{margin:0;height:100%;background:#000;color:#ececf1;font:14px/1.4 "Segoe UI",system-ui,sans-serif;overflow:hidden}
#stage{position:absolute;inset:0;display:grid;place-items:center}canvas{display:block;background:#0b0b10}
#bar{position:absolute;left:50%;bottom:14px;transform:translateX(-50%);width:min(720px,calc(100vw - 28px));display:flex;align-items:center;gap:10px;padding:8px 12px;border-radius:14px;background:rgba(20,20,26,.82);backdrop-filter:blur(12px);border:1px solid rgba(255,255,255,.08);transition:opacity .35s cubic-bezier(.2,.8,.2,1),transform .35s cubic-bezier(.2,.8,.2,1)}
body.idle #bar{opacity:0;transform:translate(-50%,8px);pointer-events:none}button{all:unset;cursor:pointer;display:grid;place-items:center;min-width:30px;height:30px;padding:0 8px;border-radius:8px;color:#ececf1}
button:hover{background:rgba(255,255,255,.08)}button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}#save{background:var(--accent);color:#0b0b10;font-weight:600}#save:disabled{opacity:.6;cursor:default}
input[type=range]{flex:1;accent-color:var(--accent)}#time{font-variant-numeric:tabular-nums;opacity:.75;min-width:84px;text-align:right}
#rec{position:absolute;top:14px;left:50%;transform:translateX(-50%);padding:6px 12px;border-radius:999px;background:rgba(20,20,26,.85);display:none;gap:8px;align-items:center}#rec.on{display:flex}
#rec i{width:8px;height:8px;border-radius:50%;background:#ff5a5f;animation:blink 1s steps(1) infinite}@keyframes blink{50%{opacity:0}}`;
  const ICON = {
    play: '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><path d="M7 4.6v14.8a1 1 0 0 0 1.5.86l12-7.4a1 1 0 0 0 0-1.72l-12-7.4A1 1 0 0 0 7 4.6z"/></svg>',
    pause: '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor"><rect x="5.5" y="4" width="4.5" height="16" rx="1.2"/><rect x="14" y="4" width="4.5" height="16" rx="1.2"/></svg>',
    on: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg>',
    off: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="m16 9.5 5 5M21 9.5l-5 5"/></svg>',
  };

  // ── The film as written, made usable ──────────────────────────────────────
  // A model writes it, and small ones put a line of text where a list belongs. Each of these was a black film
  // (2026-12-22: 28 kinds of trouble in 515 made-up films).
  const isObj = (v) => !!v && typeof v === 'object' && !Array.isArray(v);
  const words = (v) => (v == null || typeof v === 'object' || typeof v === 'boolean' ? '' : String(v));
  const said = (v) => (isObj(v) ? words(v.text ?? v.title ?? v.label ?? v.name ?? v.word) : words(v));
  const listOf = (v, split) => (Array.isArray(v) ? v : typeof v === 'string' ? v.split(split) : v == null ? [] : isObj(v) ? Object.values(v) : [v]);
  const plus = (v, or) => (Number(v) > 0 && Number.isFinite(Number(v)) ? Number(v) : or);
  function isColour(v) {
    try { document.createElement('canvas').getContext('2d').createLinearGradient(0, 0, 1, 1).addColorStop(0, v); return true; } catch { return false; }
  }
  function tidy(S) {
    const out = isObj(S) ? { ...S } : { type: 'hook', text: words(S) };
    for (const k of ['text', 'kicker', 'sub', 'caption', 'title', 'app', 'label', 'name', 'line', 'url', 'placeholder']) if (k in out) out[k] = said(out[k]);
    if (typeof out.draw !== 'function') delete out.draw;
    if (!Number.isFinite(out.push)) delete out.push;
    out.size = plus(out.size, 0);
    if (!out.draw && (!R[out.type] || R[out.type] === R.title)) out.text = out.text || out.title || out.name || out.caption || '';
    if (out.type === 'words') out.words = (out.words === undefined ? [out.text] : listOf(out.words, /\s+/)).map(said).filter(Boolean).slice(0, 12);
    if (out.type === 'list') out.items = listOf(out.items, '\n').map(said).filter(Boolean).slice(0, 12);
    if (out.type === 'cards') out.items = listOf(out.items, '\n').map((it) => (isObj(it) ? { title: said(it.title ?? it.name ?? it.label), text: said(it.text ?? it.description) } : { title: words(it), text: '' }))
      .filter((it) => it.title || it.text).slice(0, 4);
    if (out.type === 'code') out.lines = listOf(out.lines, '\n').map(said);
    if (out.type === 'stat') out.value = said(out.value ?? out.text);
    if (out.type === 'split') for (const k of ['left', 'right']) out[k] = isObj(out[k]) ? { label: said(out[k].label), title: said(out[k].title), text: said(out[k].text) } : { title: words(out[k]) };
    if (out.type === 'chat') out.messages = listOf(out.messages, '\n').map((m, i) => (isObj(m)
      ? { from: /^(ai|assistant|bot|model|primnox)$/i.test(m.from ?? m.role) || (out.app && m.from === out.app) ? 'ai' : 'you', text: said(m.text ?? m.content) }
      : { from: i % 2 ? 'ai' : 'you', text: words(m) })).filter((m) => m.text);
    return out;
  }
  /** Seconds a scene needs to show all it has: a chat cut off before its reply says nothing. */
  function needs(S) {
    if (S.draw) return 0;
    if (S.type === 'words') return S.words.length * BEAT / 2;
    if (S.type === 'list' || S.type === 'cards') return BEAT * .5 + S.items.length * BEAT / 2 + .6;
    if (S.type === 'code') return .2 + S.lines.reduce((sum, l) => sum + (/^[>$]\s/.test(l) ? Math.max(.25, l.length / 40) + .12 : .1 + BEAT / 4), 0) + .5;
    if (S.type === 'chat') return .3 + S.messages.reduce((sum, m) => sum + .2 + (m.from === 'ai' ? Math.max(.4, m.text.split(' ').length / 13) : Math.max(.35, m.text.length / 48)), 0) + .3;
    return 0;
  }

  function build(spec) {
    F = isObj(spec) ? { ...spec } : {};
    [W, H] = SIZES[F.format] || SIZES.landscape;
    BEAT = 60 / Math.max(60, Math.min(180, plus(F.bpm, 124)));
    for (const [k, v] of Object.entries(isObj(F.colors) ? F.colors : {})) if (k in BASE && isColour(v)) BASE[k] = v;
    C = { ...BASE };
    if (F.music === false) F.music = null;
    if (F.music !== null) {
      const parts = Array.isArray(F.music?.sections) ? F.music.sections.filter(isObj) : [];
      F.music = { ...(isObj(F.music) ? F.music : {}), sections: parts.length ? parts.map((x) => ({ ...x, bars: Math.round(plus(x.bars, 4)) || 1, chords: listOf(x.chords, /[\s,|]+/).map(words).filter(Boolean) }))
        : [{ bars: 8, chords: ['Am7', 'Fmaj7', 'C', 'G'], beat: 'drive' }] };
    }
    F.cues = Array.isArray(F.cues) ? F.cues.filter((c) => isObj(c) && Number.isFinite(c.at)) : [];
    const cuts = Array.isArray(F.cuts) && F.cuts.some((c) => c in CUT_LEN) ? F.cuts.filter((c) => c in CUT_LEN) : CUTS;
    let at = 0;
    SCENES = (Array.isArray(F.scenes) ? F.scenes : []).filter((S) => S != null && S !== '').map((raw, i) => {
      const S = tidy(raw);
      const asked = plus(S.beats, plus(S.dur, 0) / BEAT) || Math.max(4, S.type === 'words' ? S.words.length : 0);
      const dur = Math.max(1, asked, Math.ceil(needs(S) / BEAT - .01)) * BEAT;                // whole beats, so what follows still lands on one
      const cut = i === 0 ? 'cut' : S.cut in CUT_LEN ? S.cut : cuts[(i - 1) % cuts.length];
      const out = { ...S, start: at, dur, cut }; at += dur; return out;
    });
    if (!SCENES.length) SCENES = [{ type: 'title', text: 'Add scenes', start: 0, dur: 4 * BEAT, cut: 'cut' }];
    TOTAL = at || 4 * BEAT;
    CUES = F.sfx === false ? F.cues : autoCues().concat(F.cues);
  }

  function film(spec) {
    if (!document.body) { document.addEventListener('DOMContentLoaded', () => film(spec)); return; }
    build(spec);
    const title = words(F.title); if (title) document.title = title;
    const headless = /render/.test(location.hash);
    const style = document.createElement('style'); style.textContent = CSS; document.head.appendChild(style);
    document.body.insertAdjacentHTML('beforeend', `<div id="stage"><canvas id="c" width="${W}" height="${H}"></canvas></div>`);
    main = document.getElementById('c');
    // Not in the markup above: a quote in the title ended the label there, and the rest became attributes.
    main.setAttribute('aria-label', title || 'Animation'); ctx = main.getContext('2d');
    off = document.createElement('canvas'); off.width = W; off.height = H;
    const fitCanvas = () => { const s = Math.min(innerWidth / W, innerHeight / H); main.style.width = W * s + 'px'; main.style.height = H * s + 'px'; };
    fitCanvas(); addEventListener('resize', fitCanvas);
    if (headless) { render(0); return; }

    document.body.insertAdjacentHTML('beforeend', `<div id="rec" role="status"><i></i><span>Recording</span></div>
<div id="bar"><button id="play" aria-label="Pause"></button><input id="seek" type="range" min="0" max="1000" value="0" aria-label="Position">
<span id="time">0.0 / 0.0s</span><button id="snd" aria-label="Sound"></button><button id="save">Save video</button></div>`);
    const $ = (id) => document.getElementById(id), play = $('play'), seek = $('seek'), time = $('time'), save = $('save'), snd = $('snd');
    let t = 0, playing = !matchMedia('(prefers-reduced-motion: reduce)').matches, last = performance.now(), recording = false, shown = '';
    const hasSound = !!(F.music || CUES.length);
    if (!hasSound) snd.remove();
    function sync() {
      seek.value = Math.round(t / TOTAL * 1000); time.textContent = `${t.toFixed(1)} / ${TOTAL.toFixed(1)}s`;
      const state = `${playing || recording}${audioLive()}`; if (state === shown) return; shown = state;
      play.innerHTML = playing || recording ? ICON.pause : ICON.play; play.setAttribute('aria-label', playing ? 'Pause' : 'Play');
      if (hasSound) { snd.innerHTML = audioLive() ? ICON.on : ICON.off; snd.setAttribute('aria-label', audioLive() ? 'Mute' : 'Sound on'); }
    }
    function frame(now) {
      const dt = Math.min(.1, (now - last) / 1000); last = now;
      if (playing && !recording) { t += dt; if (t >= TOTAL) { t = 0; audioStop(); } }
      if (hasSound) { if (playing || recording) { audioStart(t); audioTick(t); } else audioStop(); }
      render(t); sync(); requestAnimationFrame(frame);
    }
    if (hasSound) {
      addEventListener('pointerdown', () => audioUnlock(), true); addEventListener('keydown', () => audioUnlock(), true);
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
    let idle; addEventListener('pointermove', () => { document.body.classList.remove('idle'); clearTimeout(idle); idle = setTimeout(() => !recording && document.body.classList.add('idle'), 2200); });

    // Save video: plays it once in real time while recording the canvas and the
    // sound, then hands the file to Primnox (the page can't download or reach the network).
    save.onclick = async () => {
      if (recording || !window.MediaRecorder) return;
      if (hasSound) { await audioUnlock(); audioStop(); }
      const withSound = hasSound && audioLive();
      const tracks = main.captureStream(60).getVideoTracks().concat(withSound ? A.rec.stream.getAudioTracks() : []);
      const type = (withSound ? ['video/mp4;codecs=avc1.640028,mp4a.40.2', 'video/mp4', 'video/webm;codecs=vp9,opus', 'video/webm']
                              : ['video/mp4;codecs=avc1.640028', 'video/mp4', 'video/webm;codecs=vp9', 'video/webm']).find((m) => MediaRecorder.isTypeSupported(m));
      const rec = new MediaRecorder(new MediaStream(tracks), { mimeType: type, videoBitsPerSecond: 12e6, audioBitsPerSecond: 192e3 });
      const chunks = []; rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
      t = 0; recording = true; save.disabled = true; $('rec').classList.add('on');
      const done = new Promise((r) => (rec.onstop = r));
      rec.start(250);
      const start = performance.now();
      await new Promise((resolve) => { (function step(now) {
        t = Math.min(TOTAL, (now - start) / 1000); $('rec').lastChild.textContent = `Recording ${t.toFixed(1)} / ${TOTAL.toFixed(1)}s`;
        if (t < TOTAL) requestAnimationFrame(step); else resolve();
      })(start); });
      await new Promise((r) => setTimeout(r, 120)); rec.stop(); await done; audioStop();
      parent.postMessage({ pnxVideo: new Blob(chunks, { type: rec.mimeType.split(';')[0] }), name: document.title }, '*');
      recording = false; save.disabled = false; $('rec').classList.remove('on'); t = 0;
    };
  }

  const Motion = {
    film, render: (t) => render(t), audioWav,
    get total() { return TOTAL; }, get beat() { return BEAT; }, get W() { return W; }, get H() { return H; },
    get C() { return C; }, get ctx() { return ctx; },
    scenes: () => SCENES.map(({ type, start, dur, cut }) => ({ type, start, dur, cut })),
    text, wrap, fit, reveal, box, glow, dot, ring, mark, cursor, windowFrame, measure,
    clamp, lerp, easeOut, easeIn, easeInOut, expo, back, spring, appear, pulse, inverse,
  };
  window.Motion = Motion;
})();
