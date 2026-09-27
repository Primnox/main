"""A window grant lasts while the agent is working, within a hard ceiling.

Measured through the app on 2026-09-25: asked to draw a sun, a local model
spent five minutes reading Paint's toolbar, and the grant — five minutes from
approval — expired just as it tried to draw ("No window is under control").
An idle grant still lapses after five minutes, which is the safety the short
window was for; an active one lives until 30 minutes from approval at most.
"""
from __future__ import annotations

import pytest

from primnox2.computer import grants, targets

TARGET = targets.Target(handle="win_1_2", hwnd=1, pid=2, title="Untitled - Paint",
                        window_class="X", process="mspaint.exe", bounds=(0, 0, 800, 600),
                        foreground=False, minimized=False)


@pytest.fixture
def clock(monkeypatch):
    now = [10_000.0]
    monkeypatch.setattr(grants.time, "time", lambda: now[0])
    return now


def _grant(clock) -> grants.Grant:
    return grants.Grant(handle=TARGET.handle, label="Paint", scope=grants.ACT,
                        granted_at=clock[0], last_used_at=clock[0])


def test_a_grant_in_use_outlives_five_minutes(clock):
    grant = _grant(clock)
    for _ in range(3):                       # an action every four minutes, twelve in all
        clock[0] += 240
        grants.require(grant, grants.ACT, TARGET)
    assert not grant.expired()


def test_an_idle_grant_still_lapses_after_five_minutes(clock):
    grant = _grant(clock)
    clock[0] += 240
    grants.require(grant, grants.READ, TARGET)
    clock[0] += grants.DEFAULT_TTL_S + 1
    with pytest.raises(grants.Denied):
        grants.require(grant, grants.ACT, TARGET)


def test_no_grant_outlives_the_ceiling_however_busy(clock):
    grant = _grant(clock)
    while clock[0] - grant.granted_at < grants.MAX_LIFE_S - 60:
        clock[0] += 60
        grants.require(grant, grants.ACT, TARGET)
    clock[0] += 120
    assert grant.expired()


def test_the_card_says_how_the_grant_lapses(clock):
    card = _grant(clock).describe()
    assert "when this reply finishes" in card
    assert f"{grants.DEFAULT_TTL_S // 60} minutes without any action" in card
    assert "Hold Esc" in card
