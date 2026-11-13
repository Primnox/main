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


def test_a_drawing_stops_when_the_user_holds_esc(monkeypatch):
    held = input_watch.InputHold(30, now=time.monotonic())

    @contextmanager
    def holding(seconds):
        yield held

    monkeypatch.setattr(input_watch, "holding_input", holding)
    drawn = []

    def stroke(n):
        drawn.append(n)
        if n == 2:
            held.released = True                    # the user holds Esc mid-drawing
        return f"stroke {n}"

    done, stopped = computer_tools._holding_input([1, 2, 3, 4], stroke, 10)
    assert drawn == [1, 2] and stopped is True and done == ["stroke 1", "stroke 2"]


def test_primnoxs_own_mouse_input_gets_through_a_hold():
    """A hold must never stop the strokes it exists to protect: those are
    injected, and pass. Real input cannot be made by a test — anything a
    program sends is injected — so what it holds back is covered by the rules
    in test_input_watch.py and by hand."""
    import win32api
    import win32con
    import win32gui

    home = win32gui.GetCursorPos()
    input_watch.watch(on_escape=lambda: None)
    try:
        with input_watch.holding_input(5) as held:
            assert held is not None
            time.sleep(0.2)                         # the mouse hook is armed
            win32api.mouse_event(win32con.MOUSEEVENTF_MOVE, 40, 0, 0, 0)
            time.sleep(0.2)
            assert win32gui.GetCursorPos() != home, "an injected move was held back"
    finally:
        win32api.SetCursorPos(home)
        input_watch.unwatch()


def test_primnoxs_own_mouse_input_is_never_a_takeover():
    """Reaching for the mouse ends control (takeover.py), but the hook must
    tell the user from Primnox: injected movement and clicks never count, and
    the mouse hook stays in for the session, not only during a hold. What real
    input does is covered by test_takeover.py's rules, since a test cannot
    make real input."""
    import win32api
    import win32con
    import win32gui

    fired = []
    home = win32gui.GetCursorPos()
    input_watch.watch(on_escape=lambda: None, on_takeover=lambda: fired.append(1))
    try:
        time.sleep(0.2)
        assert input_watch._watcher is not None and input_watch._watcher._mouse_hook
        for _ in range(5):
            win32api.mouse_event(win32con.MOUSEEVENTF_MOVE, 60, 0, 0, 0)
        time.sleep(0.3)
        assert fired == []
    finally:
        win32api.SetCursorPos(home)
        input_watch.unwatch()


def test_stopping_the_reply_lets_go_of_its_windows(explorer, conversation):  # noqa: F811
    """Measured 2026-09-25 through the app: after Stop, the grant ran on for
    five minutes and the screen kept glowing — Primnox still "in control"
    after the user had asked it to stop."""
    from fastapi.testclient import TestClient

    from primnox2.app import app
    from primnox2.chat import turns
    from primnox2.computer import glow

    turn = turns.create_turn(conversation, "draw something")
    ctx = ToolContext(conversation_id=conversation, turn_id=turn["turn_id"])
    computer_tools._control_window({"window": explorer.handle, "reason": "stop"}, ctx)
    assert sessions.live(conversation) and glow.current() != glow.OFF

    # No `with`: the app's shutdown would close every grant and prove nothing.
    TestClient(app).delete(f"/turns/{turn['turn_id']}")
    assert sessions.live(conversation) == []
    assert glow.current() == glow.OFF


def test_the_take_back_button_lets_go_and_tells_the_model(explorer):  # noqa: F811
    """Measured 2026-09-25: the chat's window timeline had no way to end
    control — only holding Esc, which it never mentioned — so the glow stayed
    up until the grant ran out."""
    from fastapi.testclient import TestClient

    from primnox2.app import app
    from primnox2.computer import glow

    ctx = ToolContext(conversation_id=f"conv_button_{time.time_ns()}")
    computer_tools._control_window({"window": explorer.handle, "reason": "button"}, ctx)
    assert sessions.live(ctx.conversation_id) and glow.current() != glow.OFF

    reply = TestClient(app).delete(f"/conversations/{ctx.conversation_id}/computer").json()
    assert reply == {"ok": True, "released": 1}
    assert sessions.live(ctx.conversation_id) == [] and glow.current() == glow.OFF
    result = computer_tools._read_window({}, ctx)
    assert result["status"] == "error" and "took back control" in result["summary"], result


def test_a_finished_reply_lets_go_of_its_windows(explorer, conversation):  # noqa: F811
    """The user, 2026-09-25: "the glow won't go after task completion" — the
    grant ran on for its five idle minutes after the answer."""
    from primnox2.chat import turns
    from primnox2.computer import glow
    from primnox2.kernel.events import bus

    turn = turns.create_turn(conversation, "draw something")
    ctx = ToolContext(conversation_id=conversation, turn_id=turn["turn_id"])
    computer_tools._control_window({"window": explorer.handle, "reason": "finish"}, ctx)
    assert sessions.live(conversation) and glow.current() != glow.OFF

    bus.emit("turn.completed", {"text": "done"}, conversation_id=conversation, turn_id=turn["turn_id"])
    assert sessions.live(conversation) == []
    assert glow.current() == glow.OFF


@pytest.mark.parametrize("tool, args", [
    ("draw", {"shapes": [{"shape": "circle", "center": [0.5, 0.5], "radius": 0.2}]}),
    ("drag_at", {"strokes": [{"from": [10, 10], "to": [50, 50]}]}),
])
def test_no_approval_is_asked_for_a_window_primnox_no_longer_controls(explorer, monkeypatch, tool, args):  # noqa: F811
    """Measured through the app: after the user took back control, a 9B asked
    to draw, and the user was shown a card to approve a drawing that could
    only be refused."""
    from primnox2.tools import runtime

    ctx = ToolContext(conversation_id=f"conv_precheck_{time.time_ns()}")
    computer_tools._control_window({"window": explorer.handle, "reason": "precheck"}, ctx)
    sessions.take_back(ctx.conversation_id)
    asked = []
    monkeypatch.setattr(runtime.broker, "request", lambda **kw: asked.append(kw) or runtime.DENY)
    result = runtime.execute(tool, args, ctx)
    assert result["status"] == "error" and "took back control" in str(result), result
    assert asked == [], "the user was asked to approve a call that could only be refused"
