"""The window Primnox works in can be seen: behind the panel, before everything else (2027-01-01).

It stayed where it was, minimised or under other windows, while the panel on top listed steps in it. Real windows, made by
`_testwindow.py`, one of them standing in for Primnox's own.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

from primnox2.computer import presence

_SCRIPT = Path(__file__).with_name("_testwindow.py")


@pytest.fixture
def windows():
    """(the panel, the window worked in, one that covers it)"""
    import win32gui
    made, found = [], []
    for part in ("Panel", "Work", "Cover"):
        title = f"Primnox View {part} {time.time_ns()}"
        made.append(subprocess.Popen([sys.executable, str(_SCRIPT), title]))
        for _ in range(60):
            time.sleep(0.25)
            if hwnd := win32gui.FindWindow("PrimnoxTestWindow", title):
                found.append(hwnd)
                break
    try:
        if len(found) < 3:
            pytest.skip("the test windows did not open")
        presence.out_of_view()
        assert presence.register(found[0])
        yield found
    finally:
        presence.out_of_view()
        presence._shell = 0
        for process in made:
            process.terminate()


def _order(*hwnds):
    """These windows as they stand, the one in front first."""
    import win32gui
    seen = []
    win32gui.EnumWindows(lambda hwnd, _: seen.append(hwnd) or True, None)
    return sorted(hwnds, key=seen.index)


def _put(hwnd, where):
    import win32con
    import win32gui
    win32gui.SetWindowPos(hwnd, where, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)


def test_a_covered_window_comes_up_right_behind_the_panel(windows):
    import win32con
    import win32gui
    panel, work, cover = windows
    _put(panel, win32con.HWND_TOPMOST)
    _put(cover, win32con.HWND_TOPMOST)
    _put(cover, win32con.HWND_NOTOPMOST)
    assert _order(panel, work, cover) == [panel, cover, work]
    typing_in = win32gui.GetForegroundWindow()
    presence.into_view(work, again=True).join(5)
    assert _order(panel, work, cover) == [panel, work, cover]
    assert not presence._on_top(work), "it must not stay above everything once control ends"
    assert win32gui.GetForegroundWindow() == typing_in


def test_a_minimised_one_comes_out_of_the_taskbar(windows):
    import win32con
    import win32gui
    panel, work, _ = windows
    _put(panel, win32con.HWND_TOPMOST)
    win32gui.ShowWindow(work, win32con.SW_SHOWMINNOACTIVE)
    assert win32gui.IsIconic(work)
    presence.into_view(work, again=True).join(5)
    assert not win32gui.IsIconic(work)
    assert win32gui.GetForegroundWindow() != work, "it took the keyboard"


def test_the_full_primnox_window_is_not_covered(windows):
    import win32con
    panel, work, _ = windows
    _put(work, win32con.HWND_TOPMOST)
    _put(work, win32con.HWND_NOTOPMOST)
    presence.into_view(work, again=True).join(5)
    assert _order(panel, work) == [panel, work]


def test_what_somebody_put_over_it_stays_there_until_the_work_moves(windows):
    import win32con
    panel, work, cover = windows
    _put(panel, win32con.HWND_TOPMOST)
    presence.into_view(work, again=True).join(5)
    _put(cover, win32con.HWND_TOPMOST)
    _put(cover, win32con.HWND_NOTOPMOST)
    assert presence.into_view(work) is None
    assert _order(work, cover) == [cover, work]
    presence.into_view(cover).join(5)
    presence.into_view(work).join(5)
    assert _order(panel, work, cover) == [panel, work, cover]


def test_in_a_browser_tab_nothing_moves(windows):
    _, work, _ = windows
    presence._shell = 0
    assert presence.into_view(work, again=True) is None
