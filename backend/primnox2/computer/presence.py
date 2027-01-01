"""Primnox's own window, kept in front while Primnox works in another one.

While a window is under control, the desktop app turns into a compact panel
that floats on top (frontend `useControlMode`, shell `control_mode`), so the
user watches each step land in the application behind it and can stop or
correct it. Spec: .planning/specs/agent-presence-panel.md.

This module is the backend's half of that, and has three jobs.

  into_view — the window being worked in is brought up behind the panel, and
  out of the taskbar. Until 2027-01-01 it stayed where it was: minimised, or
  under whatever else was open, so the panel listed steps in a window nobody
  could see. The keyboard stays where it is.

  give_back — some actions need the target in the foreground for an instant:
  a key combination on a window that drops posted ones, typing into a field
  drawn by Chromium, a stroke on Paint's canvas. Afterwards the foreground
  goes back to where it was, or to the Primnox window if it was on the target
  already. A plain SetForegroundWindow was used before, and Windows refuses it
  often enough that "(the window kept focus)" was a common result line.

  step_aside — a borrowed-mouse gesture goes to whatever is on top at that
  point, and the panel is on top. Before a gesture whose area the panel
  covers, the panel moves to a corner of its screen that is clear of it, or,
  when none is, stops being on top for the length of the gesture.

The shell tells the backend which window is Primnox (`POST /computer/shell`);
without that, in a browser tab, give_back returns the foreground to wherever it
was and step_aside does nothing.
"""
from __future__ import annotations

import ctypes
import logging
import threading
import time
from contextlib import contextmanager
from ctypes import wintypes
from typing import Iterator

import win32api
import win32con
import win32gui
import win32process

logger = logging.getLogger(__name__)
_u32 = ctypes.windll.user32

# Space kept between the panel and the screen's edge when it steps aside: the
# same margin the shell places it with (frontend/src-tauri/src/lib.rs).
MARGIN = 16
# How long a launched program has to take the foreground for it to count as
# taking it from the user. Windows are already up when the launch call
# returns (apps.launch waits for them), so this only covers an activation that
# lands just after; every launch pays it, so it is kept short.
LAUNCH_WATCH_S = 0.5
POLL_S = 0.1

# How long the page may take to turn the Primnox window into the panel, which
# it does once it hears that control began.
PANEL_WAIT_S = 1.5

_lock = threading.Lock()
_shell: int = 0
_in_view: int = 0


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def register(hwnd: int) -> bool:
    """Remember which window is Primnox. Refuses anything that is not a live
    top-level window of another process — the backend has no window of its
    own, so a handle owned by this process is a mistake, not the shell."""
    try:
        hwnd = int(hwnd)
    except (TypeError, ValueError):
        return False
    if not hwnd or not win32gui.IsWindow(hwnd) or win32gui.GetParent(hwnd):
        return False
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    if pid == win32process.GetCurrentProcessId():
        return False
    global _shell
    with _lock:
        _shell = hwnd
    return True


def shell() -> "int | None":
    """The Primnox window, if one registered and it still exists."""
    with _lock:
        hwnd = _shell
    return hwnd if hwnd and win32gui.IsWindow(hwnd) else None


def foreground() -> int:
    return win32gui.GetForegroundWindow()


def _on_top(hwnd: int) -> bool:
    return bool(win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST)


