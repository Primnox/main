"""What the browser beside a Code session (browser.py) runs in a page to read it, find things on it and aim at them.

It runs in a world of its own next to the page's scripts: they can't see it, change it, or answer for it.
Every control gets a number that stays its own for as long as the page does, so that "[5 button "Save"]"
read a moment ago is still what a click on 5 means."""

SCRIPT = r"""(() => {
if (globalThis.__p) return;
const ids = new WeakMap(), byId = new Map();
let next = 0, moved = 0;
new MutationObserver(l => { moved += l.length; }).observe(document, {subtree: true, childList: true, characterData: true, attributes: true,
  attributeFilter: ['class', 'hidden', 'disabled', 'open', 'value', 'checked', 'aria-expanded', 'aria-hidden', 'src', 'href']});
const clip = (t, n = 90) => { t = (t || '').replace(/\s+/g, ' ').trim(); return t.length > n ? t.slice(0, n - 1) + '…' : t; };
const ROLES = new Set(['button', 'link', 'checkbox', 'radio', 'tab', 'menuitem', 'menuitemcheckbox', 'menuitemradio', 'switch', 'option', 'combobox', 'textbox', 'searchbox', 'slider', 'spinbutton', 'treeitem']);
const SKIP = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'HEAD', 'META', 'LINK', 'TITLE', 'OPTION', 'DATALIST', 'SOURCE', 'TRACK']);
const tag = e => e.tagName.toUpperCase();
const style = e => e.ownerDocument.defaultView.getComputedStyle(e);
const shown = e => !e.checkVisibility || e.checkVisibility({checkVisibilityCSS: true});
const secret = e => tag(e) === 'INPUT' && (e.type === 'password' || /\b(cc-[a-z-]+|one-time-code|current-password|new-password)\b/.test(e.autocomplete || ''));
const boxed = e => { const r = e.getBoundingClientRect(); return r.width > 3 && r.height > 3 && shown(e) && +style(e).opacity > .05; };
const numberOf = e => { let n = ids.get(e); if (!n) { ids.set(e, n = ++next); byId.set(n, e); } return n; };
const role = e => {
  const t = tag(e), said = (e.getAttribute('role') || '').trim().split(/\s+/)[0];
  if (t === 'INPUT') { const k = e.type; if (k === 'hidden') return null;
    return k === 'checkbox' || k === 'radio' ? k : /^(button|submit|reset|image)$/.test(k) ? 'button' : k === 'file' ? 'file' : k === 'range' ? 'slider' : 'text box'; }
  if (t === 'TEXTAREA') return 'text box';
  if (t === 'SELECT') return 'list';
  if (ROLES.has(said)) return said === 'textbox' || said === 'searchbox' || said === 'spinbutton' ? 'text box' : said;
  if (t === 'A' && e.hasAttribute('href')) return 'link';
  if (t === 'BUTTON' || t === 'SUMMARY') return 'button';
  if (e.isContentEditable && !(e.parentElement && e.parentElement.isContentEditable)) return 'text box';
  // A tick box drawn by its label, the real one hidden behind it.
  if (t === 'LABEL' && e.control && /^(checkbox|radio)$/.test(e.control.type || '') && !boxed(e.control)) return e.control.type;
  if (e.hasAttribute('onclick') || +e.getAttribute('tabindex') >= 0 && e.hasAttribute('tabindex')) return 'clickable';
  if (style(e).cursor === 'pointer' && !(e.parentElement && style(e.parentElement).cursor === 'pointer') && t !== 'LABEL' && t !== 'BODY' && t !== 'HTML') return 'clickable';
  return null;
};
// A label's own words, without those of the list or box inside it.
const labelled = l => { let t = ''; const go = x => { if (x.nodeType === 3) t += x.data + ' '; else if (x.nodeType === 1 && !/^(SELECT|TEXTAREA|INPUT|SCRIPT|STYLE)$/.test(tag(x)) && shown(x)) x.childNodes.forEach(go); }; if (l) l.childNodes.forEach(go); return t; };
// Whole when it is read (each line of a video's transcript is a button), short where it is only named.
const name = (e, most = 90) => {
  const by = (e.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean).map(i => e.getRootNode().getElementById?.(i)?.innerText || '').join(' ');
  const t = tag(e), k = (e.type || '').toLowerCase();
  if (by.trim()) return clip(by, most);
  if (e.getAttribute('aria-label')) return clip(e.getAttribute('aria-label'), most);
  if (t === 'INPUT' && /^(button|submit|reset)$/.test(k)) return clip(e.value || k);
  if (t === 'INPUT' || t === 'SELECT' || t === 'TEXTAREA') return clip(labelled(e.labels?.[0]).trim() || e.placeholder || e.title || e.name || e.alt);
  return clip(e.isContentEditable ? e.title || e.getAttribute('data-placeholder') : e.innerText || e.querySelector('img[alt]')?.alt || e.querySelector('svg title')?.textContent || e.title, most);
};
const said = e => {
  const r = role(e), c = tag(e) === 'LABEL' ? e.control : e, more = [];
  if (r === 'text box') { const v = secret(e) ? (e.value ? '•••' : '') : e.isContentEditable ? e.innerText : e.value ?? ''; if (v) more.push('= "' + clip(v, 160) + '"'); }
  if (tag(e) === 'SELECT') { const all = [...e.options].map(o => clip(o.label, 40)); more.push('= "' + [...e.selectedOptions].map(o => clip(o.label, 40)).join(', ') + '" of ' + all.slice(0, 14).join(' / ') + (all.length > 14 ? ' and ' + (all.length - 14) + ' more' : '')); }
  if (r === 'slider') more.push('= ' + (e.value ?? e.getAttribute('aria-valuenow')) + (e.min || e.max ? ' (' + e.min + ' to ' + e.max + ')' : ''));
  if (c.checked === true || e.getAttribute('aria-checked') === 'true') more.push('checked');
  if (e.getAttribute('aria-selected') === 'true' || e.getAttribute('aria-current') && e.getAttribute('aria-current') !== 'false' || e.getAttribute('aria-pressed') === 'true') more.push('chosen');
  const ex = tag(e) === 'SUMMARY' ? String(!!e.parentElement?.open) : e.getAttribute('aria-expanded'); if (ex) more.push(ex === 'true' ? 'open' : 'closed');
  if (c.required) more.push('required');
  if (c.disabled || e.getAttribute('aria-disabled') === 'true') more.push('switched off');
  if (e.getAttribute('aria-invalid') === 'true' || c.matches?.(':user-invalid')) more.push('not accepted' + (c.validationMessage ? ': ' + clip(c.validationMessage) : ''));
  const n = name(e, 400);
  return '[' + numberOf(e) + ' ' + (r === 'clickable' && !n ? 'clickable area' : r) + (n ? ' "' + n.replace(/"/g, "'") + '"' : '') + (more.length ? ' ' + more.join(', ') : '') + ']';
};
// Where a video is. Not of one that only decorates the page, over and over: it would read differently each time.
const plays = e => /^(VIDEO|AUDIO)$/.test(tag(e));
const clock = s => { s = Math.floor(s || 0); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60; return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(s % 60).padStart(2, '0'); };
const playing = e => !e.currentSrc && !e.srcObject ? ', empty' : e.loop && e.muted ? ', over and over' :
  ' at ' + clock(e.currentTime) + (Number.isFinite(e.duration) ? ' of ' + clock(e.duration) : e.duration === Infinity ? ', live' : '') + (e.ended ? ', ended' : e.paused ? ', paused' : ', playing');
const read = () => {
  const lines = []; let cur = '', left = 14000, mute = false;
  const line = (before = '') => { const t = cur.replace(/\s+/g, ' ').replace(/^[\s|]+|[\s|]+$/g, '').trim(); cur = ''; if (t && t !== '-' && lines.length < 2500) lines.push(before + t); };
  const kids = e => { for (const k of e.shadowRoot ? e.shadowRoot.childNodes : tag(e) === 'SLOT' && e.assignedNodes().length ? e.assignedNodes() : e.childNodes) walk(k); };
  const walk = x => {
    if (x.nodeType === 3) { if (!mute) cur += x.data; return; }
    if (x.nodeType !== 1 || --left < 0) return;
    const t = tag(x);
    if (SKIP.has(t) || !shown(x)) return;
    if (t === 'BR' || t === 'HR') return line();
    if (t === 'SVG') { const s = x.getAttribute('aria-label') || x.querySelector('title')?.textContent; if (s) cur += ' (picture: ' + clip(s) + ') '; return; }
    if (t === 'IMG') { if (x.alt) cur += ' (picture: ' + clip(x.alt) + ') '; return; }
    if (t === 'CANVAS') { cur += ' (a drawing, seen only in a picture) '; return; }
    if (plays(x)) { const n = clip(x.getAttribute('aria-label') || x.title); cur += ' [' + numberOf(x) + ' ' + t.toLowerCase() + (n ? ' "' + n.replace(/"/g, "'") + '"' : '') + playing(x) + '] '; return; }
    if (t === 'IFRAME' || t === 'FRAME') { let d = null; try { d = x.contentDocument; } catch {}
      line(); if (d && d.body) { kids(d.body); line(); } else if (boxed(x)) { let h = ''; try { h = new URL(x.src).host; } catch {} lines.push('(a part from ' + (h || 'another site') + ' that can only be seen in a picture)'); } return; }
    const r = role(x);
    if (r && r !== 'clickable') { const own = r !== 'link' && !x.closest('tr,li'); if (own) line(); cur += ' ' + said(x) + ' '; if (own) line(); return; }
    // Its words are the name of what it labels, and stand there.
    if (t === 'LABEL' && x.control && boxed(x.control) && !mute) { mute = true; kids(x); mute = false; return; }
    if (r) { const many = x.querySelector('a[href],button,input,select,textarea,[role=button]') || (x.innerText || '').length > 90;
      if (!many) { cur += ' ' + said(x) + ' '; return; }
      // Only what says it takes a click: a box that merely has the pointer is one on every card of a long list.
      if (x.hasAttribute('onclick') || x.hasAttribute('tabindex')) cur += ' [' + numberOf(x) + ' clickable area] '; }
    const h = /^H[1-6]$/.test(t) ? '#'.repeat(+t[1]) + ' ' : '', d = style(x).display, block = h || !/^(inline|contents|table-cell)/.test(d);
    if (block) line();
    if (t === 'DIALOG' || /^(alert)?dialog$/.test(x.getAttribute('role') || '')) lines.push('(a dialog is open' + (name(x) && x.getAttribute('aria-label') ? ': ' + name(x) : '') + ')');
    if (t === 'LI') cur += '- ';
    kids(x);
    if (t === 'TD' || t === 'TH') cur += ' | ';
    if (block) line(h);
  };
  if (document.body) kids(document.body);
  line();
  const s = document.scrollingElement || document.documentElement, f = document.activeElement;
  return {title: clip(document.title, 200), url: location.href, lines, at: Math.round(s.scrollTop), tall: s.scrollHeight, high: innerHeight,
    status: performance.getEntriesByType('navigation')[0]?.responseStatus || 0, focus: f && ids.get(f) || null, cut: left < 0 || lines.length >= 2500};
};
const under = (d, x, y) => { let h = d.elementFromPoint(x, y); while (h && h.shadowRoot) { const i = h.shadowRoot.elementFromPoint(x, y); if (!i || i === h) break; h = i; } return h; };
const holds = (e, h) => { for (let p = h; p; p = p.parentNode || p.host) if (p === e) return true; return false; };
const short = h => { const n = clip(h.getAttribute('aria-label') || h.innerText, 50); return '<' + h.tagName.toLowerCase() + (h.id ? '#' + h.id : '') + '>' + (n ? ' "' + n + '"' : ''); };
const aim = n => {
  const e = byId.get(n);
  if (!e || !e.isConnected) return {gone: true};
  const c = tag(e) === 'LABEL' && e.control || e, w = {name: name(e), role: role(e) || 'element', kind: (c.type || '').toLowerCase(), tag: tag(e), secret: secret(c),
    off: !!c.disabled || e.getAttribute('aria-disabled') === 'true', editable: role(e) === 'text box' && !c.readOnly};
  if (w.off) return w;
  e.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
  const d = e.ownerDocument, v = d.defaultView, r = [...e.getClientRects()].sort((a, b) => b.width * b.height - a.width * a.height)[0];
  if (!r || r.width < 1 || r.height < 1) return {...w, hidden: true};
  let spot = null, over = null;
  for (const [fx, fy] of [[.5, .5], [.2, .5], [.8, .5], [.5, .2], [.5, .8]]) {
    const x = r.left + r.width * fx, y = r.top + r.height * fy;
    if (x < 0 || y < 0 || x > v.innerWidth || y > v.innerHeight) continue;
    const h = under(d, x, y);
    if (h && (holds(e, h) || holds(h, e) || h.closest?.('label')?.control === e)) { spot = [x, y]; break; }
    over ??= h;
  }
  if (!spot) return {...w, covered: over ? short(over) : 'something'};
  let [x, y] = spot;
  for (let q = v; q !== q.parent; q = q.parent) { const f = q.frameElement; if (!f) break; const b = f.getBoundingClientRect(); x += b.left + f.clientLeft; y += b.top + f.clientTop; }
  return {...w, x, y};
};
const named = t => {
  const want = clip(t, 200).toLowerCase(), all = [];
  for (const [n, e] of byId) if (e.isConnected && shown(e)) all.push([n, name(e).toLowerCase(), e]);
  const hit = f => all.filter(([, s]) => s && f(s)), got = [s => s === want, s => s.startsWith(want), s => s.includes(want)].map(hit).find(l => l.length) || [];
  return got.slice(0, 8).map(([n, , e]) => [n, said(e)]);
};
const tell = (e, ...what) => what.forEach(k => e.dispatchEvent(new Event(k, {bubbles: true})));
const ready = n => { const e = byId.get(n); e.focus(); if (e.isContentEditable) { const s = e.ownerDocument.getSelection(); s.selectAllChildren(e); } else e.select?.(); };
// Pickers whose text can't be typed: the value is set as a person's pick would set it, so that React hears of it too.
const fill = (n, v) => { const e = byId.get(n); e.focus(); Object.getOwnPropertyDescriptor(e.ownerDocument.defaultView.HTMLInputElement.prototype, 'value').set.call(e, v); tell(e, 'input', 'change'); return e.value; };
const choose = (n, t) => { const e = byId.get(n), all = [...e.options], w = clip(t, 200).toLowerCase(), of = o => [clip(o.label, 200).toLowerCase(), o.value.toLowerCase()];
  const o = all.find(o => of(o).includes(w)) || all.find(o => of(o)[0].includes(w)); if (!o || o.disabled) return all.map(o => clip(o.label, 40)).slice(0, 40);
  e.focus(); if (e.multiple) o.selected = !o.selected; else e.value = o.value, o.selected = true; tell(e, 'input', 'change'); return true; };
const at = (x, y) => { const h = under(document, x, y); if (!h) return {cursor: 'default'};
  const c = getComputedStyle(h).cursor, s = h.closest?.('select'), text = c === 'auto' && [...h.childNodes].some(k => k.nodeType === 3 && k.data.trim());
  if (!s || s.disabled || s.multiple || s.size > 1) return {cursor: c === 'auto' ? (role(h) === 'text box' || text ? 'text' : 'default') : c};
  const r = s.getBoundingClientRect();
  return {cursor: 'default', menu: {on: numberOf(s), x: r.left, y: r.bottom, width: r.width, options: [...s.options].slice(0, 500).map(o => ({label: clip(o.label, 200), value: o.index, chosen: o.selected, off: o.disabled}))}}; };
const pick = (n, i) => { const e = byId.get(n); if (!e?.isConnected) return; e.focus(); e.selectedIndex = i; tell(e, 'input', 'change'); };
const copied = () => { const f = document.activeElement; if (f && 'selectionStart' in f && f.selectionStart !== null && !secret(f)) return f.value.slice(f.selectionStart, f.selectionEnd); return String(getSelection()); };
// ── A video, watched and listened to (watching.py) ──
// The one `n` is, or holds; else the one that plays, or the largest.
const film = n => {
  const e = byId.get(n), all = [...byId].filter(([, v]) => v.isConnected && plays(v)), own = e && all.find(([, v]) => v === e || holds(e, v));
  if (own) return own[0];
  const big = v => { const r = v.getBoundingClientRect(); return r.width * r.height; }, on = v => !v.paused && !v.loop;
  return all.sort(([, a], [, b]) => !!(b.currentSrc || b.srcObject) - !!(a.currentSrc || a.srcObject) || on(b) - on(a) || big(b) - big(a))[0]?.[0] || 0;
};
const filmed = n => { const e = byId.get(n); if (!e?.isConnected) return null;
  return {at: e.currentTime, long: Number.isFinite(e.duration) ? e.duration : 0, live: e.duration === Infinity, paused: e.paused, over: e.ended, seeking: e.seeking, ready: e.readyState,
    wrong: e.error ? e.error.message || 'error ' + e.error.code : '', locked: !!e.mediaKeys, empty: !e.currentSrc && !e.srcObject, wide: e.videoWidth || 0, high: e.videoHeight || 0,
    rate: e.playbackRate, muted: e.muted, ad: !!e.closest('.ad-showing'), url: location.href}; };
const roll = (n, rate) => { const e = byId.get(n); e.muted = false; e.playbackRate = rate; e.play().catch(() => {}); };
const rest = (n, was) => { const e = byId.get(n); if (!e) return; e.playbackRate = was.rate; e.muted = was.muted; if (was.paused || was.over) e.pause(); else e.play().catch(() => {}); };
const seek = (n, t) => { byId.get(n).currentTime = t; };
// Its picture as it is, without the buttons over it. '' for one from another address, which only a picture of the page shows.
const shot = (n, most) => { const e = byId.get(n), c = document.createElement('canvas'), k = Math.min(1, most / (e.videoWidth || 1)); c.width = e.videoWidth * k; c.height = e.videoHeight * k;
  try { c.getContext('2d').drawImage(e, 0, 0, c.width, c.height); return c.toDataURL('image/jpeg', .85).split(',')[1] || ''; } catch { return ''; } };
// What it looks like in 32 by 18 greys: enough to tell when another picture has come.
const gist = n => { const c = document.createElement('canvas'), out = []; c.width = 32; c.height = 18;
  try { const g = c.getContext('2d', {willReadFrequently: true}); g.drawImage(byId.get(n), 0, 0, 32, 18); const d = g.getImageData(0, 0, 32, 18).data;
    for (let i = 0; i < d.length; i += 4) out.push(Math.round(d[i] * .3 + d[i + 1] * .59 + d[i + 2] * .11)); } catch {} return out; };
const frame = n => { const e = byId.get(n); e.scrollIntoView({block: 'center', behavior: 'instant'}); const r = e.getBoundingClientRect(); let x = r.left, y = r.top;
  for (let q = e.ownerDocument.defaultView; q !== q.parent; q = q.parent) { const f = q.frameElement; if (!f) break; const b = f.getBoundingClientRect(); x += b.left + f.clientLeft; y += b.top + f.clientTop; }
  return {x: x + scrollX, y: y + scrollY, width: r.width, height: r.height}; };
const captions = n => [...byId.get(n).textTracks].map((t, i) => ({i, kind: t.kind, called: t.label || t.language, on: t.mode === 'showing'})).filter(t => /^(captions|subtitles)$/.test(t.kind));
const cues = (n, i) => { const t = byId.get(n).textTracks[i]; if (t.mode === 'disabled') t.mode = 'hidden'; return [...t.cues || []].slice(0, 9000).map(c => [c.startTime, c.endTime, c.text || '']); };
// Its sound, 16,000 samples a second, in pieces that are taken away as it plays. What is missing while it loads or stands still is left out.
// One stream to a video, for good: a second one, made after the video has ended once, stays silent (Chromium, 2026-12-29).
let ear = null; const streams = new WeakMap();
const hush = () => { if (!ear) return; ear.from?.disconnect(); ear.node.disconnect(); ear.stream.onaddtrack = null; ear.c.close(); ear = null; };
const hear = n => { hush(); const e = byId.get(n); let stream; try { stream = streams.get(e) || e.captureStream(); streams.set(e, stream); } catch (x) { return x.name; }
  const c = new AudioContext({sampleRate: 16000}), node = c.createScriptProcessor(4096, 1, 1), me = ear = {c, node, stream, from: null, got: [], when: []};
  node.onaudioprocess = v => { if (e.paused && !e.ended || e.seeking || e.readyState < 2) return; const f = v.inputBuffer.getChannelData(0), s = new Int16Array(f.length);
    for (let k = 0; k < f.length; k++) s[k] = Math.max(-1, Math.min(1, f[k])) * 32767; me.got.push(s); me.when.push(e.currentTime); };
  // A seek or an advertisement can give it new tracks.
  const join = () => { const t = stream.getAudioTracks().filter(t => t.readyState === 'live'); if (!t.length) return; me.from?.disconnect(); me.from = c.createMediaStreamSource(new MediaStream(t)); me.from.connect(node); };
  stream.onaddtrack = join; join(); node.connect(c.destination); c.resume(); return ''; };
const heard = () => { if (!ear) return null; const got = ear.got.splice(0), when = ear.when.splice(0), all = new Uint8Array(got.length * 8192); got.forEach((s, i) => all.set(new Uint8Array(s.buffer), i * 8192));
  let t = ''; for (let k = 0; k < all.length; k += 32768) t += String.fromCharCode(...all.subarray(k, k + 32768)); return {sound: btoa(t), when, tracks: !!ear.from, on: ear.c.state === 'running'}; };
const words = () => document.body?.innerText || '';
const called = n => { const e = byId.get(n); return e ? name(e) || role(e) || '' : ''; };
const inSecret = () => { let f = document.activeElement; while (f?.shadowRoot?.activeElement) f = f.shadowRoot.activeElement; return !!f && secret(f); };
globalThis.__p = {read, aim, called, inSecret, named, ready, fill, choose, at, pick, copied, words, film, filmed, roll, rest, seek, shot, gist, frame, captions, cues, hear, heard, hush, moved: () => moved, to: (x, y) => scrollTo({left: x, top: y, behavior: 'instant'})};
})()"""
