"""Drawing with the mouse in a real app: drag_at on real Paint.

Asked to "draw a perfect sun in Paint", Primnox had no tool that presses,
moves and releases: click_at clicks, drag_element works on web pages only.
Measured on 2026-09-25 against real Paint: a background drag through the Cua
Driver changes nothing on the canvas ("effect: unverifiable", identical
captures); a foreground one draws. So drag_at takes the mouse for a moment,
and asks the user first, every time — the control_window card promised the
pointer would not move.
"""
from __future__ import annotations

import sys
import time

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

from PIL import ImageChops

from primnox2.computer import apps, cua_driver, session as sessions, targets, vision
from primnox2.tools import computer as computer_tools
from primnox2.tools import registry
from primnox2.tools.registry import ToolContext


def _close_without_saving(window: targets.Target) -> None:
    from _ctypes import COMError

    import uiautomation as auto
    import win32con
    import win32gui

    if not win32gui.IsWindow(window.hwnd):
        return
    win32gui.PostMessage(window.hwnd, win32con.WM_CLOSE, 0, 0)
    # Paint's save prompt can take longer than two seconds to appear after a
    # drawing, and a single look for it once left the window open for the
    # next run to trip over.
    deadline = time.monotonic() + 10.0
    while win32gui.IsWindow(window.hwnd) and time.monotonic() < deadline:
        time.sleep(0.5)
        try:
            root = auto.ControlFromHandle(window.hwnd)
        except COMError:
            continue                      # the window went away while being asked about
        if root is None:
            break
        for control, _ in auto.WalkControl(root, maxDepth=30):
            if control.ControlTypeName == "ButtonControl" and control.Name in ("Don't save", "Don’t save"):
                control.GetInvokePattern().Invoke()
                break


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


def test_a_stroke_draws_on_a_real_paint_canvas(paint):
    ctx = ToolContext(conversation_id=f"conv_drag_at_{time.time_ns()}")
    opened = computer_tools._control_window({"window": paint.handle, "reason": "draw"}, ctx)
    assert opened["status"] != "error", opened
    try:
        before = vision.capture(paint)
        width, height = paint.size
        cx, cy = width // 2, int(height * 0.6)
        result = computer_tools._drag_at(
            {"strokes": [{"from": [cx - 120, cy], "to": [cx + 120, cy + 30]}]}, ctx)
        assert result["status"] != "error", result
        time.sleep(1.0)
        after = vision.capture(paint)
    finally:
        session = sessions.current(ctx.conversation_id)
        if session:
            session.close("test finished")
    assert ImageChops.difference(before.convert("RGB"), after.convert("RGB")).getbbox(), \
        "nothing was drawn"


def test_strokes_outside_the_window_are_refused_before_anything_moves(paint):
    ctx = ToolContext(conversation_id=f"conv_drag_out_{time.time_ns()}")
    computer_tools._control_window({"window": paint.handle, "reason": "draw"}, ctx)
    try:
        result = computer_tools._drag_at(
            {"strokes": [{"from": [10, 10], "to": [20, 20]}, {"from": [10, 10], "to": [99999, 10]}]}, ctx)
    finally:
        session = sessions.current(ctx.conversation_id)
        if session:
            session.close("test finished")
    assert result["status"] == "error" and "outside" in result["summary"], result


def test_taking_the_mouse_always_asks():
    spec = registry.get("drag_at")
    assert spec.always_ask is True and spec.prompt is not None
    assert "mouse" in spec.prompt({"strokes": [{"from": [1, 2], "to": [3, 4]}]}).lower()
