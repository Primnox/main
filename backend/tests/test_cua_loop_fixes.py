"""What made a 9B loop in Spotify (2026-09-26), each closed where it began.

Asked to play Michael's songs, it spent all sixteen steps: its first read
through the Cua Driver held 5 elements (the app had not switched its tree on
yet), one of them the browser shell's invisible 0x0 "Address and search bar",
which it took for the search box; focusing that crashed with AttributeError;
it then named a control ("Music") where a ref belonged and was answered with a
list of bare refs.
"""
from __future__ import annotations

import threading

import pytest

from primnox2.computer import cua, cua_driver, session as sessions, targets, tree
from test_computer_cua import element, snapshot


def node(ref: str, name: str, *, role: str = "Button", bounds=(0, 0, 10, 10)) -> tree.Element:
    return tree.Element(ref=ref, role=role, name=name, value="", patterns=["invoke"],
                        bounds=bounds, enabled=True, depth=1, hwnd=0)


# ── An invisible control is not one to use ──────────────────────────────────

def test_a_zero_size_control_is_not_actionable():
    assert not node("e1", "Address and search bar", role="Edit", bounds=(0, 0, 0, 0)).actionable()
    assert not node("e2", "Hidden", bounds=(40, 40, 40, 90)).actionable()
    assert node("e3", "What do you want to play?", role="ComboBox", bounds=(192, 8, 665, 56)).actionable()


# ── A Chromium app's first answer is a stub: ask again, once ────────────────

@pytest.fixture
def spotify():
    return targets.Target(handle="win_7_8", hwnd=7_000_001, pid=8, title="Spotify Premium",
                          window_class="Chrome_WidgetWin_1", process="Spotify.exe",
                          bounds=(0, 0, 960, 1032), foreground=False, minimized=False)


def test_the_driver_route_waits_for_a_chromium_tree_and_no_longer(spotify, monkeypatch):
    stub = snapshot(element(0, "Document", "xpui"),
                    element(1, "Edit", "Address and search bar", frame={"x": 0, "y": 0, "w": 0, "h": 0}))
    full = snapshot(element(0, "Document", "Spotify"),
                    # A page with only a handful of names in it is still being built (tree._stub_document).
                    *({**element(1 + n, "Text", f"Song {n}"), "depth": 2} for n in range(9)),
                    element(10, "ComboBox", "What do you want to play?"),
                    element(11, "Button", "Search"))
    served = [stub, full]
    calls: list[str] = []

    def call(tool, **args):
        calls.append(tool)
        return (served.pop(0) if len(served) > 1 else served[0]) if tool == "get_window_state" else {"ok": True}

    monkeypatch.setattr(cua_driver, "available", lambda: True)
    monkeypatch.setattr(cua_driver, "call", call)
    monkeypatch.setattr(cua.time, "sleep", lambda s: None)
    read = cua.read(spotify)
    # The stub, what came, and once more to see that it is all there. It was one wait of 1.2 s however soon it came.
    assert calls.count("get_window_state") == 3
    names = [e.name for e in read.actionable()]
    assert "What do you want to play?" in names and "Search" in names
    assert "Address and search bar" not in names


def test_a_window_that_is_not_chromium_is_read_once(monkeypatch):
    notepad = targets.Target(handle="win_9_9", hwnd=9_000_001, pid=9, title="Notepad", window_class="Notepad",
                             process="notepad.exe", bounds=(0, 0, 400, 300), foreground=False, minimized=False)
    calls: list[str] = []

    def call(tool, **args):
        calls.append(tool)
        return snapshot(element(0, "Document", "text")) if tool == "get_window_state" else {"ok": True}

    monkeypatch.setattr(cua_driver, "available", lambda: True)
    monkeypatch.setattr(cua_driver, "call", call)
    cua.read(notepad)
    assert calls.count("get_window_state") == 1


# ── A control named where its ref belongs ───────────────────────────────────

class Reads:
    """Just what Session.element needs of a session, for its by-name path."""

    def __init__(self, cua_read=None, window_read=None):
        self._lock = threading.RLock()
        self.cua, self.snapshot, self.page = cua_read, window_read, None
        self.generation = 5
        self.last_resolution = None

    def _read_named(self, backend):
        return sessions.Session._read_named(self, backend)

    def _by_name(self, name):
        return sessions.Session._by_name(self, name)


def read_of(*elements) -> tree.Snapshot:
    return tree.Snapshot(handle="win_7_8", title="Spotify Premium", elements=list(elements))


def test_a_unique_name_resolves_to_its_control():
    music = node("c9", "Music")
    reads = Reads(cua_read=read_of(node("c1", "Search"), music))
    assert sessions.Session.element(reads, "Music") is music
    assert sessions.Session.element(reads, " music ") is music
    assert reads.last_resolution["resolved"] == "by name"


def test_a_name_that_starts_like_a_ref_letter_is_still_a_name():
    cancel = node("e4", "cancel")
    reads = Reads(window_read=read_of(cancel))
    assert sessions.Session.element(reads, "cancel") is cancel


def test_two_controls_with_the_name_are_a_question_answered_with_names():
    reads = Reads(cua_read=read_of(node("c1", "Play"), node("c2", "Play")))
    with pytest.raises(LookupError) as raised:
        sessions.Session.element(reads, "Play")
    assert "2 controls here are called 'Play'" in str(raised.value)
    assert "c1@5 'Play'" in str(raised.value) and "c2@5 'Play'" in str(raised.value)


def test_an_unknown_name_lists_what_is_there_by_name():
    reads = Reads(cua_read=read_of(node("c1", "Search"), node("c2", "Home")))
    with pytest.raises(LookupError) as raised:
        sessions.Session.element(reads, "Music")
    said = str(raised.value)
    assert "not a ref" in said and "c1@5 'Search'" in said and "c2@5 'Home'" in said


def test_an_invisible_control_is_never_the_one_a_name_picks():
    reads = Reads(cua_read=read_of(node("c1", "Address and search bar", role="Edit", bounds=(0, 0, 0, 0))))
    with pytest.raises(LookupError):
        sessions.Session.element(reads, "Address and search bar")
