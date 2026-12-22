// Primnox deck kit: the model writes what each slide says, the kit lays it out.
//
// Why it exists (2026-12-20): with the bare pptx skill, a deck from DeepSeek Flash was 13
// slides of 71 text boxes, 5 shapes, no chart and no picture, in Cambria and Calibri. The
// skill was written for a model that renders its slides and looks at them; here nothing
// renders and the model cannot see, so it placed every box blind and played safe. The kit
// takes the placing away: a slide is a type and its words, and the geometry, the type
// sizes that fit, the colours and the motif are decided here, the same on every slide.
//
//   const { buildDeck } = require("./pptx_skill/scripts/kit.js");
//   buildDeck({ file: "deck.pptx", theme: "primnox", title: "Why bees matter", slides: [
//     { type: "cover", title: "Why bees matter", subtitle: "...", kicker: "Biology club" },
//     { type: "stats", title: "...", items: [{ value: "75%", label: "..." }] },
//   ] }).then((r) => console.log(r.report));
//
// The default theme is Primnox's own look (DESIGN.md, "The desk"): black slides, solid tiles
// in teal, periwinkle, bone, amber and clay with ink on them, big bold type, no gradient,
// border or shadow. A theme can also be one of the plain ones in THEMES, or an object made
// from what the user described (see customTheme below).
"use strict";

const pptxgen = require("pptxgenjs");
const path = require("path");
const { applyTheme } = require(path.join(__dirname, "apply_theme.js"));

// ── Themes ──────────────────────────────────────────────────────────────────────
// bg/ink: the slide and its text. muted: secondary text. faint: captions, rules.
// plane: a quiet card on the slide. tiles: solid fills, each with `on`, the text on it.
// head/body/display: fonts that ship with Windows and Office, so the deck looks the same
// on the person's PC as it was laid out. radius: tile corners, inches.
const INK = "0C0C14";
const DESK = [
	{ fill: "3FB8AE", on: INK }, // teal
	{ fill: "8E95E1", on: INK }, // periwinkle
	{ fill: "E4E2DC", on: INK }, // bone
	{ fill: "E0A85C", on: INK }, // amber
	{ fill: "D9826C", on: INK }, // clay
];
const THEMES = {
	primnox: {
		name: "Primnox", dark: true, bg: "000000", ink: "F2F2F5", muted: "C8C8D0", faint: "8A8A96", plane: "181818", rule: "2A2A30",
		tiles: DESK, head: "Segoe UI", display: "Segoe UI Black", body: "Segoe UI", radius: 0.28, tight: -1.2,
	},
	"primnox-light": {
		name: "Primnox Light", dark: false, bg: "FFFFFF", ink: INK, muted: "3D3D48", faint: "6B6B78", plane: "F3F2EE", rule: "E2E0DA",
		tiles: DESK, head: "Segoe UI", display: "Segoe UI Black", body: "Segoe UI", radius: 0.28, tight: -1.2,
	},
	paper: {
		name: "Paper", dark: false, bg: "FBFAF7", ink: "1B1B1F", muted: "46464F", faint: "77777F", plane: "F0EEE8", rule: "DDDAD2",
		tiles: [{ fill: "1B1B1F", on: "FBFAF7" }, { fill: "B4472F", on: "FFFFFF" }, { fill: "DCD6C8", on: "1B1B1F" }, { fill: "5B6B54", on: "FFFFFF" }],
		head: "Georgia", display: "Georgia", body: "Segoe UI", radius: 0.06, tight: 0,
	},
	boardroom: {
		name: "Boardroom", dark: false, bg: "FFFFFF", ink: "14213D", muted: "3C4A66", faint: "6B7690", plane: "EEF1F6", rule: "D8DDE7",
		tiles: [{ fill: "14213D", on: "FFFFFF" }, { fill: "2F6FD6", on: "FFFFFF" }, { fill: "DCE5F5", on: "14213D" }, { fill: "F2A541", on: "14213D" }],
		head: "Segoe UI Semibold", display: "Segoe UI Semibold", body: "Segoe UI", radius: 0.1, tight: -0.4,
	},
	midnight: {
		name: "Midnight", dark: true, bg: "0E1424", ink: "F1F3F8", muted: "C3C9D8", faint: "8790A6", plane: "18203A", rule: "28314F",
		tiles: [{ fill: "F2C14E", on: "0E1424" }, { fill: "7FB2F0", on: "0E1424" }, { fill: "F28F6B", on: "0E1424" }, { fill: "9AD1B5", on: "0E1424" }],
		head: "Bahnschrift", display: "Bahnschrift SemiBold", body: "Segoe UI", radius: 0.18, tight: -0.6,
	},
	mono: {
		name: "Mono", dark: false, bg: "FFFFFF", ink: "111111", muted: "444444", faint: "777777", plane: "F2F2F2", rule: "E0E0E0",
		tiles: [{ fill: "111111", on: "FFFFFF" }, { fill: "E8E8E8", on: "111111" }, { fill: "FF4F1F", on: "111111" }],
		head: "Segoe UI Black", display: "Segoe UI Black", body: "Segoe UI", radius: 0, tight: -1,
	},
};

