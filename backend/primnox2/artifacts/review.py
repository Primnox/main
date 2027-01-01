"""A look over what the model just made, before it says it is done.

The design skills end in a checklist, and a model can say it went through one without
doing it. What a machine can check is checked here instead: the page or file is read, and
what is wrong goes back in the tool's result, so it is fixed in the same turn.

Two rules keep this useful:
  - Say only what is certain. A note that is wrong teaches the model to ignore them all,
    so anything that needs taste stays in the skills.
  - Few, worst first. Six notes are acted on; thirty are not.

Never the reason something fails: any error in here means no notes.
"""
from __future__ import annotations

import logging
import math
import re
from html.parser import HTMLParser
from pathlib import Path

log = logging.getLogger("primnox2.artifacts.review")
MOST = 6
REVIEWED = {".pptx", ".xlsx", ".docx"}
MAX_BYTES = 20 * 1024 * 1024


# ── Colours ──────────────────────────────────────────────────────────────────
def _rgb(value: str) -> tuple[float, float, float] | None:
    v = value.strip().lower()
    if m := re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", v):
        h = m.group(1)
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    if m := re.fullmatch(r"rgb\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)\s*\)", v):
        return tuple(int(x) for x in m.groups())
    return {"white": (255, 255, 255), "black": (0, 0, 0)}.get(v)


