"""Letting go of the desktop when Primnox stops.

The shell stops the backend by force (quitting, or installing an update), so
none of the backend's clean-up runs — and the Cua Driver's cursor lives in the
driver's own process, so it stayed on screen for up to a minute over a
Primnox that was gone. The shell now asks first (POST /computer/release), and
a packaged backend clears a cursor left over from one that was killed."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from primnox2.computer import cua_driver, cursor
from primnox2.computer import session as computer_sessions
from primnox2.tools import runtime as tools


def test_release_lets_go_of_every_window(monkeypatch):
    from primnox2.app import app

    reasons: list = []
    monkeypatch.setattr(tools, "COMPUTER_USE", True)
    monkeypatch.setattr(computer_sessions, "close_all",
                        lambda reason="shutdown", conversation_id=None: reasons.append((reason, conversation_id)) or 2)
    with TestClient(app) as client:
        body = client.post("/computer/release").json()
    assert body == {"ok": True, "released": 2}
    # The first; the test client closing then runs the app's own shutdown too.
    assert reasons[0] == ("Primnox is closing", None)


def test_a_leftover_cursor_is_hidden(monkeypatch):
    calls: list = []
    monkeypatch.setattr(cua_driver, "available", lambda: True)
    monkeypatch.setattr(cua_driver, "call", lambda tool, **args: calls.append((tool, args)) or {"ok": True})
    assert cursor.clear_leftover() is True
    assert calls == [("set_agent_cursor_enabled", {"enabled": False})]


def test_no_driver_nothing_to_clear(monkeypatch):
    monkeypatch.setattr(cua_driver, "available", lambda: False)
    monkeypatch.setattr(cua_driver, "call", lambda *a, **k: pytest.fail("the driver was called"))
    assert cursor.clear_leftover() is False


def test_a_driver_that_fails_does_not_stop_the_backend_starting(monkeypatch):
    def refuse(tool, **args):
        raise cua_driver.DriverError("gone")

    monkeypatch.setattr(cua_driver, "available", lambda: True)
    monkeypatch.setattr(cua_driver, "call", refuse)
    assert cursor.clear_leftover() is False
