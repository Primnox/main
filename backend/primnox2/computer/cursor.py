"""Where the user sees Primnox working: the Cua Driver's own cursor.

The driver ships an animated agent cursor, `cua.default`, that plays a
different animation for idling and for each kind of action. Chosen on
2026-09-25 over Primnox's painted arrow (`pointer.py`): it is the cursor the
user wanted, and with every driver call in one named session there is one
cursor on screen, the same one the driver shows for drags it delivers.

The overlay is moved with `move_cursor` and no target, which the driver reads
as screen coordinates and delivers as synthetic events: the real mouse does
not move. Newer drivers call that `hover`, and say in the background, which
they refuse wherever it would move the real one. Primnox's arrow stands in only on a machine without the driver.
"""
from __future__ import annotations

import logging
import threading

from . import cua_driver, pointer

log = logging.getLogger("primnox2.computer.cursor")

# How long the cursor stays after the last action. The driver's default is 20
# seconds, and a local model thinks for 20-60 seconds between steps, so the
# cursor vanished in every pause of a task. 60 seconds is the most the driver
# allows — measured, it clamps 120 000 to 60 000. Hidden outright when Primnox
# lets go of the window, so this is only the gap between steps of one task.
LINGER_MS = 60_000

# The user wanted the cursor on screen for the whole of a task, not only 60
# seconds past the last action, so while Primnox holds a window it is put back
# where it is at this interval — inside the driver's 60-second ceiling.
KEEPALIVE_S = 45.0
# The newer driver hides it after 15 seconds and can't be told otherwise (0.91).
KEEPALIVE_NEWER_S = 10.0

_lock = threading.Lock()
_shown = False
_at: "tuple[int, int] | None" = None
_stop = threading.Event()
_configured_for = -1          # the driver session revival the settings were applied to


def _newer() -> bool:
    """Whether this driver has the newer names for its cursor (move_cursor and the two settings went in 0.82)."""
    names = cua_driver.tools()
    return "hover" in names and "move_cursor" not in names


def _go(x: int, y: int) -> None:
    if _newer():
        cua_driver.call("hover", x=int(x), y=int(y), delivery_mode="background")
    else:
        cua_driver.call("move_cursor", x=int(x), y=int(y), scope="window")


def _enable(on: bool) -> None:
    cua_driver.call("set_agent_cursor" if _newer() else "set_agent_cursor_enabled", enabled=on)


def _keep_on_screen(stop: threading.Event) -> None:
    while not stop.wait(min(KEEPALIVE_S, KEEPALIVE_NEWER_S) if _newer() else KEEPALIVE_S):
        with _lock:
            where = _at if _shown else None
        if where is None:
            return
        try:
            _go(*where)
        except (cua_driver.Unavailable, cua_driver.DriverError):
            return


def point(x: int, y: int) -> bool:
    """Put the driver's cursor on a screen point. False when there is no driver."""
    global _shown, _at, _stop
    if not cua_driver.available():
        return False
    global _configured_for
    with _lock:
        _at = (int(x), int(y))
        starting = not _shown
        if starting:
            _shown = True
            _stop = threading.Event()
    if starting:
        threading.Thread(target=_keep_on_screen, args=(_stop,), daemon=True,
                         name="primnox-cursor-keepalive").start()
    _go(x, y)
    # After the move, because the move is what revives an ended session — and a
    # revived session starts with the driver's defaults, not these.
    if starting or _configured_for != cua_driver.revivals:
        if not _newer():
            cua_driver.call("set_agent_cursor_motion", idle_hide_ms=LINGER_MS)
        _enable(True)
        _configured_for = cua_driver.revivals
    return True


def hide() -> None:
    """Take the cursor off screen: Primnox has let go of the window."""
    global _shown, _next
    with _wanted:
        _next = None                    # a place it hasn't gone to yet
    settled()                           # a move on its way would put it back
    with _lock:
        if not _shown:
            return
        _shown = False
        _stop.set()
    try:
        _enable(False)
    except (cua_driver.Unavailable, cua_driver.DriverError):
        pass


def clear_leftover() -> bool:
    """Hide a driver cursor a previous Primnox left on screen. The cursor
    belongs to the driver's own process, so a backend that was killed
    outright (a crash, Task Manager) left it up to LINGER_MS with nobody
    working. True when the driver was there to ask; never raises."""
    try:
        if not cua_driver.available():
            return False
        _enable(False)
        return True
    except (cua_driver.Unavailable, cua_driver.DriverError):
        return False


# The cursor is moved by a thread of its own, to the latest place asked for. Each move starts the driver's program and waits for the cursor to
# arrive, 0.6 s at least since its version 0.35, and a click waited for that before it was made (2027-01-01): what is for looking at
# must not hold up what it shows.
_wanted = threading.Condition()
_next: "tuple[int, int] | None" = None
_moving = False


def show(x: int, y: int) -> None:
    """Show where the next action lands, without waiting for it to be there."""
    global _next, _moving
    with _wanted:
        _next = (int(x), int(y))
        if not _moving:
            _moving = True
            threading.Thread(target=_move, daemon=True, name="primnox-cursor-move").start()


def _move() -> None:
    global _next, _moving
    while True:
        with _wanted:
            where, _next = _next, None
            if where is None:
                _moving = False
                _wanted.notify_all()
                return
        try:
            _show_now(*where)
        except Exception:                                   # noqa: BLE001 — a picture, and the next one is tried again
            log.debug("the cursor couldn't be moved", exc_info=True)


def settled(timeout: float = 10.0) -> bool:
    """Wait until it is where it was last sent. For whoever hides it after, and for tests."""
    with _wanted:
        return _wanted.wait_for(lambda: not _moving, timeout)


def _show_now(x: int, y: int) -> None:
    """Never raises for a driver that isn't there: Primnox's own arrow stands in."""
    try:
        if point(x, y):
            return
    except (cua_driver.Unavailable, cua_driver.DriverError):
        pass
    overlay = pointer.acquire()
    if overlay is not None:
        overlay.move_to(x, y)
