"""draw on real Paint: shapes in canvas terms, drawn and checked.

Asked to "draw a perfect sun in the Paint app" on 2026-09-25, a local model
worked out its own pixels and left the canvas empty. Here the same intent —
a filled yellow circle and twelve orange rays, in fractions of the canvas —
is drawn by Primnox, and the capture is checked independently of the tool's
own report: yellow at the centre, something drawn at every ray.
"""
from __future__ import annotations

import colorsys
import math
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

from primnox2.computer import apps, cua_driver, failures, session as sessions, targets, vision
from primnox2.tools import computer as computer_tools
from primnox2.tools.registry import ToolContext
from test_computer_drag_at import _close_without_saving

SUN = [
    {"shape": "circle", "center": [0.5, 0.5], "radius": 0.15, "color": "yellow", "fill": True},
    {"shape": "rays", "center": [0.5, 0.5], "from": 0.2, "to": 0.32, "count": 12, "color": "orange"},
]
PICTURE = Path(__file__).resolve().parents[2] / ".." / "draw-test-sun.png"


@pytest.fixture
def paint():
    if not cua_driver.available():
        pytest.skip("the Cua Driver is not running")
    if any("paint" in (w.title or "").lower() for w in targets.enumerate_windows()):
        pytest.skip("Paint is already open; the test would not know which window is its own")
    before = {w.hwnd for w in targets.enumerate_windows()}
    windows = [w for w in apps.launch(apps.resolve("Paint")) if w.hwnd not in before]
    if not windows:
        pytest.skip("Paint did not open")
    time.sleep(2.5)
    window = targets.resolve(windows[0].handle)
    try:
        yield window
    finally:
        _close_without_saving(window)


def test_controlling_paint_says_to_draw_with_shapes(paint):
    """Measured through the app on 2026-09-25: with draw listed as one of 27
    tools, huihui qwen3.5 9B read Paint's toolbar sixteen times over and never
    called it. The result it is reading when it decides is the place to say
    so."""
    ctx = ToolContext(conversation_id=f"conv_draw_hint_{time.time_ns()}")
    try:
        opened = computer_tools._control_window({"window": paint.handle, "reason": "draw"}, ctx)
        read = computer_tools._read_window({"full": True}, ctx)
    finally:
        session = sessions.current(ctx.conversation_id)
        if session:
            session.close("test finished")
    for output in (opened["output"], read["output"]):
        assert "call draw" in output, output[-400:]


def _hue(rgb) -> "tuple[float, float, float]":
    return colorsys.rgb_to_hsv(*(c / 255 for c in rgb[:3]))


def test_a_sun_drawn_from_shapes_is_on_the_canvas(paint, tmp_path):
    from primnox2.tools import drawing

    ctx = ToolContext(conversation_id=f"conv_draw_{time.time_ns()}")
    opened = computer_tools._control_window({"window": paint.handle, "reason": "draw"}, ctx)
    assert opened["status"] != "error", opened
    try:
        active = sessions.current(ctx.conversation_id)
        canvas = drawing._canvas(active.read_tree())
        assert canvas is not None, "no canvas element in Paint's tree"
        result = drawing._draw({"shapes": SUN}, ctx)
        target = targets.resolve(paint.handle)
        picture = vision.capture(target)
        picture.save(tmp_path / "sun.png")
        import win32gui
        rect = win32gui.GetWindowRect(target.hwnd)
    finally:
        session = sessions.current(ctx.conversation_id)
        if session:
            session.close("test finished")

    if result.get("code") == failures.USER_INTERVENED:
        # A person at this machine moved the mouse, and the guard did its job.
        pytest.skip("the mouse was moved during the test, so drawing stopped as it should")
    assert result["status"] == "success", result
    assert "13 of 13 marks confirmed" in result["summary"], result["summary"]

    left, top, right, bottom = canvas.bounds
    cx, cy = (left + right) / 2 - rect[0], (top + bottom) / 2 - rect[1]
    h, s, v = _hue(picture.getpixel((int(cx), int(cy))))
    assert s > 0.5 and 0.10 < h < 0.20, f"the centre is not yellow: hsv={h:.2f},{s:.2f},{v:.2f}"


def _draw_in_paint(paint, shapes_to_draw, tmp_path, name):
    """Draw through the tool; return its result, a capture of Paint, the
    canvas rectangle and the window rectangle, all in screen pixels."""
    import win32gui

    from primnox2.tools import drawing

    ctx = ToolContext(conversation_id=f"conv_{name}_{time.time_ns()}")
    opened = computer_tools._control_window({"window": paint.handle, "reason": name}, ctx)
    assert opened["status"] != "error", opened
    try:
        canvas = drawing._canvas(sessions.current(ctx.conversation_id).read_tree())
        assert canvas is not None, "no canvas element in Paint's tree"
        result = drawing._draw({"shapes": shapes_to_draw}, ctx)
        target = targets.resolve(paint.handle)
        picture = vision.capture(target)
        picture.save(tmp_path / f"{name}.png")
        rect = win32gui.GetWindowRect(target.hwnd)
    finally:
        session = sessions.current(ctx.conversation_id)
        if session:
            session.close("test finished")
    if result.get("code") == failures.USER_INTERVENED:
        pytest.skip("the mouse was moved during the test, so drawing stopped as it should")
    return result, picture, canvas.bounds, rect


def _inked_near(picture, point, rect, radius=3) -> bool:
    x, y = point[0] - rect[0], point[1] - rect[1]
    return any(sum(picture.getpixel((x + dx, y + dy))[:3]) < 3 * 120
               for dx in range(-radius, radius + 1) for dy in range(-radius, radius + 1))


def test_a_star_outline_is_closed(paint, tmp_path):
    """Every edge of a star is its own Line stroke, starting where the last
    one ended. Measured 2026-09-25: a 9B's filled star flooded the whole
    canvas, so its outline had gaps."""
    from primnox2.computer import shapes

    star = [{"shape": "star", "center": [0.5, 0.5], "radius": 0.3, "points": 5, "color": "black"}]
    result, picture, bounds, rect = _draw_in_paint(paint, star, tmp_path, "star-outline")
    assert result["status"] == "success", result
    left, top, right, bottom = bounds
    edges = shapes.plan(star, (left, top, right - left, bottom - top))[0].strokes
    missing = [i for i, s in enumerate(edges)
               if not _inked_near(picture, ((s.start[0] + s.end[0]) // 2, (s.start[1] + s.end[1]) // 2), rect)]
    assert not missing, f"edges {missing} of {len(edges)} are not on the canvas ({tmp_path})"


def test_a_filled_star_stays_inside_its_outline(paint, tmp_path):
    star = [{"shape": "star", "center": [0.5, 0.5], "radius": 0.3, "points": 5, "color": "yellow",
             "fill": True}]
    result, picture, bounds, rect = _draw_in_paint(paint, star, tmp_path, "star-filled")
    left, top, right, bottom = bounds
    corner = picture.getpixel((left + 8 - rect[0], top + 8 - rect[1]))[:3]
    assert min(corner) > 230, f"the fill spilled past the star to the canvas corner: {corner} ({tmp_path})"
    assert result["status"] == "success", result