def contrast(a: str, b: str) -> float | None:
    """WCAG contrast of two CSS colours, or None when either is not a plain colour."""
    x, y = _rgb(a), _rgb(b)
    if x is None or y is None:
        return None

    def light(c):
        parts = [v / 255 for v in c]
        parts = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in parts]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
    hi, lo = sorted((light(x), light(y)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# ── Pages ────────────────────────────────────────────────────────────────────
# Scripts Primnox swaps for its own offline copies (packages/ui artifactLibs.ts).
_KNOWN_SCRIPTS = ("cdn.tailwindcss.com", "cdn.jsdelivr.net/npm/chart.js", "cdn.jsdelivr.net/npm/d3", "unpkg.com/react",
                  "unpkg.com/react-dom", "unpkg.com/@babel/standalone", "primnox.tech/kit/motion", "primnox.tech/kit/looks")
# What `Looks` can do (skills/standout-looks/kit/looks.js); a test holds the two together.
_LOOKS = frozenset("ascii between blend drawing field figure glass ink inkOn machine material mix object pattern pixels play poster "
                   "rng run shader sketch sky smooth story write".split())
_EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000026FF\U00002705\U0000274C\U00002728\U0001F000-\U0001F2FF]")
_PX = re.compile(r"^(-?[\d.]+)(px|rem|em)$")


class _Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.css: list[str] = []
        self.js: list[str] = []
        self.words: list[str] = []
        self.remote: list[str] = []
        self.labels: set[str] = set()
        self.unlabelled: list[str] = []
        self.fields: list[tuple[str, str]] = []
        self.click_boxes = self.no_alt = self.dead_links = 0
        self.emoji_marks = 0
        self.viewport = self.title = False
        self._in: list[str] = []

    def handle_starttag(self, tag, attrs) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag not in ("input", "img", "br", "hr", "meta", "link", "source", "wbr"):
            self._in.append(tag)
        if tag == "meta" and a.get("name", "").lower() == "viewport":
            self.viewport = True
        if tag == "title":
            self.title = True
        if tag == "label" and a.get("for"):
            self.labels.add(a["for"])
        if tag in ("input", "select", "textarea") and a.get("type", "").lower() not in ("hidden", "submit", "button", "reset", "image"):
            named = a.get("aria-label") or a.get("aria-labelledby") or a.get("title") or "label" in self._in
            if not named:
                self.fields.append((a.get("id", ""), a.get("placeholder") or a.get("name") or a.get("id") or tag))
        if tag == "img" and "alt" not in a:
            self.no_alt += 1
        if tag in ("div", "span", "li", "td", "p") and "onclick" in a and a.get("role") not in ("button", "link", "tab", "menuitem"):
            self.click_boxes += 1
        if tag == "a" and a.get("href", "").strip() in ("#", "javascript:void(0)", "javascript:;") and "onclick" not in a and "id" not in a and "class" not in a:
            self.dead_links += 1
        for key in ("src", "href") if tag in ("script", "img", "link", "iframe", "source", "video", "audio") else ():
            url = a.get(key, "")
            if re.match(r"(?:https?:)?//", url) and not any(k in url for k in _KNOWN_SCRIPTS) and a.get("rel", "") not in ("canonical", "license", "author", "preconnect"):
                self.remote.append(url)
        if a.get("style"):
            self.css.append(f"[inline]{{{a['style']}}}")

    def handle_endtag(self, tag) -> None:
        if tag in self._in:
            while self._in and self._in.pop() != tag:
                pass

    def handle_data(self, data) -> None:
        here = self._in[-1] if self._in else ""
        if here == "style":
            self.css.append(data)
        elif here == "script":
            self.js.append(data)
        elif data.strip():
            self.words.append(data.strip())
            if _EMOJI.search(data) and any(t in ("button", "h1", "h2", "h3", "nav", "a", "label") for t in self._in):
                self.emoji_marks += 1


def _rules(css: str) -> list[tuple[str, dict[str, str]]]:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out = []
    for m in re.finditer(r"([^{};]+)\{([^{}]*)\}", css):
        body = {}
        for part in m.group(2).split(";"):
            k, sep, v = part.partition(":")
            if sep:
                body[k.strip().lower()] = re.sub(r"\s*!important$", "", v.strip())
        out.append((m.group(1).strip(), body))
    return out


def _px(value: str) -> float | None:
    m = _PX.match(value.strip().lower())
    return float(m.group(1)) * (1 if m.group(2) == "px" else 16) if m else None


def review_html(content: str) -> list[str]:
    page = _Page()
    page.feed(content)
    css, js = "\n".join(page.css), "\n".join(page.js)
    rules = _rules(css)
    tailwind = "cdn.tailwindcss.com" in content
    notes: list[str] = []

    # What stops it working comes before what it looks like.
    if page.remote:
        notes.append(f"It loads {page.remote[0][:90]}{f' and {len(page.remote) - 1} more' if len(page.remote) > 1 else ''} from the internet, "
                     "which is blocked here. Put it in the page, draw it with SVG or CSS, or leave it out.")
    if re.search(r"url\(\s*['\"]?https?:|@import\s+(?:url\()?['\"]?https?:", css):
        notes.append("The CSS loads a font or picture from the internet, which is blocked here. Use fonts already on the device.")
    if found := sorted(set(re.findall(r"(?<![\w.$])(?:window\.)?(alert|confirm|prompt)\s*\(", js + " ".join(re.findall(r'on\w+="([^"]*)"', content))))):
        if not re.search(rf"function\s+(?:{'|'.join(found)})\b|(?:const|let|var)\s+(?:{'|'.join(found)})\b", js):
            notes.append(f"{' and '.join(f'{f}()' for f in found)} does nothing in an artifact. Show the message or the question in the page.")
    if re.search(r"(?<![\w.])fetch\s*\(\s*['\"`]https?:|XMLHttpRequest|new WebSocket", js):
        notes.append("It asks the internet for data, which is blocked here. Work from data in the page, and say so if it is sample data.")
    # A model that half remembers the looks kit (skills/standout-looks) makes a call up, and that script stops there.
    if made_up := sorted({n for n in re.findall(r"(?<![\w.$])Looks\.([A-Za-z]\w*)\s*\(", js) if n not in _LOOKS}):
        notes.append(f"It calls {' and '.join(f'Looks.{n}()' for n in made_up)}, which the kit doesn't have, so that script stops there. "
                     f"It has {', '.join(sorted(_LOOKS))}.")
    if re.search(r"lorem ipsum|john doe|jane doe|your (?:text|content|title) here|\bTODO\b", " ".join(page.words), re.I):
        notes.append("It still has filler text. Write real words about the subject.")

    # Colours that can be worked out: a rule with both, with :root's variables filled in.
    names: dict[str, str] = {}
    for sel, body in rules:
        if re.search(r":root|^html$|^body$", sel):
            for k, v in body.items():
                if k.startswith("--"):
                    names.setdefault(k, v)

    def plain(v: str | None) -> str:
        for _ in range(4):
            v = re.sub(r"var\(\s*(--[\w-]+)\s*(?:,[^()]*)?\)", lambda m: names.get(m.group(1), ""), v or "")
        return (v or "").strip()

    page_bg = next((plain(b.get("background-color") or b.get("background")) for s, b in rules if re.search(r"(?:^|,)\s*(?:body|html)\s*(?:,|$)", s) and (b.get("background-color") or b.get("background"))), "")
    poor = []
    for sel, body in rules:
        if sel == "[inline]" or sel.startswith("@") or ":disabled" in sel or "::" in sel and "placeholder" not in sel:
            continue
        ink = plain(body.get("color"))
        ground = plain(body.get("background-color") or body.get("background"))
        if ink and not ground and re.fullmatch(r"body|html|p|small|footer|label|\.(?:muted|subtle|hint|caption|sub|meta|subtitle)", sel):
            ground = page_bg
        ratio = contrast(ink, ground) if ink and ground else None
        size = _px(body.get("font-size", "")) or 16
        if ratio is not None and ratio < (3 if size >= 24 else 4.5):
            poor.append((ratio, f"{sel[:40]} ({ink} on {ground}, {ratio:.1f}:1)"))
    if poor:
        poor.sort()
        notes.append(f"Text too faint to read: {'; '.join(p for _, p in poor[:3])}. Small text needs 4.5:1.")

    unnamed = [n for i, n in page.fields if not i or i not in page.labels]
    if unnamed:
        notes.append(f"{len(unnamed)} field{'s have' if len(unnamed) > 1 else ' has'} no label ({', '.join(unnamed[:3])}). Put a visible <label> with each; a placeholder disappears.")
    small = sorted({s for s in (_px(b.get("font-size", "")) for _, b in rules) if s and s < 12})
    if small:
        notes.append(f"Text at {small[0]:g}px is too small. Use 12px or more, 16px for reading.")
    if page.click_boxes:
        notes.append(f"{page.click_boxes} element{'s' if page.click_boxes > 1 else ''} that can be pressed {'are' if page.click_boxes > 1 else 'is'} not a button, so the keyboard can't reach {'them' if page.click_boxes > 1 else 'it'}. Use <button>.")
    if re.search(r"outline\s*:\s*(?:none|0)\b", css) and not re.search(r":focus(?:-visible|-within)?[^{]*\{[^}]*(?:outline\s*:\s*(?!none|0\b)|box-shadow|border)", css):
        notes.append("Focus outlines are removed with nothing in their place. Add a clear :focus-visible ring.")
    if not page.viewport:
        notes.append('It has no <meta name="viewport" content="width=device-width, initial-scale=1">, so a phone shows it tiny.')
    wide = [(s, _px(b[k])) for s, b in rules for k in ("width", "min-width") if k in b and (_px(b[k]) or 0) > 420 and "max-width" not in b and not s.startswith("@")]
    if wide and not tailwind:
        notes.append(f"{wide[0][0][:40]} is {wide[0][1]:g}px wide whatever the screen. Use max-width, so it fits a phone.")
    if page.no_alt:
        notes.append(f"{page.no_alt} picture{'s have' if page.no_alt > 1 else ' has'} no alt text.")

    looks = []
    if re.search(r"background-clip\s*:\s*text|bg-clip-text", content):
        looks.append("gradient text")
    for g in re.findall(r"(?:linear|radial|conic)-gradient\((?:[^()]|\([^()]*\))*\)", css):
        hues = [_hue(c) for c in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", plain(g))]
        if sum(h is not None and 235 <= h <= 335 for h in hues) >= 2 or (any(h is not None and 250 <= h <= 335 for h in hues) and any(h is not None and 195 <= h < 250 for h in hues)):
            looks.append("a purple gradient")
            break
    if re.search(r"from-(?:purple|indigo|violet|blue)-\d+[^\"']*\bto-(?:purple|pink|violet|fuchsia)-\d+", content):
        looks.append("a purple gradient")
    if page.emoji_marks >= 2:
        looks.append("emoji used as icons")
    if len(re.findall(r"border-left\s*:\s*[3-9]px\s+solid", css)) >= 1:
        looks.append("a coloured stripe down the side of cards")
    if "backdrop-filter" in css and css.count("backdrop-filter") >= 2:
        looks.append("glass panels")
    if looks:
        notes.append(f"It has the look every generated page has: {', '.join(dict.fromkeys(looks))}. Unless the user asked for that, choose something that belongs to the subject.")
    if re.search(r"animation[\w-]*\s*:[^;]*infinite", css) and "prefers-reduced-motion" not in css:
        notes.append("An animation loops forever with no prefers-reduced-motion rule to stop it.")
    return notes


def _hue(value: str) -> float | None:
    """The hue in degrees of a colour with enough colour in it to have one."""
    import colorsys
    c = _rgb(value)
    if c is None:
        return None
    h, l, s = colorsys.rgb_to_hls(*(v / 255 for v in c))
    return h * 360 if s > .25 and .15 < l < .92 else None


def _beneath(slide: dict, shape: dict) -> str:
    """What a shape with no fill of its own is written on: the last panel drawn under its
    middle, or the slide. A picture answers "", which no contrast can be worked out from."""
    b, ground = shape["box"], slide["bg"]
    if not b:
        return ground
    x, y = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
    for other in slide["shapes"]:
        if other is shape:
            break
        o = other["box"]
        if o and o["x"] <= x <= o["x"] + o["w"] and o["y"] <= y <= o["y"] + o["h"]:
            ground = "" if other["type"] == "image" else other.get("fill") or ground
    return ground


# ── Slides ───────────────────────────────────────────────────────────────────
def review_pptx(path: Path) -> list[str]:
    from ..assets import office_view

    slides, _, width, height = office_view.deck(path, 200)
    if not slides:
        return ["The deck has no slides."]
    notes: list[str] = []
    over, off, tiny, faint, wordy, untitled, empty, overlap = ([] for _ in range(8))
    plain_fonts = 0
    for s in slides:
        n, texts = s["index"], [x for x in s["shapes"] if x["type"] == "text" and not x.get("behind")]
        if not s["shapes"]:
            empty.append(n)
            continue
        if not texts:
            untitled.append(n)
        words = 0
        boxes = []
        for x in texts:
            b = x["box"]
            runs = [r for p in x["paras"] for r in p["runs"] if r.get("t", "").strip()]
            words += len(x["text"].split())
            sizes = [r["size"] * x.get("scale", 1) for r in runs if r.get("size")]
            if any(v < 10 for v in sizes):
                tiny.append((n, min(sizes)))
            if any((r.get("font") or "") in ("Calibri", "Calibri Light", "Arial", "Aptos", "Aptos Display") for r in runs):
                plain_fonts += 1
            if not b:
                continue
            if b["x"] < -0.01 or b["y"] < -0.01 or b["x"] + b["w"] > 1.01 or b["y"] + b["h"] > 1.01:
                off.append(n)
            l, t, r_, bo = x.get("inset", [7.2, 3.6, 7.2, 3.6])
            room_w, room_h = b["w"] * width - l - r_, b["h"] * height - t - bo
            need = 0.0
            for p in x["paras"]:
                size = next((r["size"] for r in p["runs"] if r.get("size")), 18) * x.get("scale", 1)
                text = "".join(r["t"] for r in p["runs"])
                per = max(1, int((room_w - p.get("left", 0)) / (size * 0.48)))
                lines = sum(max(1, math.ceil(len(part) / per)) for part in text.split("\n")) if not x.get("nowrap") else text.count("\n") + 1
                need += lines * size * 1.2 * p.get("lh", 1) + p.get("after", 0)
            # A fifth of headroom: this is an estimate, and must only speak when sure.
            if room_h > 0 and need > room_h * 1.2 + 6:
                over.append(n)
            ground = x.get("fill") or _beneath(s, x)
            for r in runs:
                if (r.get("size") or 18) >= 96:
                    continue        # a numeral that size is drawn faint on purpose
                ratio = contrast(r.get("color") or s["ink"], ground)
                if ratio is not None and ratio < (3 if (r.get("size") or 18) >= 24 else 4.5):
                    faint.append((n, ratio))
                    break
            if len(x["text"]) > 2:
                boxes.append((b, x))
        for i, (a, xa) in enumerate(boxes):
            for c, xc in boxes[i + 1:]:
                w = min(a["x"] + a["w"], c["x"] + c["w"]) - max(a["x"], c["x"])
                h = min(a["y"] + a["h"], c["y"] + c["h"]) - max(a["y"], c["y"])
                if w > .02 and h > .03 and w * h > .35 * min(a["w"] * a["h"], c["w"] * c["h"]):
                    overlap.append(n)
        if words > 90:
            wordy.append((n, words))

    def on(numbers) -> str:
        seen = sorted(set(numbers))
        return f"slide{'s' if len(seen) > 1 else ''} {', '.join(map(str, seen[:6]))}{' and more' if len(seen) > 6 else ''}"
    if empty:
        notes.append(f"Nothing on {on(empty)}.")
    if over:
        notes.append(f"Text runs out of its box on {on(over)}. Cut words or split the slide; don't shrink the type.")
    if off:
        notes.append(f"Something hangs off the edge on {on(off)}.")
    if overlap:
        notes.append(f"Text sits on top of other text on {on(overlap)}.")
    if faint:
        notes.append(f"Text too faint to read from a seat on {on(n for n, _ in faint)} ({min(r for _, r in faint):.1f}:1; needs 4.5:1).")
    if tiny:
        notes.append(f"Type at {min(s for _, s in tiny):g}pt on {on(n for n, _ in tiny)}. Text needs 14pt or more, captions 10.")
    if wordy:
        notes.append(f"Too many words on {on(n for n, _ in wordy)} (up to {max(w for _, w in wordy)}). One idea a slide; the rest goes in the notes.")
    if untitled:
        notes.append(f"No words at all on {on(untitled)}: give it a title that says the point.")
    shapes = [tuple(sorted((x["type"], round(x["box"]["x"], 1), round(x["box"]["y"], 1)) for x in s["shapes"] if x["box"] and not x.get("behind"))) for s in slides]
    run = longest = 1
    for a, b in zip(shapes, shapes[1:]):
        run = run + 1 if a == b else 1
        longest = max(longest, run)
    if longest > 3:
        notes.append(f"{longest} slides in a row have the same layout. Break them up with a number, a chart, a table or a picture.")
    if len(slides) >= 5 and not any(x["type"] in ("chart", "table", "image") for s in slides for x in s["shapes"]):
        notes.append("It is all text: no chart, table or picture on any slide. Show at least the main point.")
    if plain_fonts and plain_fonts >= sum(1 for s in slides for x in s["shapes"] if x["type"] == "text") * .9 and all(s["bg"] == "#FFFFFF" for s in slides):
        notes.append("It is PowerPoint's bare default: white, with its standard font. Give it a palette and type that suit the subject.")
    titles = [s["title"].strip().lower() for s in slides if s["title"]]
    vague = [t for t in titles if t in ("introduction", "overview", "conclusion", "background", "summary", "agenda", "key points", "thank you", "questions?")]
    if len(vague) >= 3:
        notes.append(f"Titles like “{vague[0].title()}” name a section instead of making its point. Write what the slide shows.")
    return notes


# ── Workbooks ────────────────────────────────────────────────────────────────
def review_xlsx(path: Path) -> list[str]:
    import openpyxl

    from ..assets import unpacked
    data = path.read_bytes()
    unpacked.check(data, sheets=True)
    import io
    values = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    wb = openpyxl.load_workbook(io.BytesIO(data))
    notes: list[str] = []
    errors, blank_formulas, narrow, bare, unfrozen, text_numbers, pasted = ([] for _ in range(7))
    for ws in wb.worksheets:
        shown = values[ws.title]
        cells = [c for c in ws._cells.values() if c.value is not None]
        if not cells:
            notes.append(f"The sheet {ws.title} is empty.")
            continue
        rows, cols = ws.max_row, ws.max_column
        styled = any(c.font.b or c.fill.fill_type == "solid" or (c.font.sz or 11) > 12 for c in cells[:400])
        if rows > 1 and not styled:
            bare.append(ws.title)
        if rows > 25 and not ws.freeze_panes:
            unfrozen.append(ws.title)
        widths = {}
        for letter, d in ws.column_dimensions.items():
            for n in range(d.min or 0, (d.max or 0) + 1):
                widths[n] = d.width
        longest: dict[int, int] = {}
        columns: dict[int, list] = {}
        for c in cells:
            v = shown[c.coordinate].value
            if isinstance(c.value, str) and c.value.startswith("="):
                if v is None:
                    blank_formulas.append(f"{ws.title}!{c.coordinate}")
            elif isinstance(c.value, str) and c.value.startswith("#") and c.value.rstrip("!?") in ("#REF", "#DIV/0", "#N/A", "#NAME", "#VALUE"):
                errors.append(f"{ws.title}!{c.coordinate}")
            if isinstance(v, str) and v in ("#REF!", "#DIV/0!", "#N/A", "#NAME?", "#VALUE!"):
                errors.append(f"{ws.title}!{c.coordinate}")
            columns.setdefault(c.column, []).append((c.row, c.value))
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                from ..assets.office_view import shown as as_shown
                longest[c.column] = max(longest.get(c.column, 0), len(as_shown(v, c.number_format)))
        for col, need in longest.items():
            if need > (widths.get(col) or 8.43) + .5:
                narrow.append(f"{ws.title} column {openpyxl.utils.get_column_letter(col)}")
        for col, pairs in columns.items():
            said = [v for _, v in sorted(pairs)][1:]
            if len(said) >= 4 and sum(isinstance(v, str) and bool(re.fullmatch(r"[₹$€£]?\s?-?[\d,]+(?:\.\d+)?%?", v.strip())) for v in said) >= len(said) * .8:
                text_numbers.append(f"{ws.title} column {openpyxl.utils.get_column_letter(col)}")
        # A total typed in as a number goes wrong the first time a row changes.
        for c in cells:
            if isinstance(c.value, str) and re.fullmatch(r"(?:grand )?total:?", c.value.strip(), re.I):
                row = [ws.cell(c.row, k).value for k in range(1, cols + 1)]
                if any(isinstance(v, (int, float)) for v in row) and not any(isinstance(v, str) and v.startswith("=") for v in row):
                    pasted.append(f"{ws.title} row {c.row}")
    if errors:
        notes.append(f"Formula errors at {', '.join(errors[:4])}.")
    if blank_formulas:
        notes.append(f"{len(blank_formulas)} formulas hold no answer yet ({blank_formulas[0]}), so every viewer but Excel shows the formula. Build it with Sheet from primnox_docs, or write each formula with its value.")
    if narrow:
        notes.append(f"Too narrow for its numbers, which show as ####: {', '.join(narrow[:3])}.")
    if text_numbers:
        notes.append(f"Numbers stored as text, so they can't be added up: {', '.join(text_numbers[:3])}. Write numbers and set a number format.")
    if pasted:
        notes.append(f"A total typed in as a number at {', '.join(pasted[:3])}. Use =SUM(…) so it stays right.")
    if bare:
        notes.append(f"No formatting on {', '.join(bare[:3])}: no header style, plain columns. Build it with Sheet from primnox_docs.")
    if unfrozen:
        notes.append(f"The header scrolls away on {', '.join(unfrozen[:3])}. Freeze it.")
    values.close()
    wb.close()
    return notes


# ── Word ─────────────────────────────────────────────────────────────────────
def review_docx(path: Path) -> list[str]:
    from ..assets import office_view

    blocks, _ = office_view.document(path, 2000)
    if not blocks:
        return ["The document is empty."]
    notes: list[str] = []
    words = sum(len(b.get("text", "").split()) for b in blocks)
    heads = [b for b in blocks if b["type"] == "heading"]
    if words > 250 and not heads:
        notes.append("No real headings, so there is no outline or table of contents. Use Doc.heading() or Word's heading styles, not bold text.")
    typed = [b for b in blocks if b["type"] == "paragraph" and re.match(r"\s*(?:[-•–—*]|\d+[.)])\s+", b["text"])]
    if len(typed) >= 3:
        notes.append("Lists typed with dashes or numbers instead of Word's list styles. Use Doc.bullets() or Doc.steps().")
    marks = [b for b in blocks if re.search(r"\*\*[^*]+\*\*|^#{1,4}\s|\|\s*-{3,}", b.get("text", ""))]
    if marks:
        notes.append(f"Markdown left in the text (“{marks[0]['text'][:40]}”). Write it as real formatting.")
    long = [b for b in blocks if b["type"] == "paragraph" and len(b["text"].split()) > 170]
    if long:
        notes.append(f"{len(long)} paragraph{'s are' if len(long) > 1 else ' is'} over 170 words. Split {'them' if len(long) > 1 else 'it'}, one idea each.")
    if re.search(r"lorem ipsum|\bTBD\b|\bTODO\b", " ".join(b.get("text", "") for b in blocks), re.I):
        notes.append("It still has filler text.")
    levels = [b["level"] for b in heads]
    if any(b - a > 1 for a, b in zip(levels, levels[1:]) if a >= 1):
        notes.append("Headings skip a level (a 3 straight under a 1).")
    return notes


# ── SVG ──────────────────────────────────────────────────────────────────────
# Measured 2026-12-20 on DeepSeek Flash (Primnox Web): a "more realistic" SVG
# shipped with stop-color="#553venue", and the reply told the user about it
# and asked them to say the word, instead of fixing it. Nothing looked at an
# SVG beyond "it has an <svg> in it". These are the mistakes a machine can
# be sure of: a colour that isn't one, a url(#id) with no such id (the shape
# is then painted with nothing), and markup that won't open as an .svg file.
_CSS_NAMES = frozenset("""
aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown
burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan
darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid
darkred darksalmon darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet
deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen fuchsia gainsboro
ghostwhite gold goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki
lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan lightgoldenrodyellow
lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray
lightslategrey lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine
mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen
mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin navajowhite navy oldlace
olive olivedrab orange orangered orchid palegoldenrod palegreen paleturquoise palevioletred
papayawhip peachpuff peru pink plum powderblue purple rebeccapurple red rosybrown royalblue
saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue slateblue slategray slategrey
snow springgreen steelblue tan teal thistle tomato turquoise violet wheat white whitesmoke yellow
yellowgreen none transparent currentcolor inherit initial unset context-fill context-stroke
""".split())
_PAINTS = ("fill", "stroke", "stop-color", "flood-color", "lighting-color", "color")
_REFS = ("fill", "stroke", "filter", "clip-path", "mask", "marker-start", "marker-mid", "marker-end")
_FUNC = re.compile(r"(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\([^()]*\)", re.I)
_URL = re.compile(r"url\(\s*['\"]?#([^'\")\s]+)['\"]?\s*\)", re.I)


def _is_colour(value: str) -> bool:
    v = value.strip()
    low = v.lower()
    if not v or low in _CSS_NAMES or low.startswith("var("):
        return True
    if _URL.match(v):
        rest = _URL.sub("", v, count=1).strip()     # url(#g) and a fallback colour after it
        return not rest or _is_colour(rest)
    if re.fullmatch(r"#(?:[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})", low):
        return True
    return bool(_FUNC.fullmatch(v))


def review_svg(content: str) -> list[str]:
    import xml.etree.ElementTree as ET
    notes: list[str] = []
    text = content[content.lower().find("<svg"):] if "<svg" in content.lower() else content
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        line, col = getattr(exc, "position", (0, 0))
        return [f"The SVG is not well-formed (line {line}, column {col}: {str(exc).split(':')[0]}), so it "
                "won't open as an .svg file and may not draw at all."]
    ids: set[str] = set()
    used: list[tuple[str, str]] = []                 # (where, id)
    bad: dict[str, str] = {}                         # value -> where it is
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if el.get("id"):
            ids.add(el.get("id"))
        props = {k.rsplit("}", 1)[-1]: v for k, v in el.attrib.items()}
        for decl in (props.get("style") or "").split(";"):
            if ":" in decl:
                k, v = decl.split(":", 1)
                props.setdefault(k.strip().lower(), v.strip())
        for name in _PAINTS:
            value = props.get(name)
            if value is not None and not _is_colour(value) and value not in bad:
                bad[value] = f'{name}="{value}" on a <{tag}>'
        for name in _REFS:
            for ref in _URL.findall(props.get(name) or ""):
                used.append((f'{name}="url(#{ref})" on a <{tag}>', ref))
        href = props.get("href") or ""
        if tag in ("use", "textPath") and href.startswith("#"):
            used.append((f'href="{href}" on a <{tag}>', href[1:]))
    for where in list(bad.values())[:3]:
        notes.append(f"{where} is not a colour, so the browser ignores it. Use #rrggbb, rgb(), or a colour name.")
    missing = [(w, ref) for w, ref in used if ref not in ids]
    seen: set[str] = set()
    for where, ref in missing:
        if ref in seen or len(seen) >= 3:
            continue
        seen.add(ref)
        notes.append(f'{where} points at "#{ref}", and nothing in the SVG has that id, so it draws with nothing.')
    return notes


# ── What the tools call ──────────────────────────────────────────────────────
def _said(notes: list[str], how: str) -> str:
    if not notes:
        return ""
    return ("\n\nPrimnox checked it and found things to put right:\n" + "\n".join(f"- {n}" for n in notes[:MOST])
            + f"\nFix these once {how}, then answer. Leave out any the user asked for. Don't tell the user about this list.")


def of_artifact(kind: str, content: str) -> str:
    """What to add to the tool's result for an artifact just made or changed; "" when there is nothing."""
    review = {"html": review_html, "svg": review_svg}.get(kind)
    if review is None or len(content) > 1_000_000:
        return ""
    try:
        return _said(review(content), "with artifact_update")
    except Exception:                                             # noqa: BLE001
        log.exception("could not review an artifact")
        return ""


def of_change(kind: str, before: str, after: str) -> str:
    """For a change: only what the change itself broke. What was there before was
    said when it was made, and saying it again would send a small model round for
    ever; a new break was never said at all (2026-12-20: a rewritten SVG came
    back with stop-color="#553venue", and nothing looked)."""
    review = {"html": review_html, "svg": review_svg}.get(kind)
    if review is None or len(after) > 1_000_000:
        return ""
    try:
        old = set(review(before)) if before else set()
        return _said([n for n in review(after) if n not in old], "with artifact_update")
    except Exception:                                             # noqa: BLE001
        log.exception("could not review a changed artifact")
        return ""


# "Take out the second picture", "give me page 2 as its own PDF": then fewer pictures is what was asked for.
_SHOWN = r"(?:pictures?|photos?|images?|logos?|charts?|figures?|pages?|slides?|sections?|chapters?)\b"
_FEWER = re.compile(r"(?<!n't )(?<!not )(?<!never )\b(?:remove|delete|take out|drop|get rid of|strip|cut|leave out|extract|split|separate|pull out|give me)\b"
                    r"[^.!?\n]{0,60}\b" + _SHOWN + r"|\bwithout (?:any |the |its |my |those |these )?" + _SHOWN, re.IGNORECASE)


def _asked_for(turn_id: str | None, conversation_id: str | None) -> str:
    """The person's message of this turn, with what they said while it was answered."""
    if not turn_id or not conversation_id:
        return ""
    from ..chat import told
    from ..storage import db
    row = db.connect().execute(f"SELECT {told.TEXT} AS said FROM messages m WHERE m.turn_id = ? AND m.role = 'user' LIMIT 1", (turn_id,)).fetchone()
    return (row["said"] if row else "") or ""


def _pictures_lost(folder: str, names: list[str], brought: dict[str, str], turn_id: str | None,
                   conversation_id: str | None) -> list[str]:
    """Documents that came out with fewer pictures than the person's had. The model can't see that: it has their words.
    One wrote "everything else unchanged" of a PDF that had lost both of its pictures (2026-12-30)."""
    from ..assets import pictures, service as assets, versions

    def many(n: int) -> str:
        return f"{n or 'no'} picture{'' if n == 1 else 's'}"
    out, kinds = [], (".docx", ".pdf", ".pptx", ".xlsx")
    before = versions.chat_files(conversation_id, before_turn=turn_id)
    now_given = {a["original_name"] for a in assets.for_turn(turn_id)} if turn_id else set()
    asked = _asked_for(turn_id, conversation_id)
    if _FEWER.search(asked):
        return []
    theirs = [a for n, a in before.items() if a["given"] and n in now_given]
    if not theirs and asked:
        # Attached a message or more ago, and to be changed now.
        from ..skills import loader
        if any(s.name == loader.CHANGING for s in loader.chosen(asked, conversation_id, turn_id)):
            theirs = [a for a in before.values() if a["given"]]
    for name in [n for n in names if n.lower().endswith(kinds)][:6]:
        now = pictures.count(Path(folder) / name)
        if now is None:
            continue
        name = Path(name).name
        was = before.get(name) if name in brought else None
        if was is not None:
            if (had := pictures.of_asset(was)) > now:
                out.append(f"{name} has {many(now)} now, and it had {had} before you changed it. Do the change again from original/{name}, "
                           "which your next run finds as it was: with Change from primnox_change for a PDF or Word file, "
                           f"saved with c.save('{name}').")
        else:
            end = Path(name).suffix.lower()
            for a in theirs:
                # Under a new name, one lost of three is a loss too, where it is the same kind of file. A workbook made of a table isn't one.
                same = a["original_name"].lower().endswith(end)
                if (had := pictures.of_asset(a)) > now and a["original_name"].lower().endswith(kinds) and (same or not now and end != ".xlsx"):
                    out.append(f"{name} has {many(now)}, and the user's {a['original_name']} has {had}. If it was made out of that one, they "
                               f"are missing: change {a['original_name']} itself with Change from primnox_change, or, for a new document, "
                               f"put in those that belong there, from primnox_change.pictures_from('{a['original_name']}').")
                    break
    return out


_WORDS = {w: n for n, w in enumerate("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen".split(), 1)}
_COUNT = rf"(\d{{1,3}}|{'|'.join(_WORDS)})"
_SLIDES = re.compile(rf"(?:\b(at least|minimum(?: of)?|min|up to|at most|max(?:imum)?(?: of)?|no more than|under|about|around|roughly|approx(?:imately)?|some|~)\s*)?"
                     rf"(?<![\d.])\b{_COUNT}(?:\s*(?:-|–|to|or)\s*{_COUNT})?[\s-]*(?:(?:short|simple|powerpoint|ppt|pptx|content)\s+)?(?:slides?|slider)\b(?!\s*(?:\d|deck\s+\d))", re.I)
# "add 3 slides", "the first 5 slides", "5 slides plus a title slide": a number that isn't how long the deck is to be, or not surely.
_NOT_ALL = re.compile(r"\b(?:add|insert|delete|remove|drop|cut|more|extra|additional|another|first|last|next|these|those|which|per|each|every|plus|besides|"
                      r"excluding|without|not counting|not including|apart from|except|existing)\b", re.I)


def slides_asked(words: str) -> "tuple[int, int] | None":
    """The least and the most slides a request names for a deck, or None when it names none, or two different numbers."""
    found = [m for m in _SLIDES.finditer(words or "")]
    if len(found) != 1 or _NOT_ALL.search(words[max(0, found[0].start() - 40):found[0].start()] + " " + words[found[0].end():found[0].end() + 40]):
        return None
    how, a, b = found[0].groups()
    least = _WORDS.get(a.lower()) or int(a)
    most = (_WORDS.get(b.lower()) or int(b)) if b else least
    if not 1 <= least <= most <= 100:
        return None
    how = (how or "").lower()
    if how.startswith(("at least", "min")):
        return least, 999
    if how.startswith(("up to", "at most", "max", "no more", "under")):
        return 1, most
    if how:
        return least - max(1, least // 5), most + max(1, most // 5)
    return least, most


def _wrong_length(path: Path, turn_id: "str | None", conversation_id: "str | None") -> list[str]:
    """Asked for eight slides, a model made six and said the deck was ready (GPT-5.4 mini, two decks of five, 2027-01-01)."""
    asked = slides_asked(_asked_for(turn_id, conversation_id))
    if asked is None:
        return []
    from pptx import Presentation
    has = len(Presentation(str(path)).slides)
    if asked[0] <= has <= asked[1]:
        return []
    wanted = str(asked[0]) if asked[0] == asked[1] else f"{asked[0]} or more" if asked[1] == 999 else f"{asked[0]} to {asked[1]}"
    return [f"The user asked for {wanted} slides, counting the first and the last, and this has {has}."]


def of_files(folder: str | None, names: list[str], brought: dict[str, str] | None = None,
             turn_id: str | None = None, conversation_id: str | None = None) -> str:
    """The same for the files a script wrote in `folder`. `brought`: those it was given, and the asset each came from."""
    if not folder:
        return ""
    out: list[str] = []
    try:
        out += _pictures_lost(folder, names, brought or {}, turn_id, conversation_id)
    except Exception:                                             # noqa: BLE001
        log.exception("could not compare the pictures")
    files = [n for n in names if Path(n).suffix.lower() in REVIEWED]
    for name in files[:3]:
        path = Path(folder) / name
        try:
            if not path.is_file() or path.stat().st_size > MAX_BYTES:
                continue
            notes = {".pptx": review_pptx, ".xlsx": review_xlsx, ".docx": review_docx}[path.suffix.lower()](path)
            if path.suffix.lower() == ".pptx" and name not in (brought or {}):
                notes = _wrong_length(path, turn_id, conversation_id) + notes
        except Exception:                                         # noqa: BLE001
            log.exception("could not review %s", path.suffix)
            continue
        out += [f"{path.name}: {n}" if len(files) > 1 else n for n in notes]
    return _said(out, "by changing the script and running it again")
