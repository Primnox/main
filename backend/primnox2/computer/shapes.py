"""Shapes described in canvas terms, turned into strokes.

The model says what to draw — "a filled yellow circle at the centre, twelve
orange rays around it" — as fractions of the canvas, and this module does the
geometry. Measured through the app on 2026-09-25: asked for a sun, gemma4 26B
worked out its own pixels and dragged a circle with no height, then planned
four short diagonal lines as rays. Across that day's runs only a quarter of
the model's tool calls carried anything from the request; the rest were
exactly this kind of mechanical work. A 9B is weaker at it still, so it is
not the model's to do.

Pure geometry: no windows, no app. `tools/drawing.py` puts it on a canvas.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

SHAPES = ("circle", "ellipse", "rectangle", "line", "rays", "polygon", "star")
COUNT_RANGE = (3, 48)
STAR_INNER = 0.45            # inner radius of a star, as a share of the outer


class Refused(ValueError):
    """A shape that cannot be drawn, said in words."""


@dataclass(frozen=True)
class Stroke:
    start: tuple[int, int]
    end: tuple[int, int]
    shift: bool = False


@dataclass
class Step:
    """One tool and colour in the app, and what to do with them."""
    tool: str                                   # "oval" | "rectangle" | "line" | "pencil"
    color: str
    strokes: list[Stroke] = field(default_factory=list)
    fill_at: "tuple[int, int] | None" = None
    words: str = ""


def _fraction(value, what: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise Refused(f"{what} must be a number between 0 and 1.")
    if not 0 <= number <= 1:
        raise Refused(f"{what} must be between 0 and 1 (a share of the canvas), not {number}.")
    return number


def _point(value, what: str) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise Refused(f"{what} must be [x, y], each between 0 and 1.")
    return _fraction(value[0], f"{what} x"), _fraction(value[1], f"{what} y")


def _count(value, what: str) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise Refused(f"{what} must be a whole number.")
    low, high = COUNT_RANGE
    if not low <= number <= high:
        raise Refused(f"{what} must be between {low} and {high}, not {number}.")
    return number


class _Canvas:
    def __init__(self, bounds: tuple[int, int, int, int]) -> None:
        self.left, self.top, self.width, self.height = bounds
        self.unit = min(self.width, self.height)

    def at(self, point: tuple[float, float]) -> tuple[float, float]:
        return self.left + point[0] * self.width, self.top + point[1] * self.height

    def pixel(self, x: float, y: float, what: str) -> tuple[int, int]:
        px, py = round(x), round(y)
        if not (self.left <= px < self.left + self.width and self.top <= py < self.top + self.height):
            raise Refused(f"{what} goes off the canvas. Make it smaller or move its centre.")
        return px, py

    def around(self, centre, radius: float, angle: float, what: str) -> tuple[int, int]:
        return self.pixel(centre[0] + radius * math.cos(angle),
                          centre[1] + radius * math.sin(angle), what)


def _closed(points: list[tuple[int, int]]) -> list[Stroke]:
    return [Stroke(points[i], points[(i + 1) % len(points)]) for i in range(len(points))]


# A closed outline is drawn with the pencil, not the line tool. Measured on
# real Paint, 2026-09-25: Paint keeps each new line selected with a handle on
# each end, and every edge of a star starts where the last one ended — so each
# drag took the previous line by its handle and moved it instead of drawing.
# The star collapsed into one handle and its fill flooded the whole canvas.
# Pencil marks have no handles.
OUTLINE_TOOL = "pencil"


def _sealed(points: list[tuple[int, int]]) -> list[Stroke]:
    """A closed outline a fill cannot leak out of: every edge, and every edge
    again one pixel to the right.

    Measured on real Paint: a filled star's closed 1-pixel pencil outline let
    the fill out. A slanted 1-pixel line joins only at pixel corners, and
    Paint's fill passes corners. The shifted copy puts a pixel beside every
    corner step, so the line is joined side to side all along.
    """
    edges = _closed(points)
    return edges + [Stroke((s.start[0] + 1, s.start[1]), (s.end[0] + 1, s.end[1])) for s in edges]


def _step(index: int, shape: dict, canvas: _Canvas) -> Step:
    if not isinstance(shape, dict):
        raise Refused(f"Shape {index} is not an object.")
    kind = str(shape.get("shape") or "").strip().lower()
    if kind not in SHAPES:
        raise Refused(f"{kind!r} is not a shape this can draw ({', '.join(SHAPES)}).")
    what = f"The {kind} (shape {index})"
    color = str(shape.get("color") or "black").strip().lower()
    fill = bool(shape.get("fill")) and kind not in ("line", "rays")
    words = describe([shape])[0]

    if kind == "line":
        start = canvas.pixel(*canvas.at(_point(shape.get("from"), f"{what} from")), what)
        end = canvas.pixel(*canvas.at(_point(shape.get("to"), f"{what} to")), what)
        return Step("line", color, [Stroke(start, end)], words=words)

    if kind == "rectangle":
        start = canvas.pixel(*canvas.at(_point(shape.get("from"), f"{what} from")), what)
        end = canvas.pixel(*canvas.at(_point(shape.get("to"), f"{what} to")), what)
        centre = ((start[0] + end[0]) // 2, (start[1] + end[1]) // 2)
        return Step("rectangle", color, [Stroke(start, end)], centre if fill else None, words)

    centre = canvas.at(_point(shape.get("center") or shape.get("centre"), f"{what} center"))
    middle = canvas.pixel(*centre, what)

    if kind == "ellipse":
        size = _point(shape.get("size"), f"{what} size")
        rx, ry = size[0] * canvas.width / 2, size[1] * canvas.height / 2
        start = canvas.pixel(centre[0] - rx, centre[1] - ry, what)
        end = canvas.pixel(centre[0] + rx, centre[1] + ry, what)
        return Step("oval", color, [Stroke(start, end)], middle if fill else None, words)

    radius = _fraction(shape.get("radius", 0.2), f"{what} radius") * canvas.unit

    if kind == "circle":
        start = canvas.pixel(centre[0] - radius, centre[1] - radius, what)
        end = canvas.pixel(centre[0] + radius, centre[1] + radius, what)
        return Step("oval", color, [Stroke(start, end, shift=True)], middle if fill else None, words)

    if kind == "rays":
        inner = _fraction(shape.get("from"), f"{what} from") * canvas.unit
        outer = _fraction(shape.get("to"), f"{what} to") * canvas.unit
        count = _count(shape.get("count", 12), f"{what} count")
        turn = math.radians(float(shape.get("turn", 0) or 0)) - math.pi / 2
        strokes = []
        for k in range(count):
            angle = turn + 2 * math.pi * k / count
            strokes.append(Stroke(canvas.around(centre, inner, angle, what),
                                  canvas.around(centre, outer, angle, what)))
        return Step("line", color, strokes, words=words)

    if kind == "polygon":
        sides = _count(shape.get("sides", 6), f"{what} sides")
        points = [canvas.around(centre, radius, -math.pi / 2 + 2 * math.pi * k / sides, what)
                  for k in range(sides)]
        return Step(OUTLINE_TOOL, color, _sealed(points) if fill else _closed(points),
                    middle if fill else None, words)

    points_count = _count(shape.get("points", 5), f"{what} points")
    points = [canvas.around(centre, radius if k % 2 == 0 else radius * STAR_INNER,
                            -math.pi / 2 + math.pi * k / points_count, what)
              for k in range(points_count * 2)]
    return Step(OUTLINE_TOOL, color, _sealed(points) if fill else _closed(points),
                    middle if fill else None, words)


def plan(shapes: object, canvas_bounds: tuple[int, int, int, int]) -> list[Step]:
    """Every shape checked and turned into strokes before anything is drawn."""
    if not isinstance(shapes, list) or not shapes:
        raise Refused('draw needs a list of shapes, e.g. [{"shape": "circle", '
                      '"center": [0.5, 0.5], "radius": 0.2}].')
    canvas = _Canvas(canvas_bounds)
    return [_step(index, shape, canvas) for index, shape in enumerate(shapes, 1)]


def describe(shapes: list[dict]) -> list[str]:
    """Each shape in a few words, for the approval card and the result."""
    words = []
    for shape in shapes:
        kind = str(shape.get("shape") or "shape").strip().lower()
        color = str(shape.get("color") or "").strip().lower()
        colour = f"{color} " if color else ""
        filled = "filled " if shape.get("fill") and kind not in ("line", "rays") else ""
        if kind == "rays":
            words.append(f"{shape.get('count', 12)} {colour}rays")
        elif kind == "polygon":
            words.append(f"a {filled}{colour}{shape.get('sides', 6)}-sided polygon")
        elif kind == "star":
            words.append(f"a {filled}{colour}{shape.get('points', 5)}-point star")
        else:
            article = "an" if (filled or colour or kind)[:1] in "aeiou" else "a"
            words.append(f"{article} {filled}{colour}{kind}")
    return words
