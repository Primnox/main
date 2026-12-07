"""Freehand sketches: a picture the model draws itself, as a few pen strokes.

A `sketch` is the one shape whose content comes from the model's own drawing
rather than from an engine or a fixed library. Because that content is
untrusted, this module is the single gate it passes through:

- A stroke is SVG path data restricted to the commands M L Q C Z (absolute or
  relative) in a local 0..100 box. Nothing else is read: no arcs, no H/V, no
  exponents, no units, no markup. Every number is parsed, checked finite and
  clamped to the box, and the stroke is written back out in one canonical
  absolute form, so what is stored and sent is never the model's own string.
- A word is a short handwritten label (text, x, y, size) with control and
  invisible characters removed.
- Caps bound the work a hostile or runaway model can cause. Anything over a cap
  or not understood is dropped, never raised: a sketch with three good strokes
  and one bad one keeps the three.

The frontend (packages/ui/src/study/sketch.ts) applies the same rules again to
whatever it is sent, so a stored lesson from an older build is safe too.
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field

BOX = 100.0                 # strokes live in 0..BOX on both axes
MAX_STROKES = 40
MAX_POINTS = 60             # coordinate pairs in one stroke, control points included
MAX_STROKE_CHARS = 700      # one stroke's path string, as the model wrote it
MAX_TOTAL_CHARS = 6000      # all strokes of one sketch, as written
MAX_WORDS = 8
MAX_PER_BEAT = 4            # sketches a beat may add (validate.py), told to the model
MAX_ON_BOARD = 12           # and in a whole lesson
MAX_WORD_CHARS = 24
MAX_ALT_CHARS = 120
MAX_NUMBER_CHARS = 12       # "99999999999999999999" is hostile, not a coordinate
SIZES = ("small", "medium", "large")
WORD_SIZES = ("small", "normal", "big")
HINTS = ("", "bubble")
# What the size hint means on the board, in canvas units. Sketches are square,
# so one local unit is the same length across and down and circles stay round.
SIDE = {"small": 100, "medium": 160, "large": 240}

_ARITY = {"M": 2, "L": 2, "Q": 4, "C": 6, "Z": 0}
_TOKEN = re.compile(r"\s*(?:([MLQCZmlqcz])|(-?(?:\d+\.?\d*|\.\d+)))\s*,?\s*")
_BAD_CATEGORIES = {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"}


@dataclass
class Word:
    text: str
    x: float
    y: float
    size: str = "normal"


@dataclass
class Sketch:
    strokes: list[str] = field(default_factory=list)
    words: list[Word] = field(default_factory=list)
    size: str = "medium"
    hint: str = ""
    dropped: int = 0     # strokes, words or fields that were discarded

    @property
    def empty(self) -> bool:
        return not self.strokes and not self.words and self.hint != "bubble"

    def to_dict(self) -> dict:
        return {"strokes": list(self.strokes),
                "words": [{"text": w.text, "x": w.x, "y": w.y, "size": w.size} for w in self.words]}


def _fmt(n: float) -> str:
    s = f"{n:.1f}"
    return s[:-2] if s.endswith(".0") else s


def _clamp(n: float) -> float:
    return min(max(n, 0.0), BOX)


def clean_text(value, limit: int) -> str:
    """One line of printable text: NFC, no control, format (zero-width, bidi
    override) or private characters, spaces collapsed, cut at `limit`."""
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFC", value)
    text = "".join(" " if c.isspace() else c for c in text
                   if c.isspace() or unicodedata.category(c) not in _BAD_CATEGORIES)
    return " ".join(text.split())[:limit]


def clean_stroke(raw) -> str | None:
    """The stroke as canonical absolute path data, or None when it is not
    usable. Never raises."""
    if not isinstance(raw, str) or not raw.strip() or len(raw) > MAX_STROKE_CHARS:
        return None
    pos = 0
    tokens: list[tuple[str, float | str]] = []
    while pos < len(raw):
        m = _TOKEN.match(raw, pos)
        if not m or m.end() == pos:
            return None
        if m.group(1):
            tokens.append(("c", m.group(1)))
        else:
            if len(m.group(2)) > MAX_NUMBER_CHARS:
                return None
            try:
                n = float(m.group(2))
            except ValueError:
                return None
            if not math.isfinite(n):
                return None
            tokens.append(("n", n))
        pos = m.end()
    out: list[str] = []
    cx = cy = sx = sy = 0.0       # current point, subpath start
    points = 0
    i = 0
    cmd = ""
    started = False
    while i < len(tokens):
        kind, val = tokens[i]
        if kind == "c":
            cmd = str(val)
            i += 1
            if cmd.upper() == "Z":
                if not started:
                    return None
                out.append("Z")
                cx, cy = sx, sy
                continue
        elif not cmd or cmd.upper() == "Z":
            return None
        else:
            # Numbers continuing the last command: repeated pairs, and after a
            # move the rest are lines, as in SVG.
            if cmd == "M":
                cmd = "L"
            elif cmd == "m":
                cmd = "l"
        up = cmd.upper()
        need = _ARITY[up]
        if not started and up != "M":
            return None
        args = tokens[i:i + need]
        if len(args) < need or any(k != "n" for k, _ in args):
            return None
        i += need
        nums = [float(v) for _, v in args]
        rel = cmd.islower()
        pts = []
        for j in range(0, need, 2):
            x, y = nums[j], nums[j + 1]
            if rel:
                x, y = cx + x, cy + y
            pts.append((_clamp(x), _clamp(y)))
        points += len(pts)
        if points > MAX_POINTS:
            return None
        out.append(up + " " + " ".join(f"{_fmt(x)} {_fmt(y)}" for x, y in pts))
        cx, cy = pts[-1]
        if up == "M":
            sx, sy = cx, cy
            started = True
    if not started or len(out) < 2:
        return None
    return " ".join(out)


def _number(value, default: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    if not math.isfinite(value):
        return default
    return _clamp(float(value))


def clean_word(raw) -> Word | None:
    if not isinstance(raw, dict):
        return None
    text = clean_text(raw.get("text"), MAX_WORD_CHARS)
    if not text:
        return None
    size = raw.get("size") if raw.get("size") in WORD_SIZES else "normal"
    return Word(text, round(_number(raw.get("x"), 50.0), 1), round(_number(raw.get("y"), 50.0), 1), size)


def clean(strokes=None, words=None, size=None, hint=None) -> Sketch:
    """A sketch from whatever the model sent. Total: bad parts are counted in
    `dropped` and left out."""
    sketch = Sketch(size=size if size in SIZES else "medium", hint=hint if hint in HINTS else "")
    if size not in SIZES and size not in (None, ""):
        sketch.dropped += 1
    if hint not in HINTS and hint not in (None,):
        sketch.dropped += 1
    raw_strokes = strokes if isinstance(strokes, list) else []
    total = 0
    for raw in raw_strokes[:MAX_STROKES * 3]:   # look past a few bad ones, never at 10k
        if len(sketch.strokes) >= MAX_STROKES:
            break
        if isinstance(raw, str):
            total += len(raw)
            if total > MAX_TOTAL_CHARS:
                break
        stroke = clean_stroke(raw)
        if stroke is not None:
            sketch.strokes.append(stroke)
    sketch.dropped += len(raw_strokes) - len(sketch.strokes)
    raw_words = words if isinstance(words, list) else []
    for raw in raw_words[:MAX_WORDS * 3]:
        if len(sketch.words) >= MAX_WORDS:
            break
        word = clean_word(raw)
        if word is not None:
            sketch.words.append(word)
    sketch.dropped += len(raw_words) - len(sketch.words)
    return sketch


# ── the speech bubble ────────────────────────────────────────────────────────
def bubble_stroke(toward: str) -> str:
    """A speech-bubble outline with a tail, as an ordinary stroke. The layout
    adds it ahead of the model's strokes when a sketch is a `bubble`; the tail
    leans to the side the object it speaks from is on ("left", "right", or
    "down" for straight below)."""
    tip = {"left": (14, 98), "right": (86, 98)}.get(toward, (50, 98))
    base = {"left": (22, 72), "right": (62, 72)}.get(toward, (36, 72))
    base2 = (base[0] + 16, 72)
    return (f"M 12 4 L 88 4 Q 98 4 98 14 L 98 62 Q 98 72 88 72 L {base2[0]} 72 "
            f"L {tip[0]} {tip[1]} L {base[0]} 72 L 12 72 Q 2 72 2 62 L 2 14 Q 2 4 12 4 Z")