const hex = (c, what) => {
	const v = String(c || "").replace(/^#/, "").toUpperCase();
	if (!/^[0-9A-F]{6}$/.test(v)) throw new Error(`${what} is ${JSON.stringify(c)}; give six hex digits like "3FB8AE".`);
	return v;
};
const lum = (h) => {
	const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
	return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
const mix = (a, b, t) => [0, 2, 4].map((i) => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - t) + parseInt(b.slice(i, i + 2), 16) * t).toString(16).padStart(2, "0")).join("").toUpperCase();

// A theme from what the user described: { bg, ink, accents: ["hex", ...], head?, body?, radius? }.
// Everything else is worked out so text stays readable: muted and faint are mixed from ink toward
// bg, and the text on each tile is whichever of ink or bg reads better on it.
function customTheme(t) {
	const bg = hex(t.bg, "theme.bg");
	const ink = hex(t.ink || (lum(bg) > 0.4 ? "111111" : "F4F4F6"), "theme.ink");
	const accents = (t.accents || t.colors || []).map((c, i) => hex(c, `theme.accents[${i}]`));
	if (!accents.length) throw new Error('theme.accents needs at least one colour, e.g. accents: ["3FB8AE", "E0A85C"].');
	const dark = lum(bg) < 0.25;
	return {
		name: String(t.name || "Custom").slice(0, 40), dark, bg, ink,
		muted: mix(ink, bg, 0.22), faint: mix(ink, bg, 0.45), plane: mix(bg, ink, dark ? 0.09 : 0.05), rule: mix(bg, ink, 0.14),
		tiles: accents.map((fill) => ({ fill, on: contrast(fill, ink) >= contrast(fill, bg) ? ink : bg })),
		head: t.head || t.headFont || "Segoe UI", display: t.display || t.head || t.headFont || "Segoe UI Black", body: t.body || t.bodyFont || "Segoe UI",
		radius: typeof t.radius === "number" ? Math.max(0, Math.min(0.5, t.radius)) : 0.2, tight: typeof t.tight === "number" ? t.tight : -0.6,
	};
}

// Secondary text is pulled toward the ink until it reads at 4.5:1 on the slide: Primnox's
// deck review measured the first light themes' footers at 4.3:1 and 3.4:1.
function readable(c, bg, ink) {
	let v = c;
	for (let i = 0; i < 12 && contrast(v, bg) < 4.6; i++) v = mix(v, ink, 0.15);
	return v;
}

function resolveTheme(theme) {
	let T;
	if (theme && typeof theme === "object") T = customTheme(theme);
	else {
		const key = String(theme || "primnox").toLowerCase().replace(/\s+/g, "-");
		if (!THEMES[key]) throw new Error(`No theme ${JSON.stringify(theme)}. Use one of ${Object.keys(THEMES).join(", ")}, or an object { bg, ink, accents: [...] } made from what the user described.`);
		T = THEMES[key];
	}
	return { ...T, muted: readable(T.muted, T.bg, T.ink), faint: readable(T.faint, T.bg, T.ink) };
}

