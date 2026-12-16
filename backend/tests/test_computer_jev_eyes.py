"""Clicking by sight, on a real window (tools/jev_eyes.py). Jev's answer is stood
in for by where the button truly is, so what is tested is the arithmetic and the
question asked before a picture leaves."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

import win32gui

from primnox2.computer import session as sessions, targets, vision
from primnox2.models import jev
from primnox2.tools import computer as computer_tools, jev_eyes
from primnox2.tools.registry import ToolContext


@pytest.fixture
def window():
    title = f"Primnox sight {time.time_ns()}"
    proc = subprocess.Popen([sys.executable, str(Path(__file__).with_name("_testwindow.py")), title])
    try:
        found = None
        for _ in range(50):
            found = next((w for w in targets.enumerate_windows() if w.title == title), None)
            if found:
                break
            time.sleep(0.1)
        assert found, "the test window did not open"
        yield found
    finally:
        proc.terminate()


@pytest.fixture
def ctx(window, monkeypatch):
    monkeypatch.setattr(jev, "connection", lambda: ("https://openrouter.ai/api/v1", "k"))
    c = ToolContext(conversation_id=f"conv_sight_{time.time_ns()}")
    opened = computer_tools._control_window({"window": window.handle, "reason": "test"}, c)
    assert opened["status"] != "error", opened
    yield c
    sessions.close_session(c.conversation_id)


def _button(hwnd: int) -> int:
    return win32gui.FindWindowEx(hwnd, 0, "Button", None)


def _true_box(hwnd: int) -> dict:
    l, t, r, b = win32gui.GetWindowRect(hwnd)
    bl, bt, br, bb = win32gui.GetWindowRect(_button(hwnd))
    return {"left": (bl - l) / (r - l), "top": (bt - t) / (b - t),
            "right": (br - l) / (r - l), "bottom": (bb - t) / (b - t)}


def test_the_whole_window_is_in_the_picture(window):
    """The inside-sized picture cuts a title bar's height off the bottom."""
    l, t, r, b = win32gui.GetWindowRect(window.hwnd)
    assert vision.capture(window, whole=True).size == (r - l, b - t)


def test_the_click_goes_to_the_button_that_was_seen(window, ctx, monkeypatch):
    clicked, asked = [], []
    monkeypatch.setattr(jev_eyes.broker, "request", lambda **k: asked.append(k) or "allow_once")
    monkeypatch.setattr(jev, "find", lambda at, png, what: (0.97, _true_box(window.hwnd)))
    monkeypatch.setattr(jev_eyes.actions, "click_point",
                        lambda hwnd, x, y, **k: clicked.append((hwnd, x, y)) or "clicked")
    for _ in range(2):
        done = jev_eyes._click_seen({"what": "the Press Me button"}, ctx)
        assert done["status"] == "success", done
    hwnd, x, y = clicked[0]
    _, _, w, h = win32gui.GetClientRect(_button(window.hwnd))
    assert hwnd == _button(window.hwnd)
    assert abs(x - w / 2) <= 3 and abs(y - h / 2) <= 3
    assert len(asked) == 1 and asked[0]["always_ask"] is True        # once a window, whatever the setting


def test_no_means_no_picture_and_no_click(window, ctx, monkeypatch):
    monkeypatch.setattr(jev_eyes.broker, "request", lambda **k: jev_eyes.DENY)
    monkeypatch.setattr(jev, "find", lambda *a: pytest.fail("a picture was sent"))
    monkeypatch.setattr(jev_eyes.actions, "click_point", lambda *a, **k: pytest.fail("clicked"))
    assert "did not allow" in jev_eyes._click_seen({"what": "Press Me"}, ctx)["output"]
    assert jev_eyes._look_at_window({"statement": "it is open"}, ctx)["status"] == "error"


def test_unsure_is_not_clicked(window, ctx, monkeypatch):
    monkeypatch.setattr(jev_eyes.broker, "request", lambda **k: "allow_once")
    monkeypatch.setattr(jev, "find", lambda *a: (0.3, _true_box(window.hwnd)))
    monkeypatch.setattr(jev_eyes.actions, "click_point", lambda *a, **k: pytest.fail("clicked"))
    said = jev_eyes._click_seen({"what": "a Save button"}, ctx)
    assert said["status"] == "error" and "30%" in said["output"]


def test_the_title_bar_is_not_clicked(window, ctx, monkeypatch):
    monkeypatch.setattr(jev_eyes.broker, "request", lambda **k: "allow_once")
    monkeypatch.setattr(jev, "find", lambda *a: (0.95, {"left": 0.9, "top": 0.01, "right": 0.97, "bottom": 0.05}))
    monkeypatch.setattr(jev_eyes.actions, "click_point", lambda *a, **k: pytest.fail("clicked"))
    assert "title bar" in jev_eyes._click_seen({"what": "the close button"}, ctx)["output"]


def test_looking_says_yes_no_or_not_clear(window, ctx, monkeypatch):
    monkeypatch.setattr(jev_eyes.broker, "request", lambda **k: "allow_once")
    for so, word in ((0.95, "yes"), (0.1, "no"), (0.5, "not clear")):
        monkeypatch.setattr(jev, "check", lambda *a, so=so: so)
        assert jev_eyes._look_at_window({"statement": "a button shows"}, ctx)["output"].startswith(word + " (")
