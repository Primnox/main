"""draw checks its own work: a fill that leaks through a gap in its outline
is caught and undone, rather than reported as drawn. Measured 2026-09-25: a
9B's filled star turned the whole canvas yellow and the tool said "1 of 1
marks confirmed", because it checked only the point it filled."""
from __future__ import annotations

from PIL import Image, ImageDraw

from primnox2.computer import shapes
from primnox2.tools import drawing

CANVAS = (100, 100, 700, 500)            # screen rectangle of the canvas
ORIGIN = (0, 0)


def _paint(fill_box=None):
    image = Image.new("RGB", (800, 600), "white")
    if fill_box:
        ImageDraw.Draw(image).rectangle(fill_box, fill="yellow")
    return image


def test_a_fill_inside_its_outline_is_not_a_spill():
    box = (300, 200, 500, 400)
    assert not drawing._spilled(_paint(), _paint((310, 210, 490, 390)), box, CANVAS, ORIGIN, 1.0)


def test_a_fill_that_floods_the_canvas_is_a_spill():
    box = (300, 200, 500, 400)
    assert drawing._spilled(_paint(), _paint(CANVAS), box, CANVAS, ORIGIN, 1.0)


def test_changes_outside_the_canvas_are_not_the_fills():
    """Paint's status bar shows the pointer's position and changes as it moves."""
    before, after = _paint(), _paint((310, 210, 490, 390))
    ImageDraw.Draw(after).rectangle((10, 560, 200, 590), fill="black")
    assert not drawing._spilled(before, after, (300, 200, 500, 400), CANVAS, ORIGIN, 1.0)


def test_a_filled_shape_is_checked_along_its_outline_too():
    [step] = shapes.plan([{"shape": "star", "center": [0.5, 0.5], "radius": 0.3, "points": 5,
                           "fill": True}], (100, 100, 600, 400))
    marks = drawing._marks(step)
    assert len(marks) == 10 + 1 and marks[-1] == step.fill_at


PALETTE = ["Black", "Grey", "Dark red", "Red", "Orange", "Yellow", "Green", "Turquoise", "Indigo",
           "Purple", "White", "Light grey", "Brown", "Rose", "Gold", "Light yellow", "Lime",
           "Light turquoise", "Blue-grey", "Lavender"]


def test_colour_names_people_use_find_paints_own():
    """Measured: "blue" was refused — Paint's blues are Indigo and Turquoise."""
    assert drawing._in_palette("blue", PALETTE) == "Indigo"
    assert drawing._in_palette("Pink", PALETTE) == "Rose"
    assert drawing._in_palette("light blue", PALETTE) == "Turquoise"
    assert drawing._in_palette("YELLOW", PALETTE) == "Yellow"
    assert drawing._in_palette("chartreuse", PALETTE) is None
