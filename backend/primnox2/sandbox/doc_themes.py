"""Themed document builders, shipped INTO the sandbox.

This file is copied verbatim into every execution directory as
`primnox_docs.py`, so generated code can `import primnox_docs` with no install
step and no network.

Why it exists. Left to raw python-pptx and reportlab, a model produces the
library defaults: white slides, Calibri, black Times paragraphs. Asking a model
to style them instead means asking it to write forty more lines of colour and
geometry — and the measurement that prompted this said a 7B writes short
scripts and gets long ones wrong. So the styling lives here, tested once, and
the model writes four lines.

The palettes are the app's own, by name, so a deck generated in `midnight`
matches the interface that produced it.
"""
from __future__ import annotations

import os
import re

# Lifted from frontend/src/styles/themes.css. Same names, same values — a
# theme is a single idea in this product, not one per output format.
THEMES: dict[str, dict] = {
    "signature": {"bg": "070707", "text": "F0EDE6", "muted": "8C8A84", "primary": "C3C0FF", "accent": "FFB695", "dark": True},
    "void":      {"bg": "000000", "text": "FFFFFF", "muted": "8C8C8C", "primary": "FFFFFF", "accent": "FF4F2B", "dark": True},
    "carbon":    {"bg": "0E1014", "text": "E3E7EE", "muted": "858B96", "primary": "5FD8FF", "accent": "FFCC66", "dark": True},
    "midnight":  {"bg": "060A1A", "text": "E7EAF7", "muted": "878CA1", "primary": "6EA8FF", "accent": "FF7AB8", "dark": True},
    "ember":     {"bg": "140F0B", "text": "F6ECE0", "muted": "908779", "primary": "F5A524", "accent": "FF6B5E", "dark": True},
    "phosphor":  {"bg": "040A06", "text": "D4E8D6", "muted": "7C8C7E", "primary": "4ADE80", "accent": "D9F99D", "dark": True},
    "paper":     {"bg": "F6F4EF", "text": "100F0E", "muted": "64615B", "primary": "4B3FBF", "accent": "B8501F", "dark": False},
    "clinical":  {"bg": "FFFFFF", "text": "0A0A0A", "muted": "6B6B6B", "primary": "1447E6", "accent": "D81B4A", "dark": False},
    # sand's muted was 7A7266 and mono's was 6E6E6E: 3.79:1 and 4.51:1 against
    # their own backgrounds, so captions and footers on the light themes sat at
    # or under the WCAG AA floor. Darkened to 4.8:1 and 4.79:1 — the same colour
    # a shade down, which nobody will notice except the people who could not
    # read it. `test_every_theme_meets_contrast` holds the line. A shade further on
    # 2026-12-16, with paper's: they passed on the page but not on a card.
    "sand":      {"bg": "ECE5D8", "text": "241D13", "muted": "605949", "primary": "1C6B47", "accent": "B0451A", "dark": False},
    "mono":      {"bg": "F2F1EE", "text": "121212", "muted": "606060", "primary": "121212", "accent": "3F3F3F", "dark": False},
}

# Topic palettes, from the palette table in Anthropic's pptx skill (Apache-2.0,
# see skills/pptx/NOTICE.md).
# A deck about forests should not be in the app's blue. Content slides are white
# (not cream); `cover` paints the title and section slides in the palette's dark
# colour — the "sandwich" that makes a deck read as designed. Each colour is the
# skill's own, deepened only as far as needed to pass 4.5:1 on white.
_INK, _MUTED = "1B1F24", "5B6370"
for _name, _primary, _accent, _cover in (
        ("executive",  "1E2761", "3559A8", "1E2761"),
        ("forest",     "2C5F2D", "647C41", "2C5F2D"),
        ("coral",      "C74E52", "2F3C7E", "C74E52"),
        ("terracotta", "B85042", "6B7A6F", "B85042"),
        ("ocean",      "065A82", "1C7293", "21295C"),
        ("charcoal",   "36454F", "B04A1E", "212121"),
        ("teal",       "028090", "008375", "02616D"),
        ("berry",      "6D2E46", "9F6567", "6D2E46"),
        ("sage",       "5A7B6C", "4A7683", "455E53"),
        ("cherry",     "990011", "2F3C7E", "990011")):
    THEMES[_name] = {"bg": "FFFFFF", "text": _INK, "muted": _MUTED, "primary": _primary,
                     "accent": _accent, "cover": _cover, "dark": False}

DEFAULT_THEME = "midnight"

# Fonts are chosen for "present on Windows" rather than for beauty. A theme
# naming a font the machine lacks silently falls back to something arbitrary,
# which is worse than a plain font chosen on purpose.
# Bahnschrift is Microsoft's DIN — condensed, technical, and confident at large
# sizes, where Segoe UI just reads as an interface. It ships with Windows 10 and
# later, so it needs no install and cannot be silently substituted on the
# machines this runs on. Segoe UI stays for body copy: a display face set at
# 22pt across a paragraph is a headline pretending to be text.
DISPLAY_FONT = "Bahnschrift SemiBold"
BODY_FONT = "Segoe UI"
# Code must never be set in a proportional face — columns stop lining up and a
# diff becomes unreadable. Consolas ships with Windows; Cascadia Mono does not
# on older builds, so it is not the default.
MONO_FONT = "Consolas"


# "light" and "dark" are how the themes are grouped when they are described,
# so they are what a model reaches for. Measured: asked for a light deck, the
# model passed theme='light', the lookup missed, and it silently produced a
# midnight-dark deck. Treating the category as a request for its default member
# is what the caller plainly meant.
ALIASES = {"light": "paper", "dark": "midnight",
           "white": "clinical", "black": "void", "default": DEFAULT_THEME}


def theme(name: str | None = None) -> dict:
    """Resolve a theme by name, then by category, then complain.

    An unknown name still falls back rather than raising — a misspelt theme
    should cost the styling, not the document — but it says so on stdout. A
    silent fallback means the user asked for one thing, got another, and
    nothing anywhere records that it happened.
    """
    wanted = (name or DEFAULT_THEME).strip().lower()
    if wanted in THEMES:
        return THEMES[wanted]
    if wanted in ALIASES:
        return THEMES[ALIASES[wanted]]
    print(f"primnox_docs: no theme called {wanted!r}; using {DEFAULT_THEME}. "
          f"Valid themes: {', '.join(THEMES)}.")
    return THEMES[DEFAULT_THEME]


def _rgb(hex6: str):
    from pptx.dml.color import RGBColor

    return RGBColor.from_string(hex6.lstrip("#").upper())


def mix(a: str, b: str, t: float) -> str:
    """Blend two hex colours, `t` of the way from a to b."""
    a, b = a.lstrip("#"), b.lstrip("#")
    return "".join(
        f"{round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t):02X}"
        for i in (0, 2, 4)
    )


def _luminance(hex6: str) -> float:
    hex6 = hex6.lstrip("#")
    channels = []
    for i in (0, 2, 4):
        c = int(hex6[i:i + 2], 16) / 255
        channels.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(a: str, b: str) -> float:
    """WCAG 2.1 contrast ratio, 1.0 to 21.0.

    Here because a palette is not only an aesthetic choice: a caller can pass
    any two colours, and muted-on-background is exactly where a deck quietly
    becomes unreadable on a projector. 4.5:1 is the AA floor for body text;
    3.0:1 is the floor for large text.
    """
    la, lb = _luminance(a), _luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def surfaces(t: dict) -> dict:
    """Derive the missing surface levels from a palette's bg and text.

    A design system needs more than one background. With only `bg` the sole way
    to show that a card is a distinct object is to draw a line around it — and a
    deck where every element is outlined in grey looks like a wireframe of
    itself. Two derived tints replace almost all of those borders:

      surface  a panel, barely lifted off the page
      line     a hairline, present but not competing with the content

    Derived rather than declared, so the ten built-in themes and any palette a
    caller invents all gain them without listing two more colours. Both blend
    toward `text`, so they stay correct on light themes as well as dark.
    """
    out = dict(t)
    out.setdefault("surface", mix(t["bg"], t["text"], 0.055))
    out.setdefault("line", mix(t["bg"], t["text"], 0.16))
    return out


# ── Design system ────────────────────────────────────────────────────────────
# Everything below is in POINTS, and every coordinate is a multiple of GRID.
#
# The old builder worked in inches, so its geometry landed on values like
# 64.8pt and 172.8pt. Those are not wrong to look at, but they mean the deck
# has no grid at all — nothing can be aligned to anything else on purpose, and
# a caller asking for an 8-point system cannot be satisfied. Points are the
# unit the type is already specified in, so working in them makes the grid and
# the type scale the same conversation.
GRID = 8
SLIDE_W, SLIDE_H = 960, 540          # 16:9 at 96dpi-equivalent points
MARGIN_X = 64
MARGIN_TOP = 56
MARGIN_BOTTOM = 48
CONTENT_W = SLIDE_W - 2 * MARGIN_X   # 832
BODY_TOP = 160                       # below the title block on a content slide

# H1 -> Caption. A model picks a role, never a number; that is what keeps the
# hierarchy intact across a 200-slide deck.
# `mega` is furniture, not text — the ghosted numeral on a section divider. It
# sits in the scale so that "every size on the slide came from the scale" stays
# a checkable property rather than a rule with an exception.
# `stat` is a KPI's headline number. `lead`, `small` and `fine` are the steps a
# list is fitted through, so a panel lands near what fits instead of dropping
# from 22 straight to the 16pt floor and sitting half empty.
SCALE = {"mega": 160, "stat": 72, "h1": 54, "h2": 40, "h3": 30, "lead": 26,
         "body": 22, "small": 20, "fine": 18, "caption": 16}
_LIST_STEPS = ("h3", "lead", "body", "small", "fine", "caption")
MIN_READABLE_PT = 16                 # never shrink past this, per spec


def leading(size: float) -> float:
    """Line spacing multiplier for a given size.

    Large type needs proportionally LESS leading than small type: at 54pt a
    1.4 multiple opens a gap wide enough to read as two separate lines, while
    at 16pt the same 1.4 is barely enough to keep a wrapped caption legible.
    PowerPoint's default is a flat single space, which is too tight for
    headlines and too tight again for body copy — everything was set solid.
    """
    if size >= SCALE["h1"]:
        return 1.05
    if size >= SCALE["h3"]:
        return 1.15
    if size >= SCALE["body"]:
        return 1.35
    return 1.45


def snap(v: float) -> int:
    """Nearest multiple of GRID. Applied to every coordinate this module emits."""
    return int(round(v / GRID) * GRID)


