"""Shapes in canvas terms, turned into strokes — the geometry a model is bad at.

Measured through the app on 2026-09-25: asked for a sun, gemma4 26B dragged a
circle with no height (from (868, 524) to (1068, 524)) and planned four short
diagonal lines as rays. A 9B does worse at arithmetic, not better. So the
model now says "a circle at the centre, twelve rays around it" and this does
the numbers.
"""
from __future__ import annotations

import math

import pytest

from primnox2.computer import shapes

CANVAS = (100, 200, 1000, 600)          # left, top, width, height on screen


def test_a_circle_is_a_square_box_with_shift_around_its_centre():
    [step] = shapes.plan([{"shape": "circle", "center": [0.5, 0.5], "radius": 0.2}], CANVAS)
    assert step.tool == "oval"
    [stroke] = step.strokes
    assert stroke.shift
    (x1, y1), (x2, y2) = stroke.start, stroke.end
    assert (x1 + x2) / 2 == pytest.approx(600, abs=1) and (y1 + y2) / 2 == pytest.approx(500, abs=1)
    assert x2 - x1 == pytest.approx(y2 - y1, abs=1) == pytest.approx(240, abs=1)   # 0.2 * min(1000, 600) * 2


def test_rays_are_evenly_spaced_around_the_centre():
    [step] = shapes.plan([{"shape": "rays", "center": [0.5, 0.5], "from": 0.25, "to": 0.4,
                           "count": 12}], CANVAS)
    assert step.tool == "line" and len(step.strokes) == 12
    angles = sorted(round(math.degrees(math.atan2(s.end[1] - 500, s.end[0] - 600))) % 360
                    for s in step.strokes)
    gaps = {(b - a) for a, b in zip(angles, angles[1:])}
    assert gaps <= {29, 30, 31}, angles
    for stroke in step.strokes:
        assert math.dist(stroke.start, (600, 500)) == pytest.approx(150, abs=1.5)
        assert math.dist(stroke.end, (600, 500)) == pytest.approx(240, abs=1.5)


def test_a_filled_shape_carries_a_fill_point_inside_it():
    [step] = shapes.plan([{"shape": "circle", "center": [0.5, 0.5], "radius": 0.1,
                           "color": "yellow", "fill": True}], CANVAS)
    assert step.fill_at == (600, 500) and step.color == "yellow"


def test_polygon_and_star_close_their_outline():
    [polygon] = shapes.plan([{"shape": "polygon", "center": [0.5, 0.5], "radius": 0.2,
                              "sides": 6}], CANVAS)
    assert len(polygon.strokes) == 6 and polygon.strokes[-1].end == polygon.strokes[0].start
    [star] = shapes.plan([{"shape": "star", "center": [0.5, 0.5], "radius": 0.2,
                           "points": 5}], CANVAS)
    assert len(star.strokes) == 10 and star.strokes[-1].end == star.strokes[0].start


@pytest.mark.parametrize("shape, problem", [
    ({"shape": "circle", "center": [0.5, 0.5], "radius": 0.9}, "off the canvas"),
    ({"shape": "blob", "center": [0.5, 0.5]}, "not a shape"),
    ({"shape": "circle", "center": [1.5, 0.5], "radius": 0.1}, "between 0 and 1"),
    ({"shape": "rays", "center": [0.5, 0.5], "from": 0.2, "to": 0.3, "count": 500}, "count"),
])
def test_bad_shapes_are_refused_in_words(shape, problem):
    with pytest.raises(shapes.Refused) as refused:
        shapes.plan([shape], CANVAS)
    assert problem in str(refused.value)


def test_the_plan_reads_as_words():
    words = shapes.describe([
        {"shape": "circle", "center": [0.5, 0.5], "radius": 0.15, "color": "yellow", "fill": True},
        {"shape": "rays", "center": [0.5, 0.5], "from": 0.2, "to": 0.3, "count": 12, "color": "orange"},
    ])
    assert words == ["a filled yellow circle", "12 orange rays"]


def test_closed_outlines_are_drawn_with_the_pencil():
    """Measured on real Paint: Paint keeps each new line selected with a handle
    on each end, and a star's next edge started on that handle and moved the
    line instead of drawing one. Pencil marks have no handles."""
    for shape in ({"shape": "star", "center": [0.5, 0.5], "radius": 0.3, "points": 5},
                  {"shape": "polygon", "center": [0.5, 0.5], "radius": 0.3, "sides": 6}):
        [step] = shapes.plan([shape], CANVAS)
        assert step.tool == "pencil", shape
        for edge, following in zip(step.strokes, step.strokes[1:] + step.strokes[:1]):
            assert edge.end == following.start, "the outline has a gap"


def test_a_filled_outline_is_sealed_against_a_leaking_fill():
    """Each edge again, a pixel to the right, so a slanted line has no
    corner-only joins for Paint's fill to pass."""
    [step] = shapes.plan([{"shape": "star", "center": [0.5, 0.5], "radius": 0.3, "points": 5,
                           "fill": True}], CANVAS)
    edges, shifted = step.strokes[:10], step.strokes[10:]
    assert len(shifted) == 10
    for edge, copy in zip(edges, shifted):
        assert copy.start == (edge.start[0] + 1, edge.start[1]) and copy.end == (edge.end[0] + 1, edge.end[1])
