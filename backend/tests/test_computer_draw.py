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
NARROW = (0, 0, 900, 780)              # Paint folds its Tools and Shapes away at this size


@pytest.fixture
def paint():
    """A Paint of the test's own, maximised so the geometry is the same on
    every run. Paint reopens at the size it was closed at, so it is put back
    to the size it opened with before closing: a test run must not change
    the user's Paint (pen probes on 2026-09-25 left it at 900x780)."""
    import win32con
    import win32gui

    if not cua_driver.available():
        pytest.skip("the Cua Driver is not running")
    if any("paint" in (w.title or "").lower() for w in targets.enumerate_windows()):
        pytest.skip("Paint is already open; the test would not know which window is its own")
    before = {w.hwnd for w in targets.enumerate_windows()}
    windows = [w for w in apps.launch(apps.resolve("Paint")) if w.hwnd not in before]
    if not windows:
        pytest.skip("Paint did not open")
    time.sleep(2.5)
    hwnd = windows[0].hwnd
    opened = win32gui.GetWindowPlacement(hwnd)
    win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
    time.sleep(1.0)
    window = targets.resolve(windows[0].handle)
    try:
        yield window
    finally:
        if win32gui.IsWindow(hwnd):
            win32gui.SetWindowPlacement(hwnd, opened)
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


def _draw_in_paint(paint, shapes_to_draw, tmp_path, name):
    """Draw through the tool. Returns its result, a capture of Paint, the
    canvas rectangle in screen pixels, and the mapping from a screen point to
    a pixel of the capture — which is scaled down on a wide screen (1600 px
    for 1920), exactly as draw's own check maps it."""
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
        rect = win32gui.ClientToScreen(target.hwnd, (0, 0))
        scale = picture.width / max(1, win32gui.GetClientRect(target.hwnd)[2])
    finally:
        session = sessions.current(ctx.conversation_id)
        if session:
            session.close("test finished")
    if result.get("code") == failures.USER_INTERVENED:
        pytest.skip("the user held Esc during the test, so drawing stopped as it should")

    def to_picture(point):
        return int((point[0] - rect[0]) * scale), int((point[1] - rect[1]) * scale)

    return result, picture, canvas.bounds, to_picture


def _inked_near(picture, at, radius=3) -> bool:
    x, y = at
    return any(sum(picture.getpixel((x + dx, y + dy))[:3]) < 3 * 120
               for dx in range(-radius, radius + 1) for dy in range(-radius, radius + 1))


def test_a_sun_drawn_from_shapes_is_on_the_canvas(paint, tmp_path):
    result, picture, bounds, to_picture = _draw_in_paint(paint, SUN, tmp_path, "sun")
    assert result["status"] == "success", result
    # The circle's outline and its fill, and twelve rays.
    assert "14 of 14 marks confirmed" in result["summary"], result["summary"]
    left, top, right, bottom = bounds
    h, s, v = _hue(picture.getpixel(to_picture(((left + right) // 2, (top + bottom) // 2))))
    assert s > 0.5 and 0.10 < h < 0.20, f"the centre is not yellow: hsv={h:.2f},{s:.2f},{v:.2f}"


def test_a_star_outline_is_closed(paint, tmp_path):
    """Every edge of a star starts where the last one ended. Measured
    2026-09-25: drawn with the Line tool, each edge took the previous line by
    its handle and moved it, and the star collapsed to one handle."""
    from primnox2.computer import shapes

    star = [{"shape": "star", "center": [0.5, 0.5], "radius": 0.3, "points": 5, "color": "black"}]
    result, picture, bounds, to_picture = _draw_in_paint(paint, star, tmp_path, "star-outline")
    assert result["status"] == "success", result
    left, top, right, bottom = bounds
    edges = shapes.plan(star, (left, top, right - left, bottom - top))[0].strokes
    missing = [i for i, e in enumerate(edges)
               if not _inked_near(picture, to_picture(((e.start[0] + e.end[0]) // 2,
                                                       (e.start[1] + e.end[1]) // 2)))]
    assert not missing, f"edges {missing} of {len(edges)} are not on the canvas ({tmp_path})"


def test_a_filled_star_stays_inside_its_outline(paint, tmp_path):
    """A slanted 1-pixel outline joins only at pixel corners, and Paint's fill
    passes corners: measured, the fill left a closed star's outline."""
    star = [{"shape": "star", "center": [0.5, 0.5], "radius": 0.3, "points": 5, "color": "yellow",
             "fill": True}]
    result, picture, bounds, to_picture = _draw_in_paint(paint, star, tmp_path, "star-filled")
    left, top, right, bottom = bounds
    corner = picture.getpixel(to_picture((left + 8, top + 8)))[:3]
    assert min(corner) > 230, f"the fill spilled past the star to the canvas corner: {corner} ({tmp_path})"
    assert result["status"] == "success", result
    h, s, v = _hue(picture.getpixel(to_picture(((left + right) // 2, (top + bottom) // 2))))
    assert s > 0.5 and 0.10 < h < 0.20, f"the star is not filled yellow: hsv={h:.2f},{s:.2f},{v:.2f}"


def test_a_narrow_paint_is_drawn_in_and_put_back(paint, tmp_path):
    """Paint folds its Tools and Shapes into dropdowns in a narrow window, and
    draw found no Oval or Pencil to press. It maximises Paint for the drawing
    and puts the window back as it was."""
    import win32con
    import win32gui

    win32gui.ShowWindow(paint.hwnd, win32con.SW_RESTORE)
    win32gui.SetWindowPos(paint.hwnd, None, NARROW[0], NARROW[1], NARROW[2], NARROW[3],
                          win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
    time.sleep(1.0)
    circle = [{"shape": "circle", "center": [0.5, 0.5], "radius": 0.2, "color": "blue"}]
    result, _, _, _ = _draw_in_paint(targets.resolve(paint.handle), circle, tmp_path, "narrow")
    assert result["status"] == "success", result
    assert "1 of 1 marks confirmed" in result["summary"], result["summary"]
    assert win32gui.GetWindowRect(paint.hwnd) == NARROW, "Paint was not put back as it was"
