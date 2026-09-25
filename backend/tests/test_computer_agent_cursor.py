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
    monkeypatch.setattr(pointer, "acquire", lambda: painted.append(True))
    cursor.show(100, 200)
    assert moved and moved[0][0] == "move_cursor" and moved[0][1]["x"] == 100
    assert painted == []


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
    assert arrow.at == (100, 200)
