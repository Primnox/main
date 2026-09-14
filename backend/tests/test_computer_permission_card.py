"""The approval card, which is the only boundary Computer Use has.

Everything else in this package can be argued about. This cannot: the user
reads one card and clicks one button, and if that card can be misread then the
grant means nothing. So these test the card's TEXT, not the machinery behind
it.

No real windows. The card is a string built from window metadata, and spawning
a desktop to assert on a sentence is a cost with no evidence behind it.
"""
from __future__ import annotations

import sys

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32", reason="Computer Use is Windows-only")

from primnox2.computer import targets
from primnox2.tools import computer


def win(handle, title, process="app.exe"):
    return targets.Target(
        handle=handle, hwnd=int(handle.split("_")[1]), pid=int(handle.split("_")[2]),
        title=title, window_class="X", process=process,
        bounds=(0, 0, 800, 600), foreground=False, minimized=False)


TARGET = win("win_1_1", "(342) How Cyberpunk 2077 Came Back - YouTube - Opera",
             "opera.exe")
OTHER = win("win_2_2", "Reliability Monitor", "explorer.exe")


@pytest.fixture
def desktop(monkeypatch):
    """Two windows, named as the pair that produced the real failure."""
    monkeypatch.setattr(targets, "enumerate_windows", lambda **k: [TARGET, OTHER])
    monkeypatch.setattr(
        targets, "resolve",
        lambda h: next(w for w in (TARGET, OTHER) if w.handle == h))


def test_a_reason_naming_another_window_is_flagged(desktop):
    """The measured failure, reproduced.

    The card read "Primnox says it needs this in order to: Reliability Monitor
    window identified from list_windows results" directly above "Control (342)
    How Cyberpunk 2077 ... - Opera". Both lines true; the juxtaposition is the
    hazard. A person skimming reads the phrase they asked for and allows a
    signed-in browser.
    """
    warning = computer._reason_conflict(
        "Reliability Monitor window identified from list_windows results",
        TARGET.handle)
    assert "WARNING" in warning
    assert "Reliability Monitor" in warning
    assert "Opera" in warning


def test_a_reason_naming_the_target_is_silent(desktop):
    """The common case must stay quiet, or the warning becomes furniture."""
    assert computer._reason_conflict(
        "user wants to see the Reliability Monitor contents", OTHER.handle) == ""


def test_a_reason_naming_no_window_is_silent(desktop):
    assert computer._reason_conflict("the user asked me to", TARGET.handle) == ""


def test_no_reason_is_silent(desktop):
    assert computer._reason_conflict("", TARGET.handle) == ""
    assert computer._reason_conflict("   ", TARGET.handle) == ""


def test_a_short_title_does_not_fire_on_a_coincidence(monkeypatch):
    """`REASON_MATCH_CHARS` exists so that a window called "Arc" or "Settings"
    does not match every sentence containing the word."""
    short = win("win_3_3", "Arc", "arc.exe")
    monkeypatch.setattr(targets, "enumerate_windows", lambda **k: [TARGET, short])
    monkeypatch.setattr(
        targets, "resolve",
        lambda h: next(w for w in (TARGET, short) if w.handle == h))
    assert computer._reason_conflict(
        "following the arc of the conversation", TARGET.handle) == ""


def test_the_card_still_renders_when_the_desktop_cannot_be_read(monkeypatch):
    """A card missing its warning is yesterday's card. A card that raises is a
    dead turn — so every failure here degrades to silence."""
    def boom(**kwargs):
        raise OSError("no desktop")

    monkeypatch.setattr(targets, "enumerate_windows", boom)
    assert computer._reason_conflict("anything at all", "win_1_1") == ""
