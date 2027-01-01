"""The on-screen cursor is the Cua Driver's own, `cua.default`.

Chosen on 2026-09-25 over Primnox's painted arrow: the driver's cursor is
animated per action and is the one the user wanted. Primnox's arrow is kept
only for a machine without the driver, where there is no cua.default to show.
"""
from __future__ import annotations

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

from primnox2.computer import cua_driver, cursor, pointer


def test_the_driver_cursor_is_pointed_on_the_real_driver():
    if not cua_driver.available():
        pytest.skip("the Cua Driver is not running")
    assert cursor.point(640, 360) is True


def test_with_the_driver_running_primnox_draws_no_arrow_of_its_own(monkeypatch):
    moved, painted = [], []
    monkeypatch.setattr(cua_driver, "available", lambda: True)
    monkeypatch.setattr(cua_driver, "call", lambda tool, **args: moved.append((tool, args)) or {})
    monkeypatch.setattr(cursor, "_newer", lambda: False)
    monkeypatch.setattr(pointer, "acquire", lambda: painted.append(True))
    cursor.show(100, 200)
    assert cursor.settled()
    moves = [args for tool, args in moved if tool == "move_cursor"]
    assert moves and moves[0]["x"] == 100
    assert painted == []


# ── It stays while Primnox works, and it is one cursor ──────────────────────

def test_driver_calls_share_one_named_session(monkeypatch):
    """The cursor's settings belong to a named session. Primnox's own moves
    and the drags the driver delivers have to be in the same one, or there
    are two cursors on screen."""
    sent = []
    monkeypatch.setattr(cua_driver, "_run", lambda args, stdin="": sent.append((args[1], stdin)) or "{}")
    cua_driver.call("drag", from_x=1, from_y=2, to_x=3, to_y=4)
    cua_driver.call("list_apps")
    assert f'"session": "{cua_driver.SESSION}"' in sent[0][1]
    assert "session" not in sent[1][1], "listing apps is global and refuses a session"


def test_an_ended_driver_session_is_revived_and_the_call_retried(monkeypatch):
    """Measured on the real driver: the named session ended between test runs,
    and from then on every call in it — drags and clicks included — failed
    with "session 'primnox' has ended ... Call start_session with this id to
    revive it". Ordinary actions never revive a name, so the transport does."""
    sent, ended = [], [True]

    def run(args, stdin=""):
        tool = args[1]
        sent.append(tool)
        if tool == "start_session":
            ended[0] = False
            return "{}"
        if ended[0]:
            return "session 'primnox' has ended; tool call 'drag' was rejected. Call start_session"
        return '{"ok": true}'

    monkeypatch.setattr(cua_driver, "_run", run)
    assert cua_driver.call("drag", from_x=1, from_y=2, to_x=3, to_y=4) == {"ok": True}
    assert sent == ["drag", "start_session", "drag"]


def test_the_cursor_is_kept_on_screen_between_steps(monkeypatch):
    """The user wanted it to stay constantly, and the driver hides it after at
    most 60 seconds idle, so it is nudged back in place until Primnox lets go."""
    import time

    calls = []
    monkeypatch.setattr(cua_driver, "available", lambda: True)
    monkeypatch.setattr(cua_driver, "call", lambda tool, **args: calls.append((tool, args)) or {})
    monkeypatch.setattr(cursor, "KEEPALIVE_S", 0.05)
    monkeypatch.setattr(cursor, "_newer", lambda: False)
    cursor.hide()
    cursor.point(300, 400)
    time.sleep(0.3)
    kept = [a for t, a in calls if t == "move_cursor"]
    assert len(kept) >= 3 and all((a["x"], a["y"]) == (300, 400) for a in kept), kept
    cursor.hide()
    settled = len(calls)
    time.sleep(0.2)
    assert len(calls) == settled, "the cursor was kept after Primnox let go"


def test_the_cursor_stays_while_primnox_works_and_goes_when_it_is_done():
    """With the driver's 20-second default, the cursor vanished during every
    pause while a local model thought about its next step (20-60 s)."""
    if not cua_driver.available():
        pytest.skip("the Cua Driver is not running")
    assert cursor.point(640, 360) is True
    state = cua_driver.call("get_agent_cursor_state")
    assert state["enabled"] is True
    if not cursor._newer():                 # the newer one can't be told, and is nudged more often instead
        assert state["motion"]["idle_hide_ms"] == cursor.LINGER_MS
    cursor.hide()
    assert cua_driver.call("get_agent_cursor_state")["enabled"] is False


def test_without_the_driver_the_arrow_stands_in(monkeypatch):
    class Arrow:
        def __init__(self):
            self.at = None

        def move_to(self, x, y):
            self.at = (x, y)

    arrow = Arrow()
    monkeypatch.setattr(cua_driver, "available", lambda: False)
    monkeypatch.setattr(pointer, "acquire", lambda: arrow)
    cursor.show(100, 200)
    assert cursor.settled()
    assert arrow.at == (100, 200)