// ── Fitting text ────────────────────────────────────────────────────────────────
// Nothing here can render, so text is measured with per-character widths (em) close to
// Segoe UI's. Bold is ~6% wider, Black ~14%, Georgia ~8%. Each box is filled at the largest
// size whose wrapped lines fit, never below its floor; past the floor the kit says so, and
// the words have to be cut.
const NARROW = "iljtf.,:;'!|()[] ";
const WIDE = "mwMW@%";
function emWidth(ch) {
	if (ch === " ") return 0.27;
	if (NARROW.includes(ch)) return 0.3;
	if (WIDE.includes(ch)) return 0.86;
	if (/[A-Z]/.test(ch)) return 0.64;
	if (/[0-9]/.test(ch)) return 0.56;
	if (/[a-z]/.test(ch)) return 0.52;
	if (/[\u0900-\u097F\u4E00-\u9FFF]/.test(ch)) return 0.95;
	return 0.6;
}
function fontFactor(face, bold) {
	const f = String(face || "").toLowerCase();
	let k = f.includes("black") ? 1.14 : f.includes("georgia") ? (bold ? 1.14 : 1.08) : f.includes("bahnschrift") ? 0.92 : 1;
	if (bold && !f.includes("black")) k *= 1.06;
	return k;
}
function linesFor(text, sizePt, widthIn, face, bold, tightPt = 0) {
	const k = fontFactor(face, bold);
	const max = widthIn * 72;
	let lines = 0;
	for (const para of String(text).split("\n")) {
		let line = 0;
		lines += 1;
		for (const word of para.split(/\s+/).filter(Boolean)) {
			const w = [...word].reduce((s, ch) => s + emWidth(ch) * sizePt * k + tightPt, 0);
			const space = 0.27 * sizePt * k;
			if (line > 0 && line + space + w > max) { lines += 1; line = w; }
			else line += (line > 0 ? space : 0) + w;
			while (line > max) { lines += 1; line -= max; } // a word longer than the line breaks
		}
	}
	return lines;
}
// A line's height is written in points and measured with the same number. "98%" means 98% of the font's own
// line, which is 1.33 times the letter for Segoe UI and 1.2 for others, while this counted 1.04: a title that
// "fits" stood over the label above it, or ran off the top of the slide (2026-12-22).
const LINE = 1.2;
const pitch = (size, leading) => Math.round(size * leading * LINE * 10) / 10;
// `spare`: the share of the width counted on. A heading's wide face is missing on a phone, a Mac or in Google
// Slides, and what stands in for it can take a line more.
function fit(text, given, { max, min, face, bold, leading = 1.12, tight = 0, oneLine = false, spare = 1 }) {
	const box = { ...given, w: given.w * spare };
	// A big number reads as one thing: "30 fps" on two lines does not. Prefer the largest
	// size that keeps it on one line (with 8% to spare), and only then let it wrap.
	if (oneLine && !String(text).includes("\n")) {
		for (let s = max; s >= min; s -= s > 28 ? 2 : 1) {
			if (linesFor(text, s, box.w * 0.92, face, bold, tight) === 1 && pitch(s, leading) <= box.h * 72) return { size: s, fits: true, lines: 1 };
		}
	}
	for (let s = max; s >= min; s -= s > 28 ? 2 : 1) {
		const n = linesFor(text, s, box.w, face, bold, tight);
		if (n * pitch(s, leading) <= box.h * 72) return { size: s, fits: true, lines: n };
	}
	return { size: min, fits: false, lines: linesFor(text, min, box.w, face, bold, tight) };
}

// ── The deck ────────────────────────────────────────────────────────────────────
const W = 13.333, H = 7.5, M = 0.7; // LAYOUT_WIDE, margin

function hash(s) { let h = 2166136261; for (const c of String(s)) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }

class Kit {
	constructor(pres, T) {
		this.pres = pres; this.T = T; this.notes = []; this.tileAt = 0; this.n = 0;
	}
	warn(msg) { this.notes.push(`slide ${this.n}: ${msg}`); }
	tile(i) { return this.T.tiles[((i % this.T.tiles.length) + this.T.tiles.length) % this.T.tiles.length]; }
	nextTile() { return this.tile(this.tileAt++); }

