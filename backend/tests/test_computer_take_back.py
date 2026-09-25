"""Taking control back: hold Esc, and Primnox lets go; move the mouse, and a
drawing stops. Spec: .planning/specs/agent-presence.md.

The session tests open real control sessions on real File Explorer; the
hook they start is the real low-level keyboard hook.
"""
from __future__ import annotations

import sys
import time
from contextlib import contextmanager

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

from primnox2.computer import input_watch, session as sessions
from primnox2.tools import computer as computer_tools
from primnox2.tools.registry import ToolContext
from test_computer_cua_defects import explorer, folder, cua_route  # noqa: F401  (fixtures)


def test_controlling_a_window_watches_for_esc_and_letting_go_stops(explorer):  # noqa: F811
    ctx = ToolContext(conversation_id=f"conv_watch_{time.time_ns()}")
    computer_tools._control_window({"window": explorer.handle, "reason": "watch"}, ctx)
    try:
        assert input_watch.watching(), "no keyboard hook while a window is under control"
    finally:
        sessions.current(ctx.conversation_id).close("test finished")
    time.sleep(0.3)
    assert not input_watch.watching(), "the hook outlived the last session"


def test_holding_esc_lets_go_of_every_window_and_says_so(explorer):  # noqa: F811
    ctx = ToolContext(conversation_id=f"conv_takeback_{time.time_ns()}")
    computer_tools._control_window({"window": explorer.handle, "reason": "take back"}, ctx)
    sessions.take_back_control()
    assert sessions.live(ctx.conversation_id) == []
    result = computer_tools._read_window({}, ctx)
    assert result["status"] == "error" and "took back control" in result["summary"], result


def test_a_drawing_stops_at_the_users_own_mouse(monkeypatch):
    guard = input_watch.MouseGuard()

    @contextmanager
    def armed():
        yield guard

    monkeypatch.setattr(input_watch, "mouse_guard", armed)
    drawn = []

    def stroke(n):
        drawn.append(n)
        if n == 2:
            guard.feed(injected=False)              # the user moves the mouse mid-drawing
        return f"stroke {n}"

    done, stopped = computer_tools._guarded([1, 2, 3, 4], stroke)
    assert drawn == [1, 2] and stopped is True and done == ["stroke 1", "stroke 2"]
