"""Choosing a folder for Code (coding/pick.py), in the installed app too."""
from __future__ import annotations

import re
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from primnox2.coding import pick, routes

HERE = {"Origin": "http://localhost:5273"}
PACKAGE = Path(pick.__file__).resolve().parents[1]


@pytest.fixture
def client():
    from primnox2.app import app
    return TestClient(app, headers=HERE)


def test_the_folder_chosen_comes_back_and_cancel_is_none(client, monkeypatch):
    for chosen in (r"C:\Projects\a & b", None):
        monkeypatch.setattr(routes.pick, "choose_folder", lambda c=chosen: c)
        assert client.post("/code/pick-folder").json() == {"folder": chosen}


def test_a_window_that_did_not_open_is_said_and_is_not_a_cancel(client, monkeypatch):
    def fails():
        raise pick.CouldNotAsk("Windows couldn't open the window for choosing a folder.")
    monkeypatch.setattr(routes.pick, "choose_folder", fails)
    r = client.post("/code/pick-folder")
    assert r.status_code == 503 and "choosing a folder" in r.json()["detail"]


# What may start `sys.executable`: in the installed app that is the app, and not a Python that runs a script. The bridge
# to a ChatGPT plan and this window were both broken by it, for everybody who had installed Primnox and for nobody who ran
# the source.
MAY = {"settings/cli_connections.py",       # says "--bridge" to the app itself when it is packed
       "models/hearing.py",                 # says "--hear" to it, the same way
       "assets/page_drawer.py",             # and "--draw"
       "benchmark/service.py"}              # a developer's screen, from the source only


def test_nothing_else_runs_a_script_with_the_apps_own_program():
    found = {p.relative_to(PACKAGE).as_posix() for p in PACKAGE.rglob("*.py")
             if "node_vendor" not in p.parts and "others" not in p.parts      # other people's skills: run in a Code session, not by the app
             and re.search(r"\[\s*sys\.executable\s*,", p.read_text(encoding="utf-8"))}
    assert found <= MAY, f"use sandbox/interpreter.python_executable(), or Windows itself: {found - MAY}"


@pytest.mark.parametrize("first", ["cancelled", "refused"])
def test_when_the_window_it_belongs_to_closes_it_is_asked_again(monkeypatch, first):
    """Windows says Cancel, or that there is no such window. Nobody pressed anything."""
    asked = []

    def ask(owner):
        asked.append(owner)
        if owner is None:
            return r"C:\Projects\mine"
        if first == "refused":
            raise pick.CouldNotAsk("no such window")
        return None

    monkeypatch.setattr(pick, "_ask", ask)
    monkeypatch.setattr(pick, "_in_front", lambda: 7)
    monkeypatch.setattr(pick, "_still_there", lambda window: False)
    assert pick._windows() == r"C:\Projects\mine" and asked == [7, None]


def test_a_cancel_is_a_cancel_and_is_asked_once(monkeypatch):
    asked, clock = [], [0.0]

    def ask(owner):
        asked.append(owner)
        clock[0] += 5                                       # somebody looked, and pressed it
        return None

    monkeypatch.setattr(pick, "_ask", ask)
    monkeypatch.setattr(pick, "_in_front", lambda: 7)
    monkeypatch.setattr(pick, "time", type("T", (), {"monotonic": staticmethod(lambda: clock[0])}))
    for there in (True, False):
        monkeypatch.setattr(pick, "_still_there", lambda window, there=there: there)
        assert pick._windows() is None
    assert asked == [7, 7]


@pytest.mark.computer
@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own window")
@pytest.mark.parametrize("time_", range(3))
def test_the_real_window_opens_and_can_be_cancelled(time_):
    """More than once: it crashed now and then, after the answer."""
    import win32con
    import win32gui
    got: list = []
    asking = threading.Thread(target=lambda: got.append(pick.choose_folder()), daemon=True)
    asking.start()
    window = 0
    for _ in range(100):
        if window := win32gui.FindWindow("#32770", pick.TITLE):
            break
        time.sleep(0.1)
    assert window, "the window never opened"
    win32gui.PostMessage(window, win32con.WM_COMMAND, win32con.IDCANCEL, 0)
    asking.join(10)
    assert got == [None]
    time.sleep(1)


def test_what_goes_wrong_in_its_thread_is_said_where_it_was_asked(monkeypatch):
    def refused(owner):
        raise pick.CouldNotAsk("no")
    monkeypatch.setattr(pick, "_show", refused)
    if sys.platform != "win32":
        import ctypes
        monkeypatch.setattr(ctypes, "WinDLL", lambda name: type("Ole", (), {"CoInitializeEx": staticmethod(lambda *a: 0)}), raising=False)
    with pytest.raises(pick.CouldNotAsk, match="no"):
        pick._ask(None)