def _activate(hwnd: int) -> bool:
    """Make `hwnd` the foreground window and say whether it took.

    `actions.bring_to_front` without its last resort: that one taps Alt, and
    an Alt tap while the target still has the keyboard opens its menu bar,
    which is the opposite of handing it back untouched. A plain call usually
    works here — this process has just sent the input Windows checks for — and
    sharing input with the current foreground thread covers the rest.

    When neither works, the rule Windows applies is "the process that sent
    the last input may move the foreground", and nothing here had sent any:
    measured, a give-back after `launch_app` (no input of ours) was refused by
    both calls. A mouse move of zero pixels is input from this process that
    moves nothing and opens nothing, and the call after it is allowed.
    """
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    for attempt in range(3):
        try:
            if attempt == 0:
                win32gui.SetForegroundWindow(hwnd)
            elif attempt == 2:
                win32api.mouse_event(win32con.MOUSEEVENTF_MOVE, 0, 0, 0, 0)
                win32gui.SetForegroundWindow(hwnd)
            else:
                current = win32gui.GetForegroundWindow()
                fg_thread, _ = win32process.GetWindowThreadProcessId(current)
                ours = win32api.GetCurrentThreadId()
                if fg_thread and fg_thread != ours and _u32.AttachThreadInput(ours, fg_thread, True):
                    try:
                        win32gui.BringWindowToTop(hwnd)
                        win32gui.SetForegroundWindow(hwnd)
                    finally:
                        _u32.AttachThreadInput(ours, fg_thread, False)
        except Exception:                               # noqa: BLE001 — refused; read it back
            pass
        time.sleep(0.05)
        if win32gui.GetForegroundWindow() == hwnd:
            return True
    return False


def into_view(target: int, again: bool = False) -> "threading.Thread | None":
    """Show the window Primnox works in: right behind the panel, in front of everything else, never with the keyboard.

    Once when control begins (`again`), and when the work moves to another window. Not at every step: whoever put something
    else over it since did so on purpose. Without a Primnox window of its own (a browser tab) nothing moves, for that would
    cover the tab."""
    global _in_view
    with _lock:
        if target == _in_view and not again:
            return None
        _in_view = target
    panel = shell()
    if not panel or panel == target or not win32gui.IsWindow(target):
        return None
    try:
        if win32gui.IsIconic(target):
            typing_in = win32gui.GetForegroundWindow()
            win32gui.ShowWindow(target, win32con.SW_SHOWNOACTIVATE)
            # It is asked not to take the keyboard, and did all the same where no other window had it (on Windows, 2027-01-01).
            if typing_in != target and win32gui.GetForegroundWindow() == target:
                give_back(typing_in, target)
    except Exception:                                   # noqa: BLE001 — another user's, or an administrator's: it stays
        logger.info("into_view: the window couldn't be taken out of the taskbar", exc_info=True)
    moving = threading.Thread(target=_raise_behind, args=(panel, target), name="primnox2-into-view", daemon=True)
    moving.start()
    return moving


def _raise_behind(panel: int, target: int) -> None:
    flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
    ends = time.monotonic() + PANEL_WAIT_S
    try:
        while not _on_top(panel) and time.monotonic() < ends:
            time.sleep(0.05)
        if not _on_top(panel):
            # The full window, or another chat is open in it. It stays in front, and a minimised one is left alone.
            if not win32gui.IsIconic(panel):
                win32gui.SetWindowPos(target, panel, 0, 0, 0, 0, flags)
            return
        if not _on_top(target):
            # Windows lets only the program in front put a window on top of the others, but any may make one topmost, and
            # one that stops being so stands before all that aren't.
            win32gui.SetWindowPos(target, win32con.HWND_TOPMOST, 0, 0, 0, 0, flags)
            win32gui.SetWindowPos(target, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, flags)
        win32gui.SetWindowPos(panel, win32con.HWND_TOPMOST, 0, 0, 0, 0, flags)
    except Exception:                                   # noqa: BLE001 — closed meanwhile, or an administrator's
        logger.info("into_view: the window couldn't be brought up", exc_info=True)


def out_of_view() -> None:
    """Nothing is under control any more: the next time begins afresh."""
    global _in_view
    with _lock:
        _in_view = 0


