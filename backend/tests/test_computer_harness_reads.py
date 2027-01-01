"""The harness around reading, for small models, on real apps.

Measured through the app on 2026-09-25: asked which tools Paint has, with
Paint in a narrow window (its Tools and Shapes groups folded into buttons),
huihui qwen3.5 9B searched with find for "toolbar", "Rectangle", "Select",
"Ellipse", "Line" and "Button" — every one a miss, every one summarised as
"read 63 elements" — pressed "Toolbar options", was told only "NOT VERIFIED",
and ran out of its sixteen steps. The press had put the tools in the window.
"""
from __future__ import annotations

import sys
import time

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

from primnox2.computer import session as sessions
from primnox2.tools import computer as computer_tools
from primnox2.tools.registry import ToolContext
from test_computer_cua_defects import explorer, folder, cua_route  # noqa: F401  (fixtures)
from test_computer_draw import NARROW, paint  # noqa: F401  (fixture)


@pytest.fixture
def narrow_paint(paint, cua_route):  # noqa: F811
    """Paint as the 9B found it: narrow, tools folded away, read through the
    Cua Driver (which does not report that a button is folded)."""
    import win32con
    import win32gui

    from primnox2.computer import targets

    win32gui.ShowWindow(paint.hwnd, win32con.SW_RESTORE)
    win32gui.SetWindowPos(paint.hwnd, None, *NARROW, win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
    time.sleep(1.0)
    from primnox2.computer import cua
    if any(e.name == "Pencil" for e in cua.read(targets.resolve(paint.handle)).elements):
        pytest.skip("this Paint keeps its tools on show at this width, so there is no folded group to press")
    return targets.resolve(paint.handle)


def _ref(output: str, name: str) -> str:
    line = next(line for line in output.splitlines() if f"'{name}'" in line and "[" in line)
    return line[line.index("[") + 1:line.index("]")]


def test_a_find_that_misses_says_so_and_where_to_look(narrow_paint):
    ctx = ToolContext(conversation_id=f"conv_miss_{time.time_ns()}")
    computer_tools._control_window({"window": narrow_paint.handle, "reason": "harness"}, ctx)
    try:
        missed = computer_tools._read_window({"find": "Pencil"}, ctx)
        assert "found 0 element(s) matching 'Pencil'" in missed["summary"], missed["summary"]
        assert "Tools" in missed["output"] and "open when clicked" in missed["output"], missed["output"]
    finally:
        sessions.current(ctx.conversation_id).close("test finished")


def test_pressing_a_folded_group_says_what_it_opened(narrow_paint):
    ctx = ToolContext(conversation_id=f"conv_press_{time.time_ns()}")
    computer_tools._control_window({"window": narrow_paint.handle, "reason": "harness"}, ctx)
    try:
        tools = computer_tools._read_window({"find": "Tools"}, ctx)
        pressed = computer_tools._click_element({"ref": _ref(tools["output"], "Tools")}, ctx)
        assert pressed["status"] == "success", pressed
        assert "it opened" in pressed["summary"] and "Pencil" in pressed["summary"], pressed["summary"]
        assert "NOT VERIFIED" not in pressed["summary"]
        # The refs it gave work straight away.
        clicked = computer_tools._click_element({"ref": _ref(pressed["output"], "Pencil")}, ctx)
        assert clicked["status"] == "success", clicked
    finally:
        sessions.current(ctx.conversation_id).close("test finished")


def test_reading_over_and_over_without_acting_is_pointed_out(explorer):  # noqa: F811
    ctx = ToolContext(conversation_id=f"conv_nudge_{time.time_ns()}")
    computer_tools._control_window({"window": explorer.handle, "reason": "nudge"}, ctx)
    try:
        summaries = [computer_tools._read_window({"find": word}, ctx)["summary"]
                     for word in ("alpha", "draft", "gamma", "txt")]
        assert all("in a row" not in s for s in summaries[:3]), summaries
        assert "4 reads in a row without acting" in summaries[3], summaries[3]
    finally:
        sessions.current(ctx.conversation_id).close("test finished")