	text(slide, str, box, o) {
		if (str === undefined || str === null || str === "") return null;
		const s = String(str);
		const face = o.face || this.T.body;
		const f = fit(s, box, { max: o.max, min: o.min, face, bold: o.bold, leading: o.leading || 1.12, tight: o.tight || 0, oneLine: o.oneLine, spare: o.valign === "bottom" && o.name === "title" ? 0.9 : 1 });
		if (!f.fits) this.warn(`"${s.slice(0, 48)}${s.length > 48 ? "…" : ""}" is too long for its place even at ${o.min}pt; cut it to about ${Math.max(8, Math.round(s.length * 0.7))} characters or split the slide.`);
		slide.addText(s, {
			x: box.x, y: box.y, w: box.w, h: box.h, fontFace: face, fontSize: f.size, bold: !!o.bold, italic: !!o.italic,
			color: o.color || this.T.ink, align: o.align || "left", valign: o.valign || "top", margin: 0, isTextBox: true,
			lineSpacing: pitch(f.size, o.leading || 1.12), charSpacing: o.tight || undefined, paraSpaceAfter: o.after || 0,
			objectName: o.name,
		});
		return f;
	}
	rect(slide, box, fill, radius = this.T.radius, name) {
		const shape = radius > 0 ? this.pres.shapes.ROUNDED_RECTANGLE : this.pres.shapes.RECTANGLE;
		slide.addShape(shape, { x: box.x, y: box.y, w: box.w, h: box.h, fill: { color: fill }, line: { type: "none" }, rectRadius: radius > 0 ? Math.min(radius, box.w / 2, box.h / 2) : undefined, objectName: name });
	}
	// The desk's drawing: ink only, faint lines behind, solid shapes, and one heavy line.
	// Grown from the words, so the same slide always gets the same drawing.
	drawing(slide, box, seed, ink) {
		const r = hash(seed);
		// Everything, the heavy line included (it reaches 1.05 R from the centre), stays inside the box.
		const R = Math.min(box.w / 2.5, box.h / 2.3) * 0.92;
		const spanX = box.w - 2.2 * R, spanY = box.h - 2.1 * R;
		const cx = box.x + 1.1 * R + spanX * (0.3 + ((r & 255) / 255) * 0.4), cy = box.y + 1.05 * R + spanY * (0.3 + (((r >> 8) & 255) / 255) * 0.4);
		for (let i = 0; i < 3; i++) {
			const rr = R * (1 - i * 0.26);
			slide.addShape(this.pres.shapes.OVAL, { x: cx - rr, y: cy - rr, w: rr * 2, h: rr * 2, fill: { type: "none" }, line: { color: ink, width: 1.25, transparency: 55 } });
		}
		const n = 2 + (r % 3);
		for (let i = 0; i < n; i++) {
			const a = ((r >> (4 + i * 5)) % 360) * Math.PI / 180, d = R * (0.4 + i * 0.2), s = 0.16 + ((r >> (10 + i)) & 3) * 0.06;
			slide.addShape(this.pres.shapes.OVAL, { x: cx + Math.cos(a) * d - s / 2, y: cy + Math.sin(a) * d - s / 2, w: s, h: s, fill: { color: ink }, line: { type: "none" } });
		}
		const flip = (r >> 20) & 1;
		slide.addShape(this.pres.shapes.LINE, { x: cx - R * 1.05, y: cy - R * 0.55, w: R * 2.1, h: R * 1.1, flipV: !!flip, line: { color: ink, width: 7, cap: "round" } });
	}
	footer(slide, deckTitle) {
		slide.addText(deckTitle || "", { x: M, y: H - 0.48, w: 8, h: 0.3, fontFace: this.T.body, fontSize: 10, color: this.T.faint, margin: 0, isTextBox: true });
		slide.addText(String(this.n), { x: W - M - 1, y: H - 0.48, w: 1, h: 0.3, fontFace: this.T.body, fontSize: 10, color: this.T.faint, align: "right", margin: 0, isTextBox: true });
	}
	title(slide, t, o = {}) {
		const box = { x: M, y: o.y || 0.6, w: o.w || W - 2 * M, h: o.h || 1.25 };
		return this.text(slide, t, box, { face: this.T.head, bold: true, max: o.max || 40, min: 26, tight: this.T.tight, color: o.color, valign: "bottom", name: "title", leading: 1.02 });
	}
	kicker(slide, t, box, color) {
		if (!t) return;
		slide.addText(String(t).toUpperCase(), { x: box.x, y: box.y, w: box.w, h: 0.32, fontFace: this.T.body, fontSize: 12, bold: true, color: color || this.T.faint, charSpacing: 2, margin: 0, isTextBox: true });
	}
	// A list of points, each its own paragraph with a dot of the given colour.
	points(slide, items, box, o = {}) {
		const list = (items || []).map(String).filter(Boolean);
		if (!list.length) return;
		const joined = list.join("\n");
		const f = fit(joined, { ...box, w: box.w - 0.1 }, { max: o.max || 22, min: 14, face: this.T.body, leading: 1.18 });
		const gap = Math.round(f.size * 0.55);
		const fitsWithGaps = f.lines * pitch(f.size, 1.18) + gap * (list.length - 1) <= box.h * 72;
		const size = fitsWithGaps ? f.size : Math.max(14, f.size - 2);
		if (!f.fits || !fitsWithGaps && size === 14) this.warn(`${list.length} points are too many words for one slide; keep each to about 12 words or split the slide.`);
		slide.addText(list.map((t, i) => ({ text: t, options: { bullet: { code: "25CF", indent: Math.round(size * 1.1) }, color: o.color || this.T.ink, breakLine: i < list.length - 1, paraSpaceAfter: i < list.length - 1 ? gap : 0 } })), {
			x: box.x, y: box.y, w: box.w, h: box.h, fontFace: this.T.body, fontSize: size, valign: "top", margin: 0, isTextBox: true, lineSpacing: pitch(size, 1.18), objectName: "points",
		});
	}
}

