"""Where the user sees Primnox working: the Cua Driver's own cursor.

The driver ships an animated agent cursor, `cua.default`, that plays a
different animation for idling and for each kind of action. Chosen on
2026-09-25 over Primnox's painted arrow (`pointer.py`): it is the cursor the
user wanted, and with it on screen there is one cursor, not two — the driver
also shows it for the clicks and drags it delivers itself.

The overlay is moved with `move_cursor` and no target, which the driver reads
as screen coordinates and delivers as synthetic events: the real mouse does
not move. Primnox's arrow stands in only on a machine without the driver.
"""
from __future__ import annotations

from . import cua_driver, pointer


def point(x: int, y: int) -> bool:
    """Put the driver's cursor on a screen point. False when there is no driver."""
    if not cua_driver.available():
        return False
    cua_driver.call("move_cursor", x=int(x), y=int(y), scope="window")
    return True


def show(x: int, y: int) -> None:
    """Show where the next action lands. Never raises: losing the picture must
    not cost the action it was showing."""
    try:
        if point(x, y):
            return
    except (cua_driver.Unavailable, cua_driver.DriverError):
        pass
    overlay = pointer.acquire()
    if overlay is not None:
        overlay.move_to(x, y)