def _balanced_columns(n: int, most: int) -> int:
    """Column count that leaves the fewest empty cells in the last row.

    Six cards in four columns is a row of four and a row of two, and the two
    gaps read as something missing rather than as space. Three columns gives
    two full rows of three. Ties prefer more columns, because wider items on
    one line beat a taller, narrower grid.
    """
    if n <= 1:
        return 1
    best, best_cost = min(n, most), None
    for cols in range(min(n, most), 0, -1):
        rows = -(-n // cols)
        empty = cols * rows - n
        # Rows FIRST, gaps second. Minimising gaps alone picks a single column
        # for five items — perfectly gapless, and five rows tall on a slide 540
        # points high. A ragged cell costs less than a layout nobody can read.
        cost = (rows, empty)
        if best_cost is None or cost < best_cost:
            best, best_cost = cols, cost
    return best


def _headline(text: str) -> str:
    """A title is a label, not a sentence: drop one trailing full stop."""
    text = str(text).strip()
    return text[:-1] if text.endswith(".") and not text.endswith("..") else text


def _card_value_size(value: str, width_pt: float, card_h: float,
                     *, lines_around: int) -> int:
    """Size for a card's headline number, given what else shares the card.

    Sizing the value against the whole card and hoping is what put a delta line
    outside its own panel: the label above it and the delta below it each take a
    caption line plus leading, and none of that was subtracted first. Here the
    surrounding lines are measured and the value gets what is actually left.
    """
    caption = SCALE["caption"] * leading(SCALE["caption"])
    available = card_h - GRID - 48 - lines_around * caption   # margins + slack
    # A stat callout is meant to be BIG: 60-72pt over a small label is what
    # makes a number slide read at a glance. Try those first, on one line,
    # before the ordinary scale.
    for size in (SCALE["stat"], SCALE["h1"]):
        if len(value) * size * 0.56 <= width_pt and size * leading(size) <= available:
            return size
    return _fit_size(value, width_pt, max(available, MIN_READABLE_PT), start="h2")


def _fit_size(text: str, width_pt: float, height_pt: float, start: str = "body") -> int:
    """Largest size in the scale at which `text` still fits, floored at 16pt.

    Shrinking below the floor is refused rather than allowed: the spec says
    never shrink below readability, and silently producing 9pt body copy is a
    worse outcome than letting the box be tight.
    """
    order = ["h1", "h2", "h3", "body", "caption"]
    start_i = order.index(start) if start in order else order.index("body")
    for role in order[start_i:]:
        size = SCALE[role]
        if size < MIN_READABLE_PT:
            break
        chars_per_line = max(1, int(width_pt / (size * 0.5)))
        lines = max(1, -(-len(text) // chars_per_line))
        # The same leading the text will actually be set with. A fitter using a
        # flat 1.25 while the renderer used 1.45 would choose a size that then
        # overflowed by a fifth on any caption that wrapped.
        if lines * size * leading(size) <= height_pt:
            return size
    return MIN_READABLE_PT


def _cell_borders(cell, colour: str) -> None:
    """One hairline under each row, nothing else. python-pptx has no API for
    borders; the default table style draws a white box around every cell, which
    on a dark theme reads as a spreadsheet pasted onto the slide."""
    from lxml import etree

    ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("lnL", "lnR", "lnT", "lnB"):
        for old in tcPr.findall(f"{{{ns}}}{tag}"):
            tcPr.remove(old)
        ln = etree.SubElement(tcPr, f"{{{ns}}}{tag}")
        if tag == "lnB":
            ln.set("w", "12700")
            fill = etree.SubElement(ln, f"{{{ns}}}solidFill")
            etree.SubElement(fill, f"{{{ns}}}srgbClr").set("val", colour)
        else:
            ln.set("w", "0")
            etree.SubElement(ln, f"{{{ns}}}noFill")
    # Borders must precede the fill element in the schema.
    fills = [e for e in tcPr if e.tag.endswith(("solidFill", "noFill")) and e.getparent() is tcPr]
    for e in fills:
        tcPr.remove(e)
        tcPr.append(e)


def _fit_list(items: list[str], width_pt: float, height_pt: float,
              start: str = "body", space: int = 12, prefix_len: int = 4) -> int:
    """Largest size at which EVERY item fits, wrapped lines and gaps included.

    `_fit_size` only looks at the longest item against an equal share of the
    height, so a card with three wrapped bullets overflowed its own panel.
    """
    top = SCALE.get(start, SCALE["body"])
    for size in (SCALE[role] for role in _LIST_STEPS):
        if size > top or size < MIN_READABLE_PT:
            continue
        # Words wrap whole, so a line holds fewer characters than width alone says;
        # the 0.85 is measured against PowerPoint's own layout.
        per_line = max(1, int(0.85 * width_pt / (size * 0.47)))
        lines = sum(max(1, -(-(len(i) + prefix_len) // per_line)) for i in items)
        if lines * size * leading(size) + len(items) * space <= height_pt:
            return size
    return MIN_READABLE_PT


# ── Slides ───────────────────────────────────────────────────────────────────
class Deck:
    """A themed 16:9 deck on a strict 8-point grid.

        d = Deck("volcanoes.pptx", theme="midnight", title="Types of Volcano")
        d.bullets("Shield", ["Gentle slopes", "Hawaii"])
        d.kpi("At a glance", [("Height", "4,207 m", "Mauna Kea"),
                              ("Eruptions", "33", "since 1843")])
        d.save()

    Every layout is one call. That is the constraint the whole file exists to
    satisfy: a 7B writes short scripts correctly and long ones wrong, so a deck
    it can actually produce is one where a KPI row costs a line, not thirty.

    A caller may supply its own palette instead of a theme name:

        Deck("x.pptx", palette={"bg": "0B1220", "text": "F8FAFC",
                                "primary": "22D3EE", "accent": "A3E635",
                                "muted": "94A3B8"})
    """

    #: Layout names, for callers that want to enumerate what exists.
    LAYOUTS = ("hero", "section", "bullets", "two_column", "compare", "bento",
               "kpi", "timeline", "process", "table", "chart", "code", "quote",
               "matrix", "appendix")

    def __init__(self, filename: str, theme: str | None = None,
                 title: str | None = None, subtitle: str | None = None,
                 palette: dict | None = None, footer: str | None = None,
                 display_font: str = DISPLAY_FONT,
                 body_font: str = BODY_FONT,
                 mono_font: str = MONO_FONT) -> None:
        from pptx import Presentation
        from pptx.util import Pt

        self.filename = filename
        self.t = surfaces(dict(globals()["theme"](theme)))
        if palette:
            # An explicit palette overrides the named theme key by key, so a
            # caller can change one colour without restating the rest. Without
            # this the design system in a brief ("Navy #0F172A, Cyan #22D3EE")
            # is simply unreachable — the old builder could only ever produce
            # one of ten built-in themes.
            self.t.update({k: str(v).lstrip("#").upper() for k, v in palette.items()})
            # Re-derive: a caller who changed `bg` must not keep surfaces mixed
            # from the old one, or the panels sit on a background they were
            # never blended against.
            if "bg" in palette or "text" in palette:
                for key in ("surface", "line"):
                    if key not in palette:
                        self.t.pop(key, None)
                self.t = surfaces(self.t)
        self.footer_text = footer
        self.display_font, self.body_font, self.mono_font = display_font, body_font, mono_font

        self.prs = Presentation()
        self.prs.slide_width = Pt(SLIDE_W)
        self.prs.slide_height = Pt(SLIDE_H)
        self._n = 0
        if title:
            self.hero(title, subtitle)

    # ── primitives ──────────────────────────────────────────────────────────
    def _blank(self, *, chrome: bool = True, bg: str | None = None,
               muted: str | None = None):
        """A painted blank slide, optionally with the master furniture."""
        from pptx.util import Pt

        slide = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = _rgb(bg or self.t["bg"])

        # No stripe down the left edge. It was here as "one consistent mark",
        # but an edge stripe on every slide is the single most recognisable
        # sign of a generated deck (Anthropic's pptx skill lists it first among
        # things never to draw). The motif is the type and the tinted panels.

        self._n += 1
        if chrome:
            self._chrome(slide, muted=muted)
        return slide

    def _cover(self) -> dict:
        """Colours for a title or section slide. With a `cover` colour the slide
        goes dark and its text white; without one it is an ordinary slide."""
        cover = self.t.get("cover")
        if not cover:
            return {"bg": None, "text": self.t["text"], "muted": self.t["muted"],
                    "ghost": self.t["surface"], "accent": self.t["accent"]}
        # As quiet as it can be and still be read: 18% was 3.9:1 on terracotta.
        quiet = next((m for m in (mix("FFFFFF", cover, k / 100) for k in (18, 12, 8, 4)) if contrast_ratio(m, cover) >= 4.5), "FFFFFF")
        return {"bg": cover, "text": "FFFFFF", "muted": quiet,
                "ghost": mix(cover, "FFFFFF", 0.12), "accent": mix("FFFFFF", cover, 0.1)}

    def _chrome(self, slide, muted: str | None = None) -> None:
        """Footer and page number, identical on every slide that has them.

        This is the slide master's job in PowerPoint, but a master built through
        python-pptx cannot be edited by the user afterwards without surprises,
        and drawing it costs two shapes. Consistency comes from it being one
        function rather than from the file format.
        """
        # 32pt tall, not 24: a 16pt caption at 1.45 leading needs 23pt, and the
        # frame's own insets take another 7. At 24 the footer overflowed its own
        # box on every slide in the deck.
        muted = muted or self.t["muted"]
        if self.footer_text:
            self._text(slide, MARGIN_X, SLIDE_H - 48, CONTENT_W - 80, 32,
                       self.footer_text, SCALE["caption"], muted)
        self._text(slide, SLIDE_W - MARGIN_X - 64, SLIDE_H - 48, 64, 32,
                   str(self._n), SCALE["caption"], muted, align="right")

    def _text(self, slide, left, top, width, height, text, size, color,
              bold=False, font=None, align=None, mono=False):
        from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
        from pptx.util import Pt

        box = slide.shapes.add_textbox(Pt(snap(left)), Pt(snap(top)),
                                       Pt(snap(width)), Pt(snap(height)))
        frame = box.text_frame
        frame.word_wrap = True
        # NONE, not the python-pptx default of SHAPE_TO_FIT_TEXT: a box that
        # silently grows past its declared geometry breaks the grid it was
        # placed on and can collide with its neighbours at render time. Sizes
        # are chosen by _fit_size before the text is placed instead.
        frame.auto_size = MSO_AUTO_SIZE.NONE
        frame.text = text
        p = frame.paragraphs[0]
        face = font or (self.mono_font if mono else self.body_font)
        # Set on the paragraph AND on every run.
        #
        # `p.font` writes the paragraph's default run properties, which
        # PowerPoint does apply — so a deck styled only that way looks right.
        # But the runs carry no properties of their own, which means anything
        # inspecting the file sees unstyled text: the deck auditor read zero
        # font sizes across a fifteen-slide deck and passed its type-scale and
        # readability checks on an empty set. Styling that cannot be verified
        # is indistinguishable from styling that is not there.
        p.line_spacing = leading(size)
        for target in (p.font, *(r.font for r in p.runs)):
            target.size = Pt(size)
            target.bold = bold
            target.name = face
            target.color.rgb = _rgb(color)
        if align == "right":
            p.alignment = PP_ALIGN.RIGHT
        elif align == "center":
            p.alignment = PP_ALIGN.CENTER
        return frame

    def _title(self, slide, text: str) -> None:
        # Starts at h1: at h2 a title was barely larger than the body copy
        # beneath it, and size contrast is what tells a reader which line is
        # the slide's point.
        text = _headline(text)
        size = _fit_size(text, CONTENT_W, 64, start="h1")
        self._text(slide, MARGIN_X, MARGIN_TOP, CONTENT_W, 64, text, size,
                   self.t["primary"], bold=True, font=self.display_font)

    def _card(self, slide, left, top, width, height, *, fill=None, border=None):
        """A panel. Text goes INSIDE its own frame, never in a box laid on top —
        two stacked shapes are an overlap, and an overlap is a defect.

        Filled by default rather than outlined. A grey 1pt border around every
        element makes a deck look like a wireframe of itself; a barely-lifted
        surface says "this is an object" without drawing attention to the
        saying. There is no accent bar along an edge: a stripe on one side of a card
        is the other half of the generated-deck look. Headings inside the
        panel carry the colour instead.
        """
        from pptx.enum.text import MSO_ANCHOR
        from pptx.util import Pt

        left, top, width, height = snap(left), snap(top), snap(width), snap(height)
        shape = slide.shapes.add_shape(1, Pt(left), Pt(top), Pt(width), Pt(height))
        shape.fill.solid()
        shape.fill.fore_color.rgb = _rgb(fill or self.t["surface"])
        if border:
            shape.line.color.rgb = _rgb(border)
            shape.line.width = Pt(1)
        else:
            shape.line.fill.background()
        shape.shadow.inherit = False
        frame = shape.text_frame
        frame.word_wrap = True
        frame.margin_left = frame.margin_right = Pt(24)
        frame.margin_top = frame.margin_bottom = Pt(24)
        # Top, not the autoshape default of middle. Centred vertically, a card
        # with two lines sits its content lower than a card with three, so a row
        # of metrics has its numbers on four different baselines — the one thing
        # a dashboard row exists to make comparable.
        frame.vertical_anchor = MSO_ANCHOR.TOP
        return shape

    def _lines(self, frame, items, size, color, *, first=True, bold=False,
               space=12, prefix="", align="left"):
        from pptx.enum.text import PP_ALIGN
        from pptx.util import Pt

        # Alignment is set explicitly on EVERY paragraph, never inherited.
        # An autoshape's text defaults to centred, so the first line of a card
        # came out centred while every line added after it came out left — the
        # KPI values and the matrix headings were centred above their own
        # left-aligned body copy. Nothing in the file is wrong by any check;
        # it just looks broken.
        alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER,
                     "right": PP_ALIGN.RIGHT}[align]
        for i, line in enumerate(items):
            p = frame.paragraphs[0] if (first and i == 0) else frame.add_paragraph()
            p.text = str(line) if prefix else f"{line}"
            p.alignment = alignment
            if prefix:
                # A real bullet with a hanging indent: typed into the text, a long
                # point's second line began under the dash instead of under its words.
                from pptx.oxml.ns import qn
                ppr = p._p.get_or_add_pPr()
                hang = int(size * 1.3) * 12700
                ppr.set("marL", str(hang))
                ppr.set("indent", str(-hang))
                mark = ppr.makeelement(qn("a:buChar"), {"char": prefix.strip()})
                ppr.append(mark)
            p.line_spacing = leading(size)
            for target in (p.font, *(r.font for r in p.runs)):
                target.size = Pt(size)
                target.bold = bold
                target.name = self.body_font
                target.color.rgb = _rgb(color)
            p.space_after = Pt(space)

    # ── layouts ─────────────────────────────────────────────────────────────
    def hero(self, title: str, subtitle: str | None = None) -> "Deck":
        """Opening or full-bleed statement slide. Headline centred by design."""
        c = self._cover()
        s = self._blank(chrome=False, bg=c["bg"])
        title = _headline(title)
        size = _fit_size(title, CONTENT_W, 96, start="h1")
        self._text(s, MARGIN_X, 232, CONTENT_W, 96, title, size,
                   c["text"], bold=True, font=self.display_font)
        if subtitle:
            self._text(s, MARGIN_X, 344, CONTENT_W, 40, subtitle,
                       SCALE["body"], c["muted"])
        return self

    def section(self, title: str, subtitle: str | None = None,
                number: str | None = None) -> "Deck":
        """A divider. Distinct from `hero` so a deck can open once and still
        break into parts without reusing the cover layout."""
        c = self._cover()
        s = self._blank(bg=c["bg"], muted=c["muted"])
        title = _headline(title)
        top = 216
        # The numeral gets its own column rather than sitting behind the title.
        # Ghosting it in the surface tint is not enough on its own: two text
        # boxes on the same ground is an overlap however faint one of them is,
        # and at 160pt it collides with a descender long before a reader would
        # call it texture.
        text_w = CONTENT_W - 352 if number else CONTENT_W
        if number:
            self._text(s, MARGIN_X + CONTENT_W - 320, 96, 320, 208, number,
                       SCALE["mega"], c["ghost"], bold=True,
                       font=self.display_font, align="right")
            self._text(s, MARGIN_X, top - 64, 200, 48, number,
                       SCALE["h3"], c["accent"], bold=True, font=self.display_font)
        size = _fit_size(title, text_w, 72, start="h1")
        self._text(s, MARGIN_X, top, text_w, 72, title, size,
                   c["text"], bold=True, font=self.display_font)
        if subtitle:
            self._text(s, MARGIN_X, top + 88, text_w, 40, subtitle,
                       SCALE["body"], c["muted"])
        return self

    def bullets(self, title: str, items: list[str] | None = None) -> "Deck":
        s = self._blank()
        self._title(s, title)
        if items:
            from pptx.enum.text import MSO_AUTO_SIZE
            from pptx.util import Pt

            height = SLIDE_H - BODY_TOP - 64
            box = s.shapes.add_textbox(Pt(MARGIN_X), Pt(BODY_TOP),
                                       Pt(CONTENT_W), Pt(snap(height)))
            frame = box.text_frame
            frame.word_wrap = True
            frame.auto_size = MSO_AUTO_SIZE.NONE
            size = _fit_list(items, CONTENT_W - 40, height, start="h3", space=16)
            self._lines(frame, items, size, self.t["text"], prefix="–", space=16)
        return self

    def two_column(self, title: str, left: list[str], right: list[str],
                   left_title: str | None = None,
                   right_title: str | None = None) -> "Deck":
        s = self._blank()
        self._title(s, title)
        gap = 32
        col_w = (CONTENT_W - gap) // 2
        for x, heading, items in ((MARGIN_X, left_title, left),
                                  (MARGIN_X + col_w + gap, right_title, right)):
            top = BODY_TOP
            if heading:
                self._text(s, x, top, col_w, 48, heading, SCALE["h3"],
                           self.t["accent"], bold=True, font=self.display_font)
                top += 64
            from pptx.enum.text import MSO_AUTO_SIZE
            from pptx.util import Pt
            height = SLIDE_H - top - 64
            box = s.shapes.add_textbox(Pt(snap(x)), Pt(snap(top)),
                                       Pt(snap(col_w)), Pt(snap(height)))
            frame = box.text_frame
            frame.word_wrap = True
            frame.auto_size = MSO_AUTO_SIZE.NONE
            if items:
                size = _fit_list(items, col_w - 32, height, start="h3")
                self._lines(frame, items, size, self.t["text"], prefix="–")
        return self

    def compare(self, title: str, left_title: str, left: list[str],
                right_title: str, right: list[str]) -> "Deck":
        """Two panelled columns. `two_column` is bare text; this is a contrast,
        so the panels carry the comparison."""
        s = self._blank()
        self._title(s, title)
        gap = 32
        col_w = (CONTENT_W - gap) // 2
        height = SLIDE_H - BODY_TOP - 64
        # One size for both panels: a contrast between two columns that are set
        # in different type reads as one side being more important.
        shared = min(_fit_list(items, col_w - 48, height - GRID - 48 - 60, start="body")
                     for items in (left, right) if items) if (left or right) else SCALE["body"]
        # Both panels end where the longer list ends. A panel stretched to the
        # bottom of the slide around two short lines is a large empty area in
        # one place, which reads as something missing.
        per_line = max(1, int(0.85 * (col_w - 48) / (shared * 0.47)))
        needed = max(sum(max(1, -(-(len(i) + 4) // per_line)) for i in items) * shared
                     * leading(shared) + len(items) * 12 for items in (left, right))
        height = min(height, max(snap(48 + 56 + needed + 32), 200))
        for x, heading, items, colour in (
                (MARGIN_X, left_title, left, self.t["primary"]),
                (MARGIN_X + col_w + gap, right_title, right, self.t["accent"])):
            card = self._card(s, x, BODY_TOP, col_w, height)
            frame = card.text_frame
            self._lines(frame, [heading], SCALE["h3"], colour, bold=True, space=16)
            if items:
                self._lines(frame, items, shared, self.t["text"], first=False,
                            prefix="–")
        return self

    def bento(self, title: str, cards: list) -> "Deck":
        """A grid of panels. Each card is (label, value) or (label, value, note)."""
        s = self._blank()
        self._title(s, title)
        cards = list(cards)[:6]
        cols = _balanced_columns(len(cards), most=3)
        rows = -(-len(cards) // cols)
        gap = 24
        cw = (CONTENT_W - gap * (cols - 1)) // cols
        ch = (SLIDE_H - BODY_TOP - 64 - gap * (rows - 1)) // rows
        for i, card in enumerate(cards):
            label, value, *rest = list(card) + [""]
            note = rest[0] if rest else ""
            x = MARGIN_X + (i % cols) * (cw + gap)
            y = BODY_TOP + (i // cols) * (ch + gap)
            shape = self._card(s, x, y, cw, ch)
            frame = shape.text_frame
            self._lines(frame, [str(label)], SCALE["caption"], self.t["muted"], space=8)
            self._lines(frame, [str(value)],
                        _card_value_size(str(value), cw - 64, ch,
                                         lines_around=2 if note else 1),
                        self.t["text"], first=False, bold=True, space=8)
            if note:
                self._lines(frame, [str(note)], SCALE["caption"],
                            self.t["accent"], first=False, space=0)
        return self

    def kpi(self, title: str, metrics: list) -> "Deck":
        """A dense metric row. Up to 8, as the spec's dashboards require."""
        s = self._blank()
        self._title(s, title)
        metrics = list(metrics)[:8]
        cols = _balanced_columns(len(metrics), most=4)
        rows = -(-len(metrics) // cols)
        gap = 24
        cw = (CONTENT_W - gap * (cols - 1)) // cols
        ch = min(208 if rows == 1 else 176,
                 (SLIDE_H - BODY_TOP - 64 - gap * (rows - 1)) // rows)
        per_line = max(1, int((cw - 48) / (SCALE["caption"] * 0.47)))
        parsed = []
        for metric in metrics:
            label, value, *rest = list(metric) + [""]
            parsed.append((str(label), str(value), str(rest[0]) if rest and rest[0] else ""))
        # One size for every number in the row: "31%" set larger than "861 Gt"
        # beside it reads as the more important figure, which it is not.
        value_size = min(_card_value_size(
            value, cw - 64, ch,
            lines_around=-(-len(label) // per_line) + (-(-len(delta) // per_line) if delta else 0))
            for label, value, delta in parsed)
        for i, (label, value, delta) in enumerate(parsed):
            x = MARGIN_X + (i % cols) * (cw + gap)
            y = BODY_TOP + (i // cols) * (ch + gap)
            shape = self._card(s, x, y, cw, ch)
            frame = shape.text_frame
            self._lines(frame, [value], value_size, self.t["text"], bold=True, space=8)
            self._lines(frame, [label], SCALE["caption"], self.t["muted"],
                        first=False, space=4)
            if delta:
                self._lines(frame, [delta], SCALE["caption"],
                            self.t["accent"], first=False, space=0)
        return self

    def timeline(self, title: str, events: list) -> "Deck":
        """Horizontal milestones. Each event is (when, what)."""
        from pptx.util import Pt

        s = self._blank()
        self._title(s, title)
        events = list(events)[:6]
        if not events:
            return self

        axis_y = 296
        rule = s.shapes.add_shape(1, Pt(MARGIN_X), Pt(axis_y), Pt(CONTENT_W), Pt(GRID))
        rule.fill.solid()
        rule.fill.fore_color.rgb = _rgb(self.t["muted"])
        rule.line.fill.background()
        rule.shadow.inherit = False

        slot = CONTENT_W // len(events)
        for i, event in enumerate(events):
            when, what = (list(event) + [""])[:2]
            x = MARGIN_X + i * slot

            # A tick joining each label to the axis. Without it the dates float
            # unattached and the slide is three captions near a line rather than
            # a timeline — legible to a checker, meaningless to a reader.
            #
            # It ABUTS the rule rather than sitting on it: touching edges are
            # not an overlap, so the marker reads as attached without tripping
            # the overlap check, and no auditor rule had to be loosened to
            # accommodate a decoration.
            tick_y = axis_y - GRID if i % 2 == 0 else axis_y + GRID
            tick = s.shapes.add_shape(1, Pt(snap(x)), Pt(tick_y), Pt(GRID), Pt(GRID))
            tick.fill.solid()
            tick.fill.fore_color.rgb = _rgb(self.t["accent"])
            tick.line.fill.background()
            tick.shadow.inherit = False
            # Alternating above/below keeps six labels legible where a single
            # row would collide; the axis is the constant that ties them.
            above = i % 2 == 0
            # 48pt for a 30pt label, not 32: a box sized to the type leaves no
            # room for the frame's own insets, and PowerPoint then clips the
            # descenders. The date and its caption stack without overlapping
            # the axis in either direction.
            self._text(s, x, axis_y - 112 if above else axis_y + 24, slot - 16, 48,
                       str(when), SCALE["h3"], self.t["accent"], bold=True,
                       font=self.display_font)
            self._text(s, x, axis_y - 64 if above else axis_y + 72, slot - 16, 56,
                       str(what), SCALE["caption"], self.t["text"])
        return self

    def process(self, title: str, steps: list[str]) -> "Deck":
        """Numbered stages, left to right."""
        s = self._blank()
        self._title(s, title)
        steps = list(steps)[:6]
        if not steps:
            return self
        gap = 24
        cw = (CONTENT_W - gap * (len(steps) - 1)) // len(steps)
        ch = 232
        # One size for the whole row, set by the step that needs the most room.
        size = min(_fit_list([str(step)], cw - 48, ch - GRID - 48 - 56,
                             start="body", space=0, prefix_len=0)
                   for step in steps)
        for i, step in enumerate(steps):
            x = MARGIN_X + i * (cw + gap)
            shape = self._card(s, x, BODY_TOP + 32, cw, ch)
            frame = shape.text_frame
            self._lines(frame, [f"{i + 1}"], SCALE["h2"], self.t["accent"],
                        bold=True, space=8)
            self._lines(frame, [str(step)], size, self.t["text"],
                        first=False, space=0)
        return self

    def table(self, title: str, rows: list[list], header: bool = True) -> "Deck":
        """A real table. The spec asks for 15+ row comparisons, so this paginates
        rather than shrinking type past the readability floor."""
        from pptx.enum.text import PP_ALIGN
        from pptx.util import Pt

        rows = [list(r) for r in rows if r]
        if not rows:
            return self
        head, body = (rows[0], rows[1:]) if header else (None, rows)

        # 11 body rows is what fits at 16pt inside the content area. Beyond that
        # the deck gains a slide; it never gains 9pt text.
        per_slide = 11
        pages = [body[i:i + per_slide] for i in range(0, len(body), per_slide)] or [[]]
        for page_no, page in enumerate(pages):
            s = self._blank()
            caption = title if len(pages) == 1 else f"{title} ({page_no + 1}/{len(pages)})"
            self._title(s, caption)

            data = ([head] if head else []) + page
            n_rows, n_cols = len(data), max(len(r) for r in data)
            height = snap(min(SLIDE_H - BODY_TOP - 64, 40 * n_rows))
            frame = s.shapes.add_table(n_rows, n_cols, Pt(MARGIN_X), Pt(BODY_TOP),
                                       Pt(CONTENT_W), Pt(height))
            tbl = frame.table
            tbl.first_row = bool(head)
            tbl.horz_banding = False
            cell_size = SCALE["small"] if n_rows <= 7 else SCALE["caption"]
            right = _right_columns(data, bool(head))
            for r, row in enumerate(data):
                for c in range(n_cols):
                    cell = tbl.cell(r, c)
                    cell.text = str(row[c]) if c < len(row) else ""
                    para = cell.text_frame.paragraphs[0]
                    is_head = head is not None and r == 0
                    if c in right:
                        para.alignment = PP_ALIGN.RIGHT
                    # On the runs too: PowerPoint ignores a paragraph's own default type,
                    # so a table set that way came out in the template's 18pt black.
                    for font in (para.font, *(x.font for x in para.runs)):
                        font.size = Pt(cell_size)
                        font.name = self.body_font
                        font.bold = is_head
                        font.color.rgb = _rgb(self.t["primary"] if is_head
                                              else self.t["text"])
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = _rgb(
                        self.t["surface"] if is_head else self.t["bg"])
                    cell.margin_left = cell.margin_right = Pt(12)
                    _cell_borders(cell, self.t["line"])
        return self

    def chart(self, title: str, categories: list, series: dict,
              kind: str = "bar") -> "Deck":
        """A native, editable chart — not a picture of one."""
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
        from pptx.util import Pt

        kinds = {
            "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
            "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
            "hbar": XL_CHART_TYPE.BAR_CLUSTERED,
            "line": XL_CHART_TYPE.LINE_MARKERS,
            "area": XL_CHART_TYPE.AREA,
            "pie": XL_CHART_TYPE.PIE,
            "doughnut": XL_CHART_TYPE.DOUGHNUT,
            "scatter": XL_CHART_TYPE.XY_SCATTER,
        }
        s = self._blank()
        self._title(s, title)

        data = CategoryChartData()
        data.categories = list(categories)
        for name, values in series.items():
            data.add_series(str(name), tuple(values))

        height = snap(SLIDE_H - BODY_TOP - 64)
        frame = s.shapes.add_chart(kinds.get(kind, kinds["bar"]), Pt(MARGIN_X),
                                   Pt(BODY_TOP), Pt(CONTENT_W), Pt(height), data)
        chart = frame.chart
        chart.has_title = False
        palette = [self.t["primary"], self.t["accent"],
                   mix(self.t["primary"], self.t["text"], 0.5),
                   mix(self.t["accent"], self.t["bg"], 0.5),
                   self.t["muted"]]
        try:
            if kind in ("pie", "doughnut"):
                for i, point in enumerate(chart.plots[0].series[0].points):
                    point.format.fill.solid()
                    point.format.fill.fore_color.rgb = _rgb(palette[i % len(palette)])
                    point.format.line.color.rgb = _rgb(self.t["bg"])
            else:
                for i, ser in enumerate(chart.plots[0].series):
                    ser.format.fill.solid()
                    ser.format.fill.fore_color.rgb = _rgb(palette[i % len(palette)])
                    if kind in ("line", "scatter"):
                        ser.format.line.color.rgb = _rgb(palette[i % len(palette)])
        except Exception:
            pass
        if len(series) > 1 or kind in ("pie", "doughnut"):
            chart.has_legend = True
            chart.legend.position = (XL_LEGEND_POSITION.RIGHT if kind in ("pie", "doughnut")
                                     else XL_LEGEND_POSITION.BOTTOM)
            chart.legend.include_in_layout = False
            chart.legend.font.size = Pt(SCALE["body"] if kind in ("pie", "doughnut") else SCALE["caption"])
            chart.legend.font.color.rgb = _rgb(self.t["text"])
        chart.font.name = self.body_font
        # A bare chart makes the reader estimate every bar against the axis.
        # One series (or any pie) gets its values printed on it; several
        # series would turn that into clutter, so they keep the legend only.
        if len(series) == 1 or kind in ("pie", "doughnut"):
            from pptx.enum.chart import XL_LABEL_POSITION
            plot = chart.plots[0]
            plot.has_data_labels = True
            labels = plot.data_labels
            labels.show_value = True
            labels.font.size = Pt(SCALE["caption"])
            labels.font.bold = True
            if kind in ("pie", "doughnut"):
                for i, point in enumerate(plot.series[0].points):
                    slice_colour = palette[i % len(palette)]
                    ink = max((self.t["bg"], self.t["text"]),
                              key=lambda c: contrast_ratio(c, slice_colour))
                    point.data_label.font.color.rgb = _rgb(ink)
                    point.data_label.font.size = Pt(SCALE["caption"])
                    point.data_label.font.bold = True
            else:
                labels.font.color.rgb = _rgb(self.t["text"])
                if kind in ("bar", "column", "hbar"):
                    labels.position = XL_LABEL_POSITION.OUTSIDE_END
        try:
            for axis in (chart.category_axis, chart.value_axis):
                axis.tick_labels.font.size = Pt(SCALE["caption"])
                axis.tick_labels.font.color.rgb = _rgb(self.t["muted"])
                axis.format.line.color.rgb = _rgb(self.t["line"])
            chart.value_axis.has_major_gridlines = True
            chart.value_axis.major_gridlines.format.line.color.rgb = _rgb(self.t["line"])
            chart.value_axis.format.line.fill.background()
        except Exception:
            # Pie and doughnut have no axes. Styling them is optional; failing
            # the whole deck over it is not.
            pass
        return self

    def code(self, title: str, source: str, caption: str | None = None) -> "Deck":
        """Monospaced source on a panel. Never wrapped — wrapped code is wrong."""
        from pptx.util import Pt

        s = self._blank()
        self._title(s, title)
        height = snap(SLIDE_H - BODY_TOP - (96 if caption else 64))
        panel = self._card(s, MARGIN_X, BODY_TOP, CONTENT_W, height)
        frame = panel.text_frame
        frame.word_wrap = False
        lines = source.replace("\t", "    ").split("\n")
        size = SCALE["caption"] if len(lines) > 14 else SCALE["body"]
        for i, line in enumerate(lines):
            p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            p.text = line or " "
            p.font.size = Pt(size)
            p.font.name = self.mono_font
            p.font.color.rgb = _rgb(self.t["text"])
            p.space_after = Pt(0)
        if caption:
            self._text(s, MARGIN_X, SLIDE_H - 96, CONTENT_W, 32, caption,
                       SCALE["caption"], self.t["muted"])
        return self

    def quote(self, text: str, attribution: str | None = None) -> "Deck":
        s = self._blank()
        size = _fit_size(text, CONTENT_W - 64, 160, start="h2")
        self._text(s, MARGIN_X, 184, CONTENT_W, 160, f"“{text}”",
                   size, self.t["text"], font=self.display_font)
        if attribution:
            self._text(s, MARGIN_X, 376, CONTENT_W, 40, f"— {attribution}",
                       SCALE["body"], self.t["accent"])
        return self

    def matrix(self, title: str, quadrants: list) -> "Deck":
        """A 2x2. Each quadrant is (heading, [items]) — SWOT, risk, effort/impact."""
        s = self._blank()
        self._title(s, title)
        quadrants = list(quadrants)[:4]
        gap = 24
        cw = (CONTENT_W - gap) // 2
        ch = (SLIDE_H - BODY_TOP - 64 - gap) // 2
        accents = [self.t["primary"], self.t["accent"],
                   self.t["muted"], self.t["text"]]
        for i, quadrant in enumerate(quadrants):
            heading, items = (list(quadrant) + [[]])[:2]
            x = MARGIN_X + (i % 2) * (cw + gap)
            y = BODY_TOP + (i // 2) * (ch + gap)
            card = self._card(s, x, y, cw, ch)
            frame = card.text_frame
            self._lines(frame, [str(heading)], SCALE["h3"], accents[i % 4],
                        bold=True, space=12)
            if items:
                self._lines(frame, [str(v) for v in items], SCALE["caption"],
                            self.t["text"], first=False, space=6, prefix="–")
        return self

    def appendix(self, title: str, rows: list) -> "Deck":
        """Dense reference material: two columns of label/value pairs."""
        s = self._blank()
        self._title(s, title)
        rows = [tuple(r) for r in rows][:16]
        gap = 32
        col_w = (CONTENT_W - gap) // 2
        half = -(-len(rows) // 2)
        for col, chunk in enumerate((rows[:half], rows[half:])):
            if not chunk:
                continue
            from pptx.enum.text import MSO_AUTO_SIZE
            from pptx.util import Pt
            x = MARGIN_X + col * (col_w + gap)
            height = snap(SLIDE_H - BODY_TOP - 64)
            box = s.shapes.add_textbox(Pt(snap(x)), Pt(BODY_TOP),
                                       Pt(snap(col_w)), Pt(height))
            frame = box.text_frame
            frame.word_wrap = True
            frame.auto_size = MSO_AUTO_SIZE.NONE
            self._lines(frame, [f"{k}   {v}" for k, v in chunk],
                        SCALE["caption"], self.t["text"], space=8)
        return self

    # ── compatibility ───────────────────────────────────────────────────────
    # The previous API. Kept because the themed-documents skill and existing
    # generated scripts call them by these names; renaming would break every
    # deck the model already knows how to write.
    def cover(self, title: str, subtitle: str | None = None) -> "Deck":
        return self.hero(title, subtitle)

    def slide(self, title: str, bullets: list[str] | None = None) -> "Deck":
        return self.bullets(title, bullets)

    def notes(self, text: str) -> "Deck":
        """Speaker notes for the slide just added. What the presenter SAYS goes
        here, never in a text box on the slide."""
        slides = self.prs.slides
        if len(slides):
            slides[len(slides) - 1].notes_slide.notes_text_frame.text = str(text)
        return self

    def placeholders(self) -> list[str]:
        """Text that still reads as a gap to fill: [brackets], lorem, TODO, xxx."""
        found = []
        for n, slide in enumerate(self.prs.slides, start=1):
            for shape in slide.shapes:
                text = shape.text_frame.text if shape.has_text_frame else ""
                if getattr(shape, "has_table", False) and shape.has_table:
                    text = " ".join(c.text for row in shape.table.rows for c in row.cells)
                for hit in _PLACEHOLDER.findall(text):
                    found.append(f"slide {n}: {hit}")
        return found

    def save(self, filename: str | None = None) -> str:
        target = filename or self.filename
        self.prs.save(target)
        # Printed, so the model sees it in the run output and tells the user.
        # A deck that ships "[Amount you are raising]" as if finished is worse
        # than one that says plainly which gaps are left.
        gaps = self.placeholders()
        if gaps:
            print("primnox_docs: left for the user to fill: " + "; ".join(gaps[:12]))
        return target


_PLACEHOLDER = re.compile(
    r"\[[^\]\n]{1,60}\]|\blorem\b|\bipsum\b|\bTODO\b|\bTBD\b|\bx{3,}\b", re.I)


# ── PDF ──────────────────────────────────────────────────────────────────────
# reportlab's built-in Helvetica is a Latin-1 font. Hindi, Chinese or Korean
# text in it comes out as black squares, and nothing warns the model, which
# reports a finished PDF. So text Helvetica cannot draw goes to a system
# TrueType font that can. Right-to-left shaping (Arabic, Hebrew) is not done by
# reportlab, so those letters show but join and run left-to-right.
# Noto has a file for each script, without Latin letters: what a paragraph needs besides comes from another (Report._para).
_INDIAN = ("Devanagari", "Telugu", "Tamil", "Kannada", "Bengali", "Gujarati", "Gurmukhi", "Malayalam", "Oriya", "Sinhala")
_PDF_FONTS = (
    # (matches, regular files, bold files): the first file there is that has all the letters. Linux and macOS ones come after Windows'.
    (re.compile(r"[\u3040-\u30ff]"), ("YuGothR.ttc", "yugothr.ttc", "ipagp.ttf", "ipag.ttf", "wqy-zenhei.ttc", "Arial Unicode.ttf"), ("YuGothB.ttc",)),
    (re.compile(r"[\u1100-\u11ff\uac00-\ud7af]"), ("malgun.ttf", "NanumGothic.ttf", "Arial Unicode.ttf"), ("malgunbd.ttf", "NanumGothicBold.ttf")),
    (re.compile(r"[\u3400-\u9fff\uf900-\ufaff]"), ("msyh.ttc", "wqy-zenhei.ttc", "wqy-microhei.ttc", "ipagp.ttf", "Arial Unicode.ttf"), ("msyhbd.ttc",)),
    (re.compile(r"[\u0900-\u0dff]"), ("Nirmala.ttc", *(f"NotoSans{s}-Regular.ttf" for s in _INDIAN)), ("NirmalaB.ttc", "Nirmala.ttc", *(f"NotoSans{s}-Bold.ttf" for s in _INDIAN))),
    # Whatever is left. It left out what stands between the dashes and the trade mark, and the rupee stands there: every ₹ in a PDF was a
    # black square, and nothing said so (found 2026-12-31).
    (re.compile(""), ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"), ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf")),
)
_FONT_DIRS = ("C:/Windows/Fonts", "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu",
              "/usr/share/fonts/truetype/wqy", "/usr/share/fonts/wqy-zenhei", "/usr/share/fonts/wqy-microhei",
              "/usr/share/fonts/opentype/ipafont-gothic", "/usr/share/fonts/truetype/nanum", "/usr/share/fonts/truetype/noto",
              "/Library/Fonts", "/System/Library/Fonts/Supplemental",
              *filter(None, [os.environ.get("PRIMNOX_FONTS")]))         # where there is no system's folder to put them in (web/machine/lambda)
_registered: dict[str, str] = {}


def _pdf_font(sample: str, bold: bool = False) -> str:
    """The font name to use for `sample`: Helvetica when it can draw it all."""
    import os
    base = "Helvetica-Bold" if bold else "Helvetica"
    try:
        sample.encode("cp1252")
        return base
    except UnicodeEncodeError:
        pass
    # The one with the most of the letters that Helvetica hasn't, when none has them all.
    foreign = [ch for ch in sample if not _latin(ch)]
    best, most = "", 0
    for pattern, regular, heavy in _PDF_FONTS:
        if not pattern.search(sample):
            continue
        for filename in (heavy if bold else regular) + (regular if bold else ()):
            for folder in _FONT_DIRS:
                path = os.path.join(folder, filename)
                if not os.path.isfile(path):
                    continue
                from reportlab.pdfbase import pdfmetrics
                if path not in _registered:
                    from reportlab.pdfbase.ttfonts import TTFont
                    name = "pnx-" + re.sub(r"\W", "", filename)
                    try:
                        pdfmetrics.registerFont(TTFont(name, path))
                        # So that <b> in a text doesn't end the whole document: it is drawn as the rest.
                        pdfmetrics.registerFontFamily(name, normal=name, bold=name, italic=name, boldItalic=name)
                    except Exception:
                        continue
                    _registered[path] = name
                # One without these letters draws an empty box for each: DejaVu stood in for Chinese where that font was missing.
                have = pdfmetrics.getFont(_registered[path]).face.charToGlyph
                if all(ord(ch) in have or ch.isspace() for ch in sample):
                    return _registered[path]
                if (n := sum(ord(ch) in have for ch in foreign)) > most or not best:
                    best, most = _registered[path], n
    return best or base


def _latin(ch: str) -> bool:
    """Helvetica can draw it."""
    try:
        ch.encode("cp1252")
        return True
    except UnicodeEncodeError:
        return False


def _draws(font: str, ch: str) -> bool:
    if font.startswith("Helvetica"):
        return _latin(ch)
    from reportlab.pdfbase import pdfmetrics
    return ch.isspace() or ord(ch) in pdfmetrics.getFont(font).face.charToGlyph


def _runs(text: str, font: str, bold: bool = False) -> list[tuple[str, str]]:
    """The text in pieces, each with a font that has its letters: `font` wherever it does."""
    out: list[tuple[str, str]] = []
    for ch in text:
        if _draws(font, ch):
            use = font
        elif out and out[-1][0] != font and _draws(out[-1][0], ch):
            use = out[-1][0]
        else:
            use = _pdf_font(ch, bold)
        if out and out[-1][0] == use:
            out[-1] = (use, out[-1][1] + ch)
        else:
            out.append((use, ch))
    return out


def _joined(text: str) -> bool:
    """Letters of an Indian script change with their neighbours, which takes HarfBuzz. Without it they stand one after the other."""
    if not re.search(r"[\u0900-\u0dff]", text):
        return False
    try:
        import uharfbuzz  # noqa: F401
        return True
    except ImportError:
        return False


def _join_by_font() -> None:
    """reportlab joins a word by the numbers its first font has for the letters, and draws each part with that part's own font. The comma behind a Telugu
    word is from another font, and came out as some letter of it (found 2026-12-31). So each stretch of one font is joined by itself."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfbase.ttfonts import makeShapedFragWord
    from reportlab.platypus import paragraph

    whole = paragraph.shapeFragWord
    if getattr(whole, "by_font", False):
        return

    def shape(word, *args, **more):
        parts: list[tuple[str, list]] = []
        for piece in word[1:]:
            font = "" if hasattr(piece[0], "cbDefn") else piece[0].fontName     # "": a picture in the line
            if parts and parts[-1][0] == font:
                parts[-1][1].append(piece)
            else:
                parts.append((font, [piece]))
        if len(parts) < 2 or hasattr(word[1][1], "__shapeData__"):
            return whole(word, *args, **more)
        width, out, joined = word[0], [], False
        for font, pieces in parts:
            if font:
                plain = sum(stringWidth(text, f.fontName, f.fontSize) for f, text in pieces)
                done = whole([plain, *pieces], *args, **more)
                if type(done) is not list:
                    joined, width, pieces = True, width + done[0] - plain, done[1:]
            out += pieces
        return makeShapedFragWord(word)([width, *out]) if joined else word      # its type says whether a space follows

    shape.by_font = True
    paragraph.shapeFragWord = shape


def _shared_out(total: float, share: list[int], least: list[float]) -> list[float]:
    """Widths of columns: by how much is in each, and none narrower than its longest word ("Monda-y", "4,50,00-0", 2026-12-31)."""
    if sum(least) >= total:
        return [total * x / sum(least) for x in least]
    wide, fixed = [0.0] * len(share), set()
    while len(fixed) < len(share):
        rest = total - sum(wide[c] for c in fixed)
        parts = sum(x for c, x in enumerate(share) if c not in fixed)
        for c in set(range(len(share))) - fixed:
            wide[c] = rest * share[c] / parts
        low = [c for c in range(len(share)) if c not in fixed and wide[c] < least[c]]
        if not low:
            break
        for c in low:
            wide[c] = least[c]
        fixed |= set(low)
    spare = (total - sum(wide)) / len(wide)
    return [w + spare for w in wide]


class Report:
    """A themed PDF.

        r = Report("deep_sea.pdf", theme="paper", title="Bioluminescence")
        r.heading("Why it glows"); r.text("…"); r.bullets(["a", "b"]); r.save()
    """

    def __init__(self, filename: str, theme: str | None = None,
                 title: str | None = None, subtitle: str | None = None) -> None:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate

        self.filename = filename
        self.t = globals()["theme"](theme or PAGE_THEME)
        self.story: list = []
        self._doc = SimpleDocTemplate(
            filename, pagesize=A4,
            leftMargin=22 * mm, rightMargin=22 * mm,
            topMargin=22 * mm, bottomMargin=20 * mm,
            title=title or filename,
        )
        self._label = title or ""
        if title:
            self.title(title, subtitle)

    def _colour(self, hex6: str):
        from reportlab.lib.colors import HexColor

        return HexColor(f"#{hex6}")

    def _style(self, name, size, colour, leading=None, bold=False, space=6, sample=""):
        from reportlab.lib.styles import ParagraphStyle

        # A sign among Latin letters (₹, →, ✓) is drawn in another font by itself: the letters stay as they are everywhere else.
        letters = "".join(ch for ch in sample if _latin(ch) or ch.isalpha() or "\u0900" <= ch <= "\u0dff")
        return ParagraphStyle(
            name, fontName=_pdf_font(letters, bold), shaping=int(_joined(sample)),
            fontSize=size, leading=leading or size * 1.45,
            textColor=self._colour(colour), spaceAfter=space,
        )

    def _para(self, text, style, **more):
        """A paragraph in which no letter is a box, as far as this computer's fonts go. Its markup stays as it is."""
        from reportlab.platypus import Paragraph

        if style.shaping:
            _join_by_font()
        text, bold = str(text), "old" in style.fontName
        if not all(_draws(style.fontName, ch) for ch in text):
            from html import unescape

            def drawn(n: int, part: str) -> str:
                if not n % 2:
                    return "".join(t if f == style.fontName else f'<font name="{f}">{t}</font>' for f, t in _runs(part, style.fontName, bold))
                sign = unescape(part)               # "&amp;" is one letter, and a font for Hindi alone hasn't got it
                return part if part[0] == "<" or len(sign) > 1 or _draws(style.fontName, sign) else f'<font name="{_pdf_font(sign, bold)}">{part}</font>'
            text = "".join(drawn(n, part) for n, part in enumerate(re.split(r"(<[^<>]*>|&#?\w+;)", text)))
        return Paragraph(text, style, **more)

    def title(self, text: str, subtitle: str | None = None) -> "Report":
        from reportlab.platypus import Spacer

        self.story.append(self._para(text, self._style("t", 26, self.t["text"], leading=30, bold=True, space=4, sample=text)))
        if subtitle:
            self.story.append(self._para(subtitle, self._style("st", 12, self.t["muted"], sample=subtitle)))
        self.story.append(Spacer(1, 14))
        return self

    def heading(self, text: str, level: int = 1) -> "Report":
        size, colour = (15, self.t["primary"]) if level <= 1 else (12, self.t["text"])
        style = self._style("h", size, colour, leading=size * 1.25, bold=True, space=5, sample=text)
        style.spaceBefore = 18 if level <= 1 else 12
        style.keepWithNext = 1      # never alone at the foot of a page
        self.story.append(self._para(text, style))
        return self

    def callout(self, text: str) -> "Report":
        """The one thing to take away, on a quiet panel."""
        from reportlab.platypus import Spacer

        style = self._style("c", 11, self.t["text"], space=0, sample=text)
        style.backColor = self._colour(surfaces(self.t)["surface"])
        style.borderPadding = 10
        style.leftIndent = style.rightIndent = 10
        self.story += [Spacer(1, 14), self._para(text, style), Spacer(1, 18)]
        return self

    def picture(self, path: str, caption: str | None = None) -> "Report":
        from reportlab.lib.utils import ImageReader
        from reportlab.platypus import Image, KeepTogether, Spacer

        w, h = ImageReader(path).getSize()
        scale = min(self._doc.width / w, self._doc.height * 0.6 / h)
        parts = [Image(path, width=w * scale, height=h * scale, hAlign="LEFT"), Spacer(1, 4)]
        if caption:
            parts.append(self._para(caption, self._style("cap", 9, self.t["muted"], space=10, sample=caption)))
        self.story.append(KeepTogether(parts))
        return self

    def text(self, body: str) -> "Report":
        self.story.append(self._para(body, self._style("p", 10.5, self.t["text"], space=8, sample=body)))
        return self

    def bullets(self, items: list[str]) -> "Report":
        # A hanging indent: a long point's second line starts under its words, not its mark.
        style = self._style("b", 10.5, self.t["text"], space=4, sample="".join(str(i) for i in items))
        style.leftIndent, style.bulletIndent = 14, 2
        for item in items:
            self.story.append(self._para(item, style, bulletText="\u2022"))
        return self

    def table(self, rows: list[list], header: bool = True) -> "Report":
        from reportlab.platypus import Table, TableStyle

        if not rows:
            return self
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import Spacer

        width = max(len(r) for r in rows)
        right = _right_columns(rows, header)
        everything = "".join(str(c) for r in rows for c in r)
        share = [min(40, max([8] + [len(str(r[c])) for r in rows if c < len(r)])) for c in range(width)]
        # Cells are paragraphs, so a long one wraps. Plain strings ran off the page's edge. A table with too many columns for its words gets
        # smaller letters before a word is cut.
        for size in (9.5, 8.5, 7.5):
            plain = self._style("td", size, self.t["text"], leading=size * 1.37, space=0, sample=everything)
            head = self._style("th", size, self.t["primary"], leading=size * 1.37, bold=True, space=0, sample=everything)

            def cell(n, c, value):
                style = head if header and n == 0 else plain
                return self._para(value, ParagraphStyle(f"{style.name}r", parent=style, alignment=2) if c in right else style)

            cells = [[cell(n, c, r[c] if c < len(r) else "") for c in range(width)] for n, r in enumerate(rows)]
            # An address in a cell may be longer than any column: that one is cut.
            least = [min(self._doc.width * 0.45, max(row[c].minWidth() for row in cells) + 13) for c in range(width)]
            if sum(least) <= self._doc.width:
                break
        t = Table(cells, colWidths=_shared_out(self._doc.width, share, least), hAlign="LEFT", repeatRows=1 if header else 0)
        s = surfaces(self.t)
        commands = [("LINEBELOW", (0, 0), (-1, -1), 0.5, self._colour(s["line"])), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
        if header:
            commands.append(("BACKGROUND", (0, 0), (-1, 0), self._colour(s["surface"])))
        t.setStyle(TableStyle(commands))
        self.story += [Spacer(1, 4), t, Spacer(1, 10)]
        return self

    def _paint(self, canvas, doc):
        """The page's own background, drawn before anything else.

        A dark theme needs it — reportlab's page is white, and light text on
        white is an invisible document. Drawn on every page rather than once,
        because a second page would otherwise arrive blank-white."""
        from reportlab.lib.units import mm

        canvas.saveState()
        canvas.setFillColor(self._colour(self.t["bg"]))
        canvas.rect(0, 0, doc.pagesize[0], doc.pagesize[1], stroke=0, fill=1)
        canvas.setFillColor(self._colour(self.t["muted"]))
        # The document's name on every page after the first, and the number on all of them.
        if doc.page > 1 and self._label:
            x = 22 * mm
            for font, piece in _runs(self._label[:80], _pdf_font(self._label)):
                canvas.setFont(font, 8.5)
                canvas.drawString(x, 11 * mm, piece, **({"shaping": True} if _joined(piece) else {}))
                x += canvas.stringWidth(piece, font, 8.5)
        canvas.setFont("Helvetica", 8.5)
        canvas.drawRightString(doc.pagesize[0] - 22 * mm, 11 * mm, str(doc.page))
        canvas.restoreState()

    def save(self, filename: str | None = None) -> str:
        if filename:
            self._doc.filename = filename
        self._doc.build(self.story, onFirstPage=self._paint, onLaterPages=self._paint)
        return filename or self.filename


# ── Word ─────────────────────────────────────────────────────────────────────
# A document someone prints or sends on is dark text on a white page unless a theme is asked for.
PAGE_THEME = "executive"


def _number_like(value) -> bool:
    """A cell that lines up on the right: 1,200 · ₹2,800 · 12% · -4.5"""
    return bool(re.fullmatch(r"\s*[-–(]?\s*[^\w\s.,-]{0,3}\s*-?\d[\d,.]*\s*(?:%|[A-Za-z]{1,3})?\)?\s*", str(value)))


def _right_columns(rows: list[list], header: bool) -> set[int]:
    body = rows[1:] if header else rows
    width = max((len(r) for r in rows), default=0)
    out = set()
    for c in range(width):
        cells = [str(r[c]).strip() for r in body if c < len(r) and str(r[c]).strip()]
        if cells and all(_number_like(x) for x in cells):
            out.add(c)
    return out


def style_docx(document, t: dict) -> None:
    """Set the document's own styles, so headings appear in Word's navigation and a
    table of contents works, and changing a style changes the whole document."""
    from docx.enum.text import WD_LINE_SPACING
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    def face(style, font, size, colour, before=0, after=0, line=None):
        style.font.name, style.font.size, style.font.bold, style.font.italic = font, Pt(size), False, False
        style.font.color.rgb = RGBColor.from_string(colour)
        props = style.element.get_or_add_rPr()
        fonts = props.find(qn("w:rFonts"))
        if fonts is None:
            fonts = OxmlElement("w:rFonts")
            props.insert(0, fonts)
        # The built-in headings name theme fonts, which win over a plain name.
        for a in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{a}"), None)
        for a in ("ascii", "hAnsi", "cs"):
            fonts.set(qn(f"w:{a}"), font)
        f = style.paragraph_format
        f.space_before, f.space_after = Pt(before), Pt(after)
        if line:
            f.line_spacing_rule, f.line_spacing = WD_LINE_SPACING.MULTIPLE, line

    st = document.styles
    face(st["Normal"], BODY_FONT, 11, t["text"], after=8, line=1.25)
    face(st["Title"], DISPLAY_FONT, 28, t["text"], after=4, line=1.05)
    face(st["Subtitle"], BODY_FONT, 13, t["muted"], after=20, line=1.2)
    for name, size, colour, before, after in (("Heading 1", 18, t["primary"], 24, 6),
                                              ("Heading 2", 14, t["text"], 18, 4),
                                              ("Heading 3", 12, t["text"], 14, 2),
                                              ("Heading 4", 11, t["muted"], 12, 2)):
        face(st[name], DISPLAY_FONT, size, colour, before=before, after=after, line=1.1)
        st[name].paragraph_format.keep_with_next = True
    for name in ("List Bullet", "List Number"):
        face(st[name], BODY_FONT, 11, t["text"], after=4, line=1.25)
    face(st["Intense Quote"], BODY_FONT, 12, t["muted"], before=8, after=12, line=1.35)
    # The built-in title and quote draw blue rules, which belong to no theme here.
    for name in ("Title", "Intense Quote"):
        ppr = st[name].element.get_or_add_pPr()
        for border in ppr.findall(qn("w:pBdr")):
            ppr.remove(border)
    zoom = document.settings.element.find(qn("w:zoom"))
    if zoom is not None and zoom.get(qn("w:percent")) is None:
        zoom.set(qn("w:percent"), "100")      # python-docx's template leaves out what the format requires
    for section in document.sections:
        section.page_width, section.page_height = Cm(21), Cm(29.7)
        section.left_margin = section.right_margin = Cm(2.5)
        section.top_margin, section.bottom_margin = Cm(2.4), Cm(2.2)


def page_numbers(document, t: dict, label: str = "") -> None:
    """"Label · 3" at the foot of every page: the number is a field Word keeps right."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    p = document.sections[0].footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = p.add_run(f"{label}  ·  " if label else "")
    number = p.add_run()
    for kind in ("begin", None, "end"):
        el = OxmlElement("w:fldChar" if kind else "w:instrText")
        if kind:
            el.set(qn("w:fldCharType"), kind)
        else:
            el.text = "PAGE"
        number._r.append(el)
    for r in (run, number):
        r.font.size = Pt(9)
        r.font.color.rgb = RGBColor.from_string(t["muted"])


def docx_table(document, t: dict, rows: list[list], header: bool = True, write=None):
    """Rules between rows and none between columns, numbers on the right, and a header
    row that comes back on the next page."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    def el(tag, **attrs):
        made = OxmlElement(f"w:{tag}")
        for k, v in attrs.items():
            made.set(qn(f"w:{k}"), str(v))
        return made

    s = surfaces(t)
    width = max(len(r) for r in rows)
    right = _right_columns(rows, header)
    table = document.add_table(rows=0, cols=width)
    table.autofit = True
    props = table._tbl.tblPr
    borders = el("tblBorders")
    for side in ("top", "bottom", "insideH"):
        borders.append(el(side, val="single", sz=4, space=0, color=s["line"]))
    margins = el("tblCellMar")
    for side, size in (("top", 70), ("left", 100), ("bottom", 70), ("right", 100)):
        margins.append(el(side, w=size, type="dxa"))
    # Word refuses a table whose properties are out of the schema's order.
    look = props.find(qn("w:tblLook"))
    for part in (borders, margins):
        if look is not None:
            look.addprevious(part)
        else:
            props.append(part)
    layout = props.find(qn("w:tblLayout"))
    if layout is not None:
        props.remove(layout)
        margins.addprevious(layout)
    for n, row in enumerate(rows):
        made = table.add_row()
        trpr = made._tr.get_or_add_trPr()
        trpr.append(el("cantSplit"))
        if header and n == 0:
            trpr.append(el("tblHeader"))
        for c, value in enumerate(list(row) + [""] * (width - len(row))):
            cell = made.cells[c]
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.1
            if c in right:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            write(p, str(value)) if write else p.add_run(str(value))
            for run in p.runs:
                run.font.size = Pt(10)
                if header and n == 0:
                    run.bold = True
                    run.font.color.rgb = RGBColor.from_string(t["primary"])
            if header and n == 0:
                cell._tc.get_or_add_tcPr().append(el("shd", val="clear", color="auto", fill=s["surface"]))
    document.add_paragraph().paragraph_format.space_after = Pt(4)
    return table


class Doc:
    """A themed Word document, built on Word's own styles.

        d = Doc("brief.docx", title="Urban Heat Islands", subtitle="A short briefing")
        d.heading("Causes"); d.text("…"); d.table([["Surface", "Peak"], ["Asphalt", "60 C"]])
        print(d.save())
    """

    def __init__(self, filename: str, theme: str | None = None,
                 title: str | None = None, subtitle: str | None = None) -> None:
        import docx

        self.filename = filename
        self.t = globals()["theme"](theme or PAGE_THEME)
        self.document = docx.Document()
        style_docx(self.document, self.t)
        self._paint_page()
        self._label = title or ""
        if title:
            self.document.core_properties.title = title
            self.title(title, subtitle)

    def _paint_page(self) -> None:
        """Word ignores a background colour unless it is told to display one,
        which is a document setting rather than a property of the colour."""
        from docx.oxml.ns import qn
        from docx.oxml import OxmlElement

        if self.t["bg"].upper() == "FFFFFF":
            return
        root = self.document.element
        background = OxmlElement("w:background")
        background.set(qn("w:color"), self.t["bg"])
        root.insert(0, background)

        settings = self.document.settings.element
        display = OxmlElement("w:displayBackgroundShape")
        # The schema fixes the order of settings: this one follows the zoom.
        zoom = settings.find(qn("w:zoom"))
        if zoom is not None:
            zoom.addnext(display)
        else:
            settings.insert(0, display)

    def title(self, text: str, subtitle: str | None = None) -> "Doc":
        self.document.add_paragraph(str(text), style="Title")
        if subtitle:
            self.document.add_paragraph(str(subtitle), style="Subtitle")
        return self

    def heading(self, text: str, level: int = 1) -> "Doc":
        self.document.add_paragraph(str(text), style=f"Heading {max(1, min(4, int(level)))}")
        return self

    def text(self, body: str) -> "Doc":
        for part in str(body).split("\n\n"):
            if part.strip():
                self.document.add_paragraph(part.strip())
        return self

    def bullets(self, items: list[str]) -> "Doc":
        for item in items:
            self.document.add_paragraph(str(item), style="List Bullet")
        return self

    def steps(self, items: list[str]) -> "Doc":
        for item in items:
            self.document.add_paragraph(str(item), style="List Number")
        return self

    def table(self, rows: list[list], header: bool = True) -> "Doc":
        if rows:
            docx_table(self.document, self.t, rows, header)
        return self

    def callout(self, text: str, label: str | None = None) -> "Doc":
        """The one thing to take away, on a quiet panel. Once or twice in a document."""
        from docx.shared import RGBColor

        table = docx_table(self.document, self.t, [[""]], header=False)
        p = table.rows[0].cells[0].paragraphs[0]
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        shade = OxmlElement("w:shd")
        for k, v in (("val", "clear"), ("color", "auto"), ("fill", surfaces(self.t)["surface"])):
            shade.set(qn(f"w:{k}"), v)
        table.rows[0].cells[0]._tc.get_or_add_tcPr().append(shade)
        if label:
            run = p.add_run(f"{label}  ")
            run.bold = True
            run.font.color.rgb = RGBColor.from_string(self.t["primary"])
        p.add_run(str(text))
        return self

    def picture(self, path: str, caption: str | None = None) -> "Doc":
        from docx.shared import Cm, Pt, RGBColor

        self.document.add_picture(path, width=Cm(16))
        self.document.paragraphs[-1].paragraph_format.keep_with_next = bool(caption)
        if caption:
            run = self.document.add_paragraph().add_run(caption)
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor.from_string(self.t["muted"])
        return self

    def save(self, filename: str | None = None) -> str:
        target = filename or self.filename
        if not self.document.sections[0].footer.paragraphs[0].runs:
            page_numbers(self.document, self.t, self._label)
        self.document.save(target)
        return target


# ── Excel ────────────────────────────────────────────────────────────────────
_REF = re.compile(r"\[([^\[\]]+)\]")


def _work_out(expression: str) -> float | None:
    """The value of a sum of plain numbers, so a formula can be stored with its answer.

    A workbook holds a formula and its last result. Written with no result, every reader
    but Excel (Primnox's own table view, a phone preview) shows 0 or the formula."""
    import ast
    import operator as op
    ops = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
           ast.USub: op.neg, ast.UAdd: op.pos}

    def walk(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            return ops[type(n.op)](walk(n.left), walk(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in ops:
            return ops[type(n.op)](walk(n.operand))
        raise ValueError(expression)
    try:
        return walk(ast.parse(expression, mode="eval").body)
    except ZeroDivisionError:
        return None


class Sheet:
    """A themed Excel workbook whose formulas work and already show their answers.

        s = Sheet("budget.xlsx", title="Trip budget", currency="₹")
        s.table("Costs", ["Item", "Planned", "Spent"],
                [["Stay", 2800, 2600], ["Food", 1900, 2150]],
                formats={"Planned": "money", "Spent": "money", "Left": "money"},
                formulas={"Left": "=[Planned]-[Spent]"}, total=True)
        s.chart("Costs", x="Item", y=["Planned", "Spent"])
        s.summary([("Spent so far", "Costs.Spent"), ("Left", "Costs.Left")])
        print(s.save())

    Each table is a sheet of its own. Nothing is written until save()."""

    FORMATS = ("text", "int", "number", "money", "percent", "date")
    # Adding these up means nothing, so total=True leaves them out.
    _NO_TOTAL = re.compile(r"\b(?:year|id|no|code|zip|pin|rate|price|age|rank|score)\b", re.I)

    def __init__(self, filename: str, theme: str | None = None, title: str | None = None,
                 subtitle: str | None = None, currency: str = "") -> None:
        self.filename, self.heading, self.subtitle, self.currency = filename, title, subtitle, currency
        self.t = globals()["theme"](theme or PAGE_THEME)
        if self.t["dark"]:
            # Excel's own cells and menus stay white, so a dark sheet is a dark patch in a white one.
            print("primnox_docs: spreadsheets use a light theme; using executive.")
            self.t = globals()["theme"](PAGE_THEME)
        self._tables: dict[str, dict] = {}
        self._charts: list[dict] = []
        self._figures: list[tuple] = []

    def table(self, name: str, columns, rows=None, formats: dict | None = None,
              formulas: dict | None = None, total=False, note: str | None = None) -> "Sheet":
        """`columns` and `rows`, or a pandas DataFrame in place of `columns`. A formula names
        columns in brackets. `total` is True for every number column, or a list of names."""
        if hasattr(columns, "itertuples"):
            frame = columns
            columns = [str(c) for c in frame.columns]
            rows = [list(r) for r in frame.itertuples(index=False, name=None)]
        name = re.sub(r"[\[\]:*?/\\]", " ", str(name)).strip()[:31] or "Sheet"
        if name in self._tables:
            raise ValueError(f"There is already a table called {name!r}; give each its own name.")
        columns = [str(c) for c in columns]
        formulas, formats = dict(formulas or {}), dict(formats or {})
        data = [c for c in columns if c not in formulas]
        everything = columns + [c for c in formulas if c not in columns]
        clean: list[list] = []
        for n, r in enumerate(rows or [], 1):
            r = [r.get(c) for c in data] if isinstance(r, dict) else list(r)
            if len(r) == len(columns) and len(data) != len(columns):
                r = [v for c, v in zip(columns, r) if c not in formulas]
            if len(r) != len(data):
                raise ValueError(f"{name}: row {n} has {len(r)} values for {len(data)} columns ({', '.join(data)}).")
            clean.append(r)
        for c, f in formats.items():
            if c not in everything:
                raise ValueError(f"{name}: there is no column called {c!r} to format.")
            if f not in self.FORMATS:
                raise ValueError(f"{name}: format {f!r} is not one of {', '.join(self.FORMATS)}.")
        for c, f in formulas.items():
            for ref in _REF.findall(f):
                if ref not in everything:
                    raise ValueError(f"{name}: the formula for {c!r} names [{ref}], which is not a column.")
        values = []
        for r in clean:
            row = {c: self._clean(v) for c, v in zip(data, r)}
            for c, f in formulas.items():
                row[c] = self._answer(f, row, c)
            values.append(row)
        kinds = {c: formats.get(c) or self._guess([r[c] for r in values]) for c in everything}
        for c, k in kinds.items():
            if k == "date":
                for r in values:
                    r[c] = self._date(r[c])
        if total is True:
            totals = [c for c in everything if kinds[c] in ("int", "number", "money") and not self._NO_TOTAL.search(c)]
        else:
            totals = [c for c in (total or []) if c in everything]
        self._tables[name] = {"columns": everything, "rows": values, "kinds": kinds,
                              "formulas": formulas, "totals": totals, "note": note}
        return self

    def chart(self, table: str, x: str, y, kind: str = "column", title: str | None = None) -> "Sheet":
        """A native chart beside its table: column, bar, line, area or pie."""
        y = [y] if isinstance(y, str) else list(y)
        t = self._tables.get(table)
        if not t:
            raise ValueError(f"There is no table called {table!r} to chart.")
        for c in [x, *y]:
            if c not in t["columns"]:
                raise ValueError(f"{table} has no column called {c!r}.")
        if kind not in ("column", "bar", "line", "area", "pie"):
            raise ValueError("A chart is column, bar, line, area or pie.")
        self._charts.append({"table": table, "x": x, "y": y, "kind": kind,
                             "title": title or f"{' and '.join(y)} by {x.lower()}"})
        return self

    def summary(self, figures: list) -> "Sheet":
        """Big figures on a first sheet. Each is (label, value) or (label, value, format); the
        value "Costs.Spent" is the total of that column, and stays linked to it."""
        self._figures += [tuple(f) for f in figures]
        return self

    # ── reading what was passed ──
    @staticmethod
    def _clean(v):
        if v is None or (isinstance(v, float) and v != v):
            return None
        if hasattr(v, "to_pydatetime"):
            return v.to_pydatetime()      # pandas
        if hasattr(v, "item") and not isinstance(v, (str, bytes)):
            return v.item()               # numpy
        return v

    @staticmethod
    def _date(v):
        import datetime as dt
        if isinstance(v, str):
            try:
                return dt.datetime.fromisoformat(v.strip())
            except ValueError:
                return v
        return v

    @staticmethod
    def _guess(values: list) -> str:
        import datetime as dt
        have = [v for v in values if v not in (None, "")]
        if not have:
            return "text"
        if all(isinstance(v, (dt.date, dt.datetime))
               or (isinstance(v, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", v)) for v in have):
            return "date"
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in have):
            return "int" if all(float(v).is_integer() for v in have) else "number"
        return "text"

    @staticmethod
    def _answer(formula: str, row: dict, column: str):
        def put(m):
            v = row.get(m.group(1))
            return f"({v if isinstance(v, (int, float)) else 0})"
        try:
            return _work_out(_REF.sub(put, formula.strip().lstrip("=")))
        except (ValueError, SyntaxError):
            raise ValueError(f"The formula for {column!r} can use [column names], numbers and + - * / ( ). "
                             "Work anything else out in Python and write the values.") from None

    # ── writing ──
    def save(self, filename: str | None = None) -> str:
        import datetime as dt

        import xlsxwriter
        from xlsxwriter.utility import xl_col_to_name, xl_rowcol_to_cell

        if not self._tables:
            raise ValueError("Add a table before saving.")
        known = {f"{n}.{c}" for n, table in self._tables.items() for c in table["totals"] if table["rows"]}
        for f in self._figures:
            v = f[1]
            if isinstance(v, str) and v not in known and v.split(".", 1)[0] in self._tables and "." in v:
                raise ValueError(f"{v!r} is not a totalled column. Totals here: "
                                 f"{', '.join(sorted(known)) or 'none (pass total=True to table)'}.")
        target = filename or self.filename
        book = xlsxwriter.Workbook(target, {"strings_to_formulas": False, "strings_to_urls": False,
                                            "nan_inf_to_errors": True})
        t, s = self.t, surfaces(self.t)
        base = {"font_name": BODY_FONT, "font_size": 11, "font_color": f"#{t['text']}", "valign": "vcenter"}
        line = {"bottom": 1, "bottom_color": f"#{s['line']}"}
        cur = f'"{self.currency}"' if self.currency else ""
        shapes = {"text": "General", "int": "#,##0", "number": "#,##0.00", "percent": "0.0%",
                  "date": "d mmm yyyy", "money": f"{cur}#,##0.00;[Red]-{cur}#,##0.00"}

        def look_of(kind, values):
            # Money in round numbers reads better without .00 down the column.
            if kind != "money" or any(isinstance(v, (int, float)) and abs(v - round(v)) > 1e-9 for v in values):
                return shapes[kind]
            return f"{cur}#,##0;[Red]-{cur}#,##0"

        made: dict[tuple, object] = {}

        def fmt(**over):
            key = tuple(sorted(over.items()))
            if key not in made:
                made[key] = book.add_format({**base, **over})
            return made[key]

        big = fmt(font_name=DISPLAY_FONT, font_size=20)
        small = fmt(font_color=f"#{t['muted']}")
        book.set_properties({"title": self.heading or ""})
        front = book.add_worksheet("Summary" if "Summary" not in self._tables else "Overview") if self._figures else None
        sheets = {n: book.add_worksheet(n) for n in self._tables}
        totals_at: dict[str, tuple[str, float, str]] = {}

        for name, table in self._tables.items():
            ws, cols, rows = sheets[name], table["columns"], table["rows"]
            only = len(self._tables) == 1
            ws.hide_gridlines(2)
            ws.set_row(0, 34)
            ws.write_string(0, 0, self.heading if only and self.heading else name, big)
            say = table["note"] or (self.subtitle if only else None)
            if say:
                ws.write_string(1, 0, say, small)
            top = 3
            ws.set_row(top, 24)
            first, last = top + 1, top + max(len(rows), 1)
            for c, col in enumerate(cols):
                kind = table["kinds"][col]
                side = "left" if kind == "text" else "right"
                values = [r[col] for r in rows]
                look = look_of(kind, values)
                ws.write_string(top, c, col, fmt(bold=True, font_color=f"#{t['primary']}", bg_color=f"#{s['surface']}",
                                                 bottom=2, bottom_color=f"#{t['primary']}", align=side))
                cell = fmt(num_format=look, align=side, **line)
                wrapped = fmt(num_format=look, align=side, text_wrap=True, **line)
                longest = len(col) + 5      # room for the filter's arrow
                for i, v in enumerate(values):
                    at = (first + i, c)
                    if col in table["formulas"]:
                        sums = _REF.sub(lambda m: xl_rowcol_to_cell(at[0], cols.index(m.group(1))),
                                        table["formulas"][col])
                        ws.write_formula(*at, sums if sums.startswith("=") else f"={sums}", cell, "" if v is None else v)
                    elif v is None or v == "":
                        ws.write_blank(*at, None, cell)
                    elif isinstance(v, bool):
                        ws.write_string(*at, "Yes" if v else "No", cell)
                    elif isinstance(v, (int, float)):
                        ws.write_number(*at, v, cell)
                    elif isinstance(v, (dt.date, dt.datetime)):
                        ws.write_datetime(*at, v.replace(tzinfo=None) if isinstance(v, dt.datetime) else v, cell)
                    else:
                        ws.write_string(*at, str(v), wrapped if len(str(v)) > 44 else cell)
                    if isinstance(v, (dt.date, dt.datetime)):
                        shown = 12
                    elif isinstance(v, (int, float)):
                        shown = len(f"{v:,.2f}") + len(self.currency)
                    else:
                        shown = len(str(v or ""))
                    longest = max(longest, shown + 2)
                edge = {"top": 2, "top_color": f"#{t['primary']}"}
                if col in table["totals"] and rows:
                    added = sum(v for v in values if isinstance(v, (int, float)))
                    letter = xl_col_to_name(c)
                    ws.write_formula(last + 1, c, f"=SUM({letter}{first + 1}:{letter}{last + 1})",
                                     fmt(num_format=look, bold=True, align="right", **edge), added)
                    quoted = name.replace("'", "''")
                    totals_at[f"{name}.{col}"] = (f"='{quoted}'!{xl_rowcol_to_cell(last + 1, c, True, True)}", added, look)
                    longest = max(longest, len(f"{added:,.2f}") + len(self.currency) + 3)
                elif table["totals"] and rows:
                    ws.write_string(last + 1, c, "Total" if c == 0 else "", fmt(bold=True, **edge))
                ws.set_column(c, c, max(10, min(longest, 46)), fmt())
            if rows:
                ws.autofilter(top, 0, last, len(cols) - 1)
            ws.freeze_panes(top + 1, 1 if len(cols) > 5 else 0)
            # On paper: a wide table lies down, the width fits, the header comes back on each page.
            if len(cols) > 6:
                ws.set_landscape()
            ws.set_paper(9)
            ws.fit_to_pages(1, 0)
            ws.repeat_rows(top)
            ws.set_footer("&R&9&P / &N")

            shades = [t["primary"], mix(t["accent"], t["bg"], .35), t["muted"], mix(t["primary"], t["bg"], .6),
                      mix(t["muted"], t["bg"], .5)]
            for n, ch in enumerate(c for c in self._charts if c["table"] == name):
                pie, one = ch["kind"] == "pie", len(ch["y"]) == 1
                font = {"name": BODY_FONT, "size": 10, "color": f"#{t['muted']}", "bold": False}
                chart = book.add_chart({"type": ch["kind"]})
                x = cols.index(ch["x"])
                for k, col in enumerate(ch["y"]):
                    c = cols.index(col)
                    part = {"name": [name, top, c], "categories": [name, first, x, last, x],
                            "values": [name, first, c, last, c]}
                    if pie:
                        part["points"] = [{"fill": {"color": f"#{mix(t['primary'], t['bg'], min(.8, i * .16))}"},
                                           "border": {"color": f"#{t['bg']}", "width": 1.5}} for i in range(len(rows))]
                        part["data_labels"] = {"percentage": True, "category": True, "separator": "\n",
                                               "position": "outside_end", "font": font}
                    elif ch["kind"] == "line":
                        part["line"] = {"color": f"#{shades[k % 5]}", "width": 2.25}
                    else:
                        part["fill"], part["gap"], part["overlap"] = {"color": f"#{shades[k % 5]}"}, 70, -6
                        if one and len(rows) <= 12 and ch["kind"] != "area":
                            part["data_labels"] = {"value": True, "font": font}
                    chart.add_series(part)
                chart.set_title({"name": ch["title"], "overlay": False,
                                 "name_font": {"name": DISPLAY_FONT, "size": 13, "color": f"#{t['text']}", "bold": False}})
                if not pie:
                    grid = {"color": f"#{s['line']}", "width": .75}
                    names = {"num_font": font, "line": grid, "major_tick_mark": "none", "major_gridlines": {"visible": False}}
                    amounts = {"num_font": font, "line": {"none": True}, "major_tick_mark": "none",
                               "major_gridlines": {"visible": True, "line": grid}}
                    if ch["kind"] == "bar":
                        names["reverse"] = True      # the first row at the top, as in the table
                    chart.set_x_axis(names)
                    chart.set_y_axis(amounts)
                chart.set_legend({"none": True} if pie or one else {"position": "bottom", "font": font})
                chart.set_chartarea({"border": {"none": True}, "fill": {"color": f"#{t['bg']}"}})
                chart.set_size({"width": 560, "height": 320})
                ws.insert_chart(top + n * 17, len(cols) + 1, chart, {"description": ch["title"]})

        if front:
            front.hide_gridlines(2)
            front.set_column(0, 0, 34, fmt())
            front.set_column(1, 1, 24, fmt())
            front.set_row(0, 34)
            front.write_string(0, 0, self.heading or "Summary", big)
            if self.subtitle:
                front.write_string(1, 0, self.subtitle, small)
            for n, f in enumerate(self._figures):
                label, value, row = str(f[0]), f[1], 3 + n
                figure = {"font_name": DISPLAY_FONT, "font_size": 18, "font_color": f"#{t['primary']}", "align": "right", **line}
                front.set_row(row, 36)
                front.write_string(row, 0, label, fmt(font_color=f"#{t['muted']}", **line))
                if isinstance(value, str) and value in totals_at:
                    ref, worked, look = totals_at[value]
                    front.write_formula(row, 1, ref, fmt(num_format=shapes[f[2]] if len(f) > 2 else look, **figure), worked)
                elif isinstance(value, (int, float)) and not isinstance(value, bool):
                    kind = f[2] if len(f) > 2 else ("int" if float(value).is_integer() else "number")
                    front.write_number(row, 1, value, fmt(num_format=look_of(kind, [value]), **figure))
                else:
                    front.write_string(row, 1, str(value), fmt(**figure))
            front.set_paper(9)
            front.activate()
        book.close()
        return target


# ── Charts ───────────────────────────────────────────────────────────────────
def chart_style(name: str | None = None) -> dict:
    """rcParams for matplotlib, so a chart matches the document it goes in.

        import matplotlib; matplotlib.rcParams.update(chart_style("midnight"))
    """
    t = theme(name)
    fg, bg = f"#{t['text']}", f"#{t['bg']}"
    return {
        "figure.facecolor": bg, "axes.facecolor": bg, "savefig.facecolor": bg,
        "text.color": fg, "axes.labelcolor": fg, "axes.edgecolor": f"#{t['muted']}",
        "xtick.color": f"#{t['muted']}", "ytick.color": f"#{t['muted']}",
        "grid.color": f"#{t['muted']}", "grid.alpha": 0.25,
        "axes.grid": True, "axes.spines.top": False, "axes.spines.right": False,
        "axes.titlecolor": fg, "font.size": 10,
        "axes.prop_cycle": __import__("cycler").cycler(
            color=[f"#{t['primary']}", f"#{t['accent']}", f"#{t['muted']}"]),
    }