// ── Slide types ────────────────────────────────────────────────────────────────
const TYPES = {
	cover(k, s, d) {
		const T = k.T, t = k.nextTile();
		const right = { x: W * 0.56, y: M, w: W * 0.44 - M, h: H - 2 * M };
		k.rect(s, right, t.fill, T.radius * 2, "cover tile");
		k.drawing(s, right, d.title, t.on);
		// At the top, not on the title: the title stands on its last line and grows upward, and where the
		// theme's font is missing (a phone, a Mac, Google Slides) it takes a line more than was measured.
		k.kicker(s, d.kicker, { x: M, y: M, w: W * 0.5 - M }, T.faint);
		k.text(s, d.title, { x: M, y: 1.8, w: W * 0.5 - M, h: 3.4 }, { face: T.display, bold: true, max: 66, min: 36, tight: T.tight * 1.5, valign: "bottom", leading: 0.98, name: "title" });
		k.text(s, d.subtitle, { x: M, y: 5.35, w: W * 0.48 - M, h: 1.2 }, { max: 20, min: 14, color: T.muted, name: "subtitle" });
	},
	section(k, s, d) {
		const T = k.T, t = k.nextTile();
		s.background = { color: t.fill };
		k.drawing(s, { x: W * 0.55, y: 0.6, w: W * 0.4, h: H - 1.2 }, d.title, t.on);
		if (d.number !== undefined) s.addText(String(d.number).padStart(2, "0"), { x: M, y: M, w: 3, h: 0.9, fontFace: T.display, fontSize: 54, bold: true, color: t.on, margin: 0, isTextBox: true });
		k.text(s, d.title, { x: M, y: 2.4, w: W * 0.52, h: 2.8 }, { face: T.display, bold: true, max: 60, min: 34, tight: T.tight * 1.5, color: t.on, valign: "bottom", leading: 0.98, name: "title" });
		k.text(s, d.subtitle, { x: M, y: 5.4, w: W * 0.5, h: 1 }, { max: 20, min: 14, color: t.on, name: "subtitle" });
		return { plain: true };
	},
	statement(k, s, d) {
		const T = k.T;
		k.kicker(s, d.kicker, { x: M, y: M, w: 8 });
		k.text(s, d.text || d.title, { x: M, y: 1.5, w: W - 2 * M - 1.2, h: 4.6 }, { face: T.display, bold: true, max: 54, min: 28, tight: T.tight * 1.3, valign: "middle", leading: 1.02, name: "statement" });
		k.text(s, d.subtitle, { x: M, y: 6.05, w: W - 2 * M, h: 0.7 }, { max: 18, min: 13, color: T.muted });
	},
	stats(k, s, d) {
		const T = k.T;
		k.title(s, d.title);
		const items = (d.items || d.stats || []).slice(0, 4);
		if ((d.items || d.stats || []).length > 4) k.warn("stats shows up to 4 numbers; the rest were left out.");
		const gap = 0.3, w = (W - 2 * M - gap * (items.length - 1)) / Math.max(1, items.length), y = 2.25, h = H - y - 0.95;
		items.forEach((it, i) => {
			const t = k.tile(k.tileAt + i), box = { x: M + i * (w + gap), y, w, h };
			k.rect(s, box, t.fill, T.radius, `stat ${i + 1}`);
			k.text(s, it.value, { x: box.x + 0.35, y: box.y + 0.35, w: w - 0.7, h: h * 0.48 }, { face: T.display, bold: true, max: items.length > 2 ? 72 : 96, min: 32, tight: T.tight * 1.6, color: t.on, valign: "top", leading: 0.95, oneLine: true });
			k.text(s, it.label, { x: box.x + 0.35, y: box.y + h * 0.55, w: w - 0.7, h: h * 0.42 - 0.25 }, { max: 20, min: 13, color: t.on, valign: "bottom" });
		});
		k.tileAt += items.length;
	},
	points(k, s, d) {
		const T = k.T;
		k.title(s, d.title, { w: d.aside ? W * 0.58 - M : undefined });
		const hasAside = d.aside && (d.aside.value || d.aside.text);
		const body = { x: M, y: 2.2, w: hasAside ? W * 0.58 - M : W - 2 * M - 1.5, h: H - 2.2 - 0.95 };
		k.points(s, d.points || d.bullets, body);
		if (hasAside) {
			const t = k.nextTile(), box = { x: W * 0.62, y: 1.0, w: W * 0.38 - M, h: H - 1.95 };
			k.rect(s, box, t.fill, T.radius, "aside");
			if (d.aside.value) k.text(s, d.aside.value, { x: box.x + 0.4, y: box.y + 0.45, w: box.w - 0.8, h: box.h * 0.45 }, { face: T.display, bold: true, max: 88, min: 32, tight: T.tight * 1.6, color: t.on, leading: 0.95, oneLine: true });
			else k.drawing(s, { x: box.x, y: box.y, w: box.w, h: box.h * 0.6 }, d.title, t.on);
			k.text(s, d.aside.label || d.aside.text, { x: box.x + 0.4, y: box.y + box.h * 0.55, w: box.w - 0.8, h: box.h * 0.45 - 0.4 }, { max: 20, min: 13, color: t.on, valign: "bottom" });
		}
	},
	cards(k, s, d) {
		const T = k.T;
		k.title(s, d.title);
		const cards = (d.cards || d.items || []).slice(0, 6);
		if ((d.cards || d.items || []).length > 6) k.warn("cards shows up to 6; the rest were left out.");
		const n = cards.length, cols = n <= 3 ? n : n === 4 ? 2 : 3, rows = Math.ceil(n / cols);
		const gap = 0.28, top = 2.2, w = (W - 2 * M - gap * (cols - 1)) / cols, h = (H - top - 0.95 - gap * (rows - 1)) / rows;
		cards.forEach((c, i) => {
			const t = k.tile(k.tileAt + i), x = M + (i % cols) * (w + gap), y = top + Math.floor(i / cols) * (h + gap);
			k.rect(s, { x, y, w, h }, t.fill, T.radius, `card ${i + 1}`);
			const pad = 0.32, headH = Math.min(1.0, h * 0.38);
			k.text(s, c.title, { x: x + pad, y: y + pad, w: w - 2 * pad, h: headH }, { face: T.head, bold: true, max: 24, min: 15, tight: T.tight * 0.6, color: t.on, leading: 1.04 });
			k.text(s, c.text, { x: x + pad, y: y + pad + headH + 0.08, w: w - 2 * pad, h: h - headH - 2 * pad - 0.08 }, { max: 16, min: 12, color: t.on });
		});
		k.tileAt += n;
	},
	steps(k, s, d) {
		const T = k.T;
		k.title(s, d.title);
		const steps = (d.steps || d.items || []).slice(0, 5);
		if ((d.steps || d.items || []).length > 5) k.warn("steps shows up to 5; split a longer process over two slides.");
		const n = steps.length, gap = 0.22, top = 2.25, w = (W - 2 * M - gap * (n - 1)) / Math.max(1, n);
		const tileH = 2.55, textTop = top + tileH + 0.25, textH = H - textTop - 0.75;
		steps.forEach((st, i) => {
			const t = k.tile(k.tileAt + i), x = M + i * (w + gap);
			k.rect(s, { x, y: top, w, h: tileH }, t.fill, T.radius, `step ${i + 1}`);
			s.addText(String(i + 1).padStart(2, "0"), { x: x + 0.28, y: top + 0.22, w: w - 0.56, h: 0.8, fontFace: T.display, fontSize: 36, bold: true, color: t.on, margin: 0, isTextBox: true, charSpacing: T.tight });
			k.text(s, st.title, { x: x + 0.28, y: top + 1.15, w: w - 0.56, h: tileH - 1.4 }, { face: T.head, bold: true, max: 22, min: 14, tight: T.tight * 0.5, color: t.on, valign: "bottom", leading: 1.04 });
			k.text(s, st.text, { x, y: textTop, w, h: textH }, { max: 16, min: 12, color: T.muted });
		});
		k.tileAt += n;
	},
	timeline(k, s, d) {
		const T = k.T;
		k.title(s, d.title);
		const ev = (d.events || d.items || []).slice(0, 6);
		if ((d.events || d.items || []).length > 6) k.warn("timeline shows up to 6 events.");
		const n = ev.length, y = 3.55, w = (W - 2 * M) / Math.max(1, n);
		s.addShape(k.pres.shapes.LINE, { x: M, y, w: W - 2 * M, h: 0, line: { color: T.rule, width: 2 } });
		ev.forEach((e, i) => {
			const t = k.tile(k.tileAt + i), x = M + i * w;
			s.addShape(k.pres.shapes.OVAL, { x: x, y: y - 0.17, w: 0.34, h: 0.34, fill: { color: t.fill }, line: { type: "none" } });
			k.text(s, e.when, { x, y: 2.3, w: w - 0.2, h: 1.05 }, { face: T.display, bold: true, max: 32, min: 15, tight: T.tight, valign: "bottom", color: T.ink, oneLine: true });
			k.text(s, e.title, { x, y: y + 0.45, w: w - 0.25, h: 0.9 }, { face: T.head, bold: true, max: 22, min: 13, leading: 1.04 });
			k.text(s, e.text, { x, y: y + 1.4, w: w - 0.25, h: H - y - 2.15 }, { max: 17, min: 11, color: T.muted });
		});
		k.tileAt += n;
	},
	compare(k, s, d) {
		const T = k.T;
		k.title(s, d.title);
		const sides = [d.left || {}, d.right || {}], gap = 0.3, w = (W - 2 * M - gap) / 2, top = 2.2, h = H - top - 0.95;
		sides.forEach((side, i) => {
			const x = M + i * (w + gap);
			const t = i === 0 ? { fill: T.plane, on: T.ink } : k.nextTile();
			k.rect(s, { x, y: top, w, h }, t.fill, T.radius, i === 0 ? "left" : "right");
			k.text(s, side.title, { x: x + 0.4, y: top + 0.35, w: w - 0.8, h: 0.8 }, { face: T.head, bold: true, max: 26, min: 16, tight: T.tight * 0.6, color: t.on });
			const list = (side.points || []).map(String);
			if (list.length) k.points(s, list, { x: x + 0.4, y: top + 1.3, w: w - 0.8, h: h - 1.6 }, { color: t.on, max: 19 });
			else k.text(s, side.text, { x: x + 0.4, y: top + 1.3, w: w - 0.8, h: h - 1.6 }, { max: 19, min: 13, color: t.on });
		});
	},
	quote(k, s, d) {
		const T = k.T, t = k.nextTile();
		k.rect(s, { x: M, y: M, w: W - 2 * M, h: H - 2 * M }, t.fill, T.radius * 1.5, "quote tile");
		s.addText("\u201C", { x: M + 0.5, y: M + 0.15, w: 1.5, h: 1.6, fontFace: "Georgia", fontSize: 120, color: t.on, margin: 0, isTextBox: true });
		k.text(s, d.quote || d.text, { x: M + 0.6, y: M + 1.5, w: W - 2 * M - 1.6, h: 3.4 }, { face: T.head, bold: true, max: 40, min: 22, tight: T.tight * 0.8, color: t.on, leading: 1.08, name: "quote" });
		k.text(s, d.by ? `\u2014 ${d.by}` : "", { x: M + 0.6, y: H - M - 1.05, w: W - 2 * M - 1.2, h: 0.6 }, { max: 18, min: 13, color: t.on });
		return { plain: true };
	},
	chart(k, s, d) {
		const T = k.T;
		k.title(s, d.title, { w: d.takeaway ? W * 0.62 - M : undefined });
		const c = d.chart || d;
		const kind = String(c.kind || c.type || "bar").toLowerCase();
		const map = { bar: "BAR", column: "BAR", line: "LINE", area: "AREA", pie: "PIE", doughnut: "DOUGHNUT", donut: "DOUGHNUT" };
		const labels = (c.labels || []).map(String);
		const series = (c.series || [{ name: c.name || "Value", values: c.values || [] }]).map((x) => ({ name: String(x.name || "Value"), labels, values: (x.values || []).map(Number) }));
		const bad = series.find((x) => x.values.length !== labels.length || x.values.some((v) => !Number.isFinite(v)));
		if (bad) { k.warn(`chart series "${bad.name}" needs one number per label (${labels.length}).`); return; }
		const round = kind === "pie" || kind === "doughnut";
		const colors = T.tiles.map((x) => x.fill);
		const box = { x: M, y: 2.15, w: d.takeaway ? W * 0.6 - M : W - 2 * M, h: H - 2.15 - 0.85 };
		const axis = { catAxisLabelColor: T.muted, valAxisLabelColor: T.faint, catAxisLabelFontFace: T.body, valAxisLabelFontFace: T.body, catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, valGridLine: { color: T.rule, size: 0.75 }, catGridLine: { style: "none" }, catAxisLineShow: false, valAxisLineShow: false };
		s.addChart(k.pres.charts[map[kind] || "BAR"], series, {
			...box, chartColors: round || series.length > 1 ? colors : [colors[0]], barDir: kind === "bar" && labels.length > 6 ? "bar" : "col", barGapWidthPct: 60,
			showLegend: series.length > 1 || round, legendPos: round ? "r" : "b", legendColor: T.muted, legendFontFace: T.body, legendFontSize: 12,
			showValue: !round && labels.length <= 8 && series.length === 1, dataLabelColor: T.ink, dataLabelFontFace: T.body, dataLabelFontSize: 12, dataLabelPosition: "outEnd",
			showPercent: round, holeSize: 58, lineSize: 3, lineDataSymbol: "circle", lineDataSymbolSize: 8,
			dataBorder: { pt: 1, color: T.bg },
			...(round ? {} : axis), objectName: "chart",
		});
		if (d.takeaway) {
			const t = k.nextTile(), tb = { x: W * 0.63, y: 2.15, w: W * 0.37 - M, h: H - 2.15 - 0.85 };
			k.rect(s, tb, t.fill, T.radius, "takeaway");
			k.text(s, d.takeaway, { x: tb.x + 0.35, y: tb.y + 0.35, w: tb.w - 0.7, h: tb.h - 0.7 }, { face: T.head, bold: true, max: 30, min: 15, tight: T.tight * 0.6, color: t.on, valign: "bottom", leading: 1.06 });
		}
	},
	table(k, s, d) {
		const T = k.T;
		k.title(s, d.title);
		const rows = (d.rows || []).map((r) => r.map((c) => String(c ?? "")));
		if (!rows.length) return;
		const cols = Math.max(...rows.map((r) => r.length)), t = k.nextTile();
		const body = rows.map((r, i) => r.map((c) => ({ text: c, options: {
			bold: i === 0, color: i === 0 ? t.on : T.ink, fill: { color: i === 0 ? t.fill : i % 2 ? T.bg : T.plane }, fontFace: T.body,
			fontSize: rows.length > 9 || cols > 5 ? 12 : rows.length > 6 ? 15 : 18, margin: [6, 12, 6, 12], valign: "middle", border: [{ type: "none" }, { type: "none" }, { type: "none" }, { type: "none" }],
		} })));
		const rowH = Math.min(0.85, (H - 2.2 - 0.95) / rows.length);
		if (rows.length > 12) k.warn("a table over 12 rows does not fit one slide; split it or show the top rows.");
		s.addTable(body, { x: M, y: 2.2, w: W - 2 * M, colW: Array(cols).fill((W - 2 * M) / cols), rowH, autoPage: false });
	},
	closing(k, s, d) {
		const T = k.T, t = k.nextTile();
		s.background = { color: t.fill };
		k.drawing(s, { x: W * 0.58, y: 0.6, w: W * 0.38, h: H - 1.2 }, d.title, t.on);
		k.text(s, d.title, { x: M, y: 1.6, w: W * 0.55, h: 3.2 }, { face: T.display, bold: true, max: 64, min: 34, tight: T.tight * 1.5, color: t.on, valign: "bottom", leading: 0.98, name: "title" });
		k.text(s, d.text || d.subtitle, { x: M, y: 5.0, w: W * 0.5, h: 1.5 }, { max: 20, min: 14, color: t.on });
		return { plain: true };
	},
};
const ALIASES = { title: "cover", divider: "section", bullets: "points", list: "points", numbers: "stats", stat: "stats", grid: "cards", process: "steps", versus: "compare", vs: "compare", end: "closing", thanks: "closing" };

