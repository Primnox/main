"""Reaching for your own mouse ends Primnox's control (launch-video gap 1).

The decision, without Windows: what counts as the user taking the mouse back.
The hook that feeds it and the session it ends are covered on Windows by
test_computer_take_back.py.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.computer import takeover
from primnox2.computer.takeover import WM_MOUSEMOVE, WM_MOUSEWHEEL, Takeover

LBUTTONDOWN, LBUTTONUP, RBUTTONDOWN = 0x0201, 0x0202, 0x0204


def moves(t: Takeover, points, *, start=0.0, step=0.02, injected=False) -> list[bool]:
    return [t.feed(WM_MOUSEMOVE, x, y, injected=injected, at=start + i * step)
            for i, (x, y) in enumerate(points)]


@pytest.mark.parametrize("message", [LBUTTONDOWN, RBUTTONDOWN, WM_MOUSEWHEEL])
def test_a_click_or_the_wheel_takes_control_back(message):
    assert Takeover().feed(message, 10, 10, injected=False, at=0.0)


def test_a_real_movement_takes_control_back():
    fired = moves(Takeover(), [(0, 0), (40, 0), (80, 0), (120, 0), (160, 0)])
    assert fired == [False, False, False, False, True]


def test_a_nudge_or_a_slow_drift_does_not():
    """A desk knocked moves a few pixels; a mouse settling drifts slowly."""
    t = Takeover()
    assert not any(moves(t, [(0, 0), (3, 1), (5, 2), (4, 4)]))
    # 140 px, but over four seconds: never MOVE_PX inside half a second.
    assert not any(moves(Takeover(), [(i * 10, 0) for i in range(15)], step=0.3))


def test_primnoxs_own_input_never_counts():
    t = Takeover()
    assert not t.feed(LBUTTONDOWN, 0, 0, injected=True, at=0.0)
    assert not any(moves(t, [(i * 100, 0) for i in range(5)], injected=True))


def test_a_release_on_its_own_is_not_a_takeover():
    """A button already down when the session began comes up on its own."""
    assert not Takeover().feed(LBUTTONUP, 0, 0, injected=False, at=0.0)


def test_it_fires_once_until_control_is_handed_over_again():
    t = Takeover()
    assert t.feed(LBUTTONDOWN, 0, 0, injected=False, at=0.0)
    assert not t.feed(LBUTTONDOWN, 0, 0, injected=False, at=0.1)
    t.reset()
    assert t.feed(LBUTTONDOWN, 0, 0, injected=False, at=0.2)


def test_on_unless_turned_off(monkeypatch):
    monkeypatch.delenv("PRIMNOX2_LET_GO_ON_MOUSE", raising=False)
    assert takeover.enabled()
    monkeypatch.setenv("PRIMNOX2_LET_GO_ON_MOUSE", "off")
    assert not takeover.enabled()


def test_settings_offer_it_on_by_default_and_turn_it_off(monkeypatch):
    monkeypatch.delenv("PRIMNOX2_LET_GO_ON_MOUSE", raising=False)
    client = TestClient(app)
    described = client.get("/settings").json()
    assert described["defaults"]["computer.let_go_on_mouse"] == "on"
    assert described["allowed"]["computer.let_go_on_mouse"] == ["off", "on"]
    try:
        saved = client.patch("/settings", json={"settings": {"computer.let_go_on_mouse": "off"}}).json()
        assert not saved.get("rejected") and not takeover.enabled()
        assert client.patch("/settings", json={"settings": {"computer.let_go_on_mouse": "maybe"}}).json()["rejected"]
    finally:
        client.patch("/settings", json={"settings": {"computer.let_go_on_mouse": "on"}})
