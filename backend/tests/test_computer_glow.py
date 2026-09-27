"""The glow on the real desktop: its windows, its pixels, and its lifetime.

Spec: .planning/specs/agent-presence.md. The rules of what it shows are in
test_glow.py; these check the windows Windows actually puts on screen.
"""
from __future__ import annotations

import sys
import time

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

import win32con
import win32gui
from PIL import ImageGrab

from primnox2.computer import glow, session as sessions, targets
from primnox2.tools import computer as computer_tools
from primnox2.tools.registry import ToolContext
from test_computer_cua_defects import explorer, folder, cua_route  # noqa: F401  (fixtures)

SHOWN_S = 1.0          # comfortably past the fade-in
GONE_S = 2.0           # the fade-out, plus a check interval


def _pixel(x: int, y: int) -> "tuple[int, int, int]":
    return ImageGrab.grab(bbox=(x, y, x + 1, y + 1), all_screens=True).getpixel((0, 0))[:3]


def _wait(condition, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return condition()


@pytest.fixture
def glowing():
    if glow.current() != glow.OFF or glow.windows():
        pytest.skip("the glow is already up; something else holds a window")
    glow.hold(still_in_control=lambda: True)
    assert _wait(lambda: glow.windows() and all(win32gui.IsWindowVisible(h) for h in glow.windows()[:1]),
                 SHOWN_S), glow.unavailable() or "no glow windows appeared"
    time.sleep(SHOWN_S)
    try:
        yield
    finally:
        glow.release()
        _wait(lambda: not glow.windows(), GONE_S)


def test_every_monitor_gets_four_click_through_strips_and_a_label():
    rects = glow.monitors()
    x, y = rects[0][0] + (rects[0][2] - rects[0][0]) // 4, rects[0][1] + 1
    before = _pixel(x, y)
    glow.hold(still_in_control=lambda: True)
    try:
        assert _wait(lambda: len(glow.windows()) == 5 * len(rects), SHOWN_S), glow.unavailable()
        time.sleep(SHOWN_S)
        wanted = (win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT
                  | win32con.WS_EX_TOPMOST | win32con.WS_EX_NOACTIVATE)
        for hwnd in glow.windows():
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            assert style & wanted == wanted, f"{hwnd:#x} can take a click or the focus: {style:#x}"
            assert win32gui.GetWindowText(hwnd) == ""

        during = _pixel(x, y)
        assert during != before, "the top edge of the screen did not change"
        r, g, b = during
        assert b > r + 20 and b >= g - 10, f"the top edge is not tinted periwinkle/indigo/cyan: {during}"

        # Clicks at the edge reach whatever is under the glow, and the model
        # is never offered the glow as a window to control.
        assert win32gui.WindowFromPoint((x, y)) not in glow.windows()
        assert not set(glow.windows()) & {w.hwnd for w in targets.enumerate_windows()}
    finally:
        glow.release()
    assert _wait(lambda: not glow.windows(), GONE_S), "the glow outlived control"


def test_a_borrowed_mouse_puts_the_label_up_and_takes_it_down(glowing):
    labels = glow.windows()[-len(glow.monitors()):]
    assert not any(win32gui.IsWindowVisible(h) for h in labels), "the label showed with no mouse borrowed"
    with glow.borrowing():
        assert _wait(lambda: all(win32gui.IsWindowVisible(h) for h in labels), SHOWN_S)
    assert _wait(lambda: not any(win32gui.IsWindowVisible(h) for h in labels), SHOWN_S)


def test_controlling_a_real_window_lights_the_glow_and_letting_go_ends_it(explorer):  # noqa: F811
    ctx = ToolContext(conversation_id=f"conv_glow_{time.time_ns()}")
    computer_tools._control_window({"window": explorer.handle, "reason": "glow"}, ctx)
    try:
        assert glow.current() == glow.WORKING
        assert _wait(lambda: bool(glow.windows()), SHOWN_S), glow.unavailable()
    finally:
        sessions.current(ctx.conversation_id).close("test finished")
    assert glow.current() == glow.OFF
    assert _wait(lambda: not glow.windows(), GONE_S)


def test_a_grant_that_runs_out_ends_the_glow_without_anyone_closing_it(explorer):  # noqa: F811
    """Five minutes without an action ends a grant, and nothing calls close
    at that moment: before this, the cursor and glow stayed for a window
    Primnox no longer held."""
    ctx = ToolContext(conversation_id=f"conv_glow_expiry_{time.time_ns()}")
    computer_tools._control_window({"window": explorer.handle, "reason": "expiry"}, ctx)
    session = sessions.current(ctx.conversation_id)
    try:
        assert _wait(lambda: bool(glow.windows()), SHOWN_S)
        session.grant.last_used_at -= session.grant.ttl_s + 1
        assert _wait(lambda: session.closed, glow.CHECK_S * 4), "the run-out grant was never closed"
        assert _wait(lambda: not glow.windows(), GONE_S)
    finally:
        if not session.closed:
            session.close("test finished")