async function buildDeck(spec) {
	if (!spec || !Array.isArray(spec.slides) || !spec.slides.length) throw new Error("buildDeck needs { slides: [...] } with at least one slide.");
	const T = resolveTheme(spec.theme);
	const pres = new pptxgen();
	pres.layout = "LAYOUT_WIDE";
	pres.title = String(spec.title || "Deck").slice(0, 200);
	if (spec.author) pres.author = String(spec.author).slice(0, 100);
	pres.theme = { headFontFace: T.head, bodyFontFace: T.body };
	const k = new Kit(pres, T);
	const used = [];
	for (const d of spec.slides) {
		k.n += 1;
		const type = ALIASES[d.type] || d.type;
		const make = TYPES[type];
		if (!make) { k.warn(`there is no slide type ${JSON.stringify(d.type)}; use one of ${Object.keys(TYPES).join(", ")}.`); continue; }
		const slide = pres.addSlide();
		slide.background = { color: T.bg };
		const got = make(k, slide, d) || {};
		if (!got.plain && type !== "cover") k.footer(slide, spec.footer === undefined ? spec.title : spec.footer);
		if (d.notes) slide.addNotes(String(d.notes));
		used.push(type);
	}
	// Three of a kind in a row reads as a template.
	for (let i = 2; i < used.length; i++) if (used[i] === used[i - 1] && used[i] === used[i - 2]) { k.notes.push(`slides ${i - 1} to ${i + 1} are all "${used[i]}"; give the middle one another type.`); break; }
	const file = spec.file || "deck.pptx";
	await pres.writeFile({ fileName: file });
	const dk = T.dark ? T.bg : T.ink, lt = T.dark ? T.ink : T.bg;
	const acc = T.tiles.map((x) => x.fill);
	while (acc.length < 6) acc.push(acc[acc.length % T.tiles.length]);
	await applyTheme(file, { name: T.name, colors: { dk1: dk, lt1: lt, dk2: T.dark ? T.plane : T.muted, lt2: T.dark ? T.muted : T.plane, accent1: acc[0], accent2: acc[1], accent3: acc[2], accent4: acc[3], accent5: acc[4], accent6: acc[5], hlink: acc[0], folHlink: acc[1] } });
	const report = k.notes.length ? `${file}: ${used.length} slides. Put right before you answer:\n- ${k.notes.join("\n- ")}` : `${file}: ${used.length} slides, every text fits.`;
	return { file, slides: used.length, types: used, warnings: k.notes, report };
}

module.exports = { buildDeck, THEMES, TYPES: Object.keys(TYPES), customTheme, fit, linesFor };