def give_back(previous: int, target: int) -> bool:
    """Return the foreground after an action that had to take it.

    To `previous` when that was some other window the user was in; to the
    Primnox window when `previous` was the target itself (the target was in
    front before this action, usually because an earlier one put it there) or
    is gone. True when the foreground is somewhere other than the target
    afterwards, read back rather than assumed.
    """
    usable = (previous and previous != target and win32gui.IsWindow(previous)
              and win32gui.IsWindowVisible(previous))
    destination = previous if usable else shell()
    # A Primnox window the user minimised stays minimised: it is the fallback
    # for keeping the step list in view, not a reason to pop it back up.
    if not destination or (destination != previous and win32gui.IsIconic(destination)):
        return False
    if win32gui.GetForegroundWindow() == destination:
        return True
    if _activate(destination):
        return True
    logger.info("give_back: Windows kept the foreground on %s", win32gui.GetForegroundWindow())
    return False


def after_launch(previous: int, windows: list[int]) -> bool:
    """A program just started. If one of its windows took the foreground from
    the user, give it back. Returns whether anything had to be given back."""
    if not windows:
        return False
    started = set(windows)
    deadline = time.time() + LAUNCH_WATCH_S
    while time.time() < deadline:
        current = win32gui.GetForegroundWindow()
        if current in started and current != previous:
            give_back(previous, current)
            return True
        time.sleep(POLL_S)
    return False


def _overlap(a: tuple, b: tuple) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _work_area(hwnd: int) -> tuple:
    monitor = _u32.MonitorFromWindow(wintypes.HWND(hwnd), 2)   # MONITOR_DEFAULTTONEAREST
    info = _MonitorInfo()
    info.cbSize = ctypes.sizeof(_MonitorInfo)
    _u32.GetMonitorInfoW(monitor, ctypes.byref(info))
    r = info.rcWork
    return r.left, r.top, r.right, r.bottom


def clear_spot(panel: tuple, area: tuple, avoid: list[tuple]) -> "tuple[int, int] | None":
    """A top-left for a panel of this size, in one of the work area's corners,
    that overlaps none of `avoid`. Kept on the side it is already on when that
    side has a clear corner, so it moves the shortest way."""
    width, height = panel[2] - panel[0], panel[3] - panel[1]
    left, top = area[0] + MARGIN, area[1] + MARGIN
    right, bottom = area[2] - MARGIN - width, area[3] - MARGIN - height
    corners = [(right, bottom), (right, top), (left, bottom), (left, top)]
    if panel[0] < (area[0] + area[2]) / 2 - width / 2:
        corners = [(left, bottom), (left, top), (right, bottom), (right, top)]
    for x, y in corners:
        spot = (x, y, x + width, y + height)
        if not any(_overlap(spot, rect) for rect in avoid):
            return x, y
    return None


@contextmanager
def step_aside(avoid: list[tuple]) -> Iterator[None]:
    """Keep the panel off the screen area a borrowed-mouse gesture will use.

    Only while the panel is the on-top one: a full-size Primnox window that is
    not on top goes behind the target when the gesture brings it forward, and
    moving it about would only be in the way.
    """
    hwnd = shell()
    if not hwnd or not avoid or not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd) \
            or not _on_top(hwnd):
        yield
        return
    panel = win32gui.GetWindowRect(hwnd)
    if not any(_overlap(panel, rect) for rect in avoid):
        yield
        return

    spot = clear_spot(panel, _work_area(hwnd), avoid)
    if spot is not None:
        # Left where it lands: moving back afterwards would make the panel
        # jump about over the work it is there to show.
        win32gui.SetWindowPos(hwnd, 0, spot[0], spot[1], 0, 0,
                              win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
        yield
        return

    flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
    win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, flags)
    try:
        yield
    finally:
        if win32gui.IsWindow(hwnd):
            win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, flags)


@contextmanager
def borrowing(target: int, avoid: list[tuple]) -> Iterator[None]:
    """Around a run of real-mouse gestures: out of their way first, and the
    foreground handed back after the last one."""
    previous = foreground()
    try:
        with step_aside(avoid):
            yield
    finally:
        give_back(previous, target)


def gesture_area(start: tuple, end: tuple, pad: int = 12) -> tuple:
    """The screen box one stroke sweeps, with room for the pointer."""
    return (min(start[0], end[0]) - pad, min(start[1], end[1]) - pad,
            max(start[0], end[0]) + pad, max(start[1], end[1]) + pad)
