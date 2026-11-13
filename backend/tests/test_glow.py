"""The screen's edges glow while Primnox is in control.

Spec: .planning/specs/agent-presence.md. What it shows, when, and how the
gradient flows round the screen are pure and tested here; the windows that
show it are tested on the real desktop in test_computer_glow.py.
"""
from __future__ import annotations

import pytest

from primnox2.computer import glow, input_watch
from primnox2.computer.glow import BORROWED, OFF, WAITING, WORKING


def test_the_glow_says_the_most_important_thing_happening():
    assert glow.state_for(controlling=False, waiting=True, borrowed=True) == OFF
    assert glow.state_for(controlling=True, waiting=False, borrowed=False) == WORKING
    assert glow.state_for(controlling=True, waiting=True, borrowed=False) == WAITING
    assert glow.state_for(controlling=True, waiting=True, borrowed=True) == BORROWED


def test_each_state_looks_different_and_only_a_borrowed_mouse_is_labelled():
    working = glow.look_for(WORKING, reduced_motion=False)
    waiting = glow.look_for(WAITING, reduced_motion=False)
    borrowed = glow.look_for(BORROWED, reduced_motion=False)
    assert glow.look_for(OFF, reduced_motion=False) is None
    assert working.flowing and working.breathing and not working.labelled
    assert not waiting.flowing and not waiting.breathing, "a waiting approval is steady"
    assert borrowed.labelled and borrowed.alpha > working.alpha, "a borrowed mouse is brighter"


def test_nothing_moves_when_windows_is_asked_for_less_motion():
    for state in (WORKING, WAITING, BORROWED):
        look = glow.look_for(state, reduced_motion=True)
        assert not look.flowing and not look.breathing, state
        assert glow.level(look, 0.7) == glow.level(look, 2.9) == look.alpha
        assert glow.travelled(look, 5.0) == 0.0
    assert glow.look_for(BORROWED, reduced_motion=True).labelled, "the label is not motion"


def test_a_breath_stays_between_its_dimmest_and_full_strength():
    look = glow.look_for(WORKING, reduced_motion=False)
    levels = [glow.level(look, t / 10) for t in range(80)]
    assert min(levels) == pytest.approx(look.alpha * glow.BREATH_LOW, abs=2)
    assert max(levels) == pytest.approx(look.alpha, abs=2)


@pytest.mark.parametrize("rect", [(0, 0, 1920, 1080), (1920, 0, 3200, 1024), (0, 0, 1366, 768)])
def test_the_gradient_runs_unbroken_round_every_corner(rect):
    """Each strip is its own window showing its own bitmap, so a mistake in
    the offset arithmetic would show as a hard colour step at a corner, and
    only while the gradient is flowing."""
    top, right, bottom, left = glow.strips(rect)
    width, height = rect[2] - rect[0], rect[3] - rect[1]
    for flowed in (0.0, 37.4, 333.0, 1500.6):
        meetings = [
            (top.colour_at(width - 1, flowed), right.colour_at(0, flowed)),
            (right.colour_at(height - 1, flowed), bottom.colour_at(width - 1, flowed)),
            (bottom.colour_at(0, flowed), left.colour_at(height - 1, flowed)),
            (left.colour_at(0, flowed), top.colour_at(0, flowed)),
        ]
        for a, b in meetings:
            assert max(abs(x - y) for x, y in zip(a, b)) <= 4, (flowed, a, b)


def test_the_gradient_flows_clockwise():
    top, _, bottom, _ = glow.strips((0, 0, 1920, 1080))
    # Along the top, clockwise is rightwards: a colour moves to higher x.
    assert top.colour_at(500 + 40, 40.0) == top.colour_at(500, 0.0)
    # Along the bottom it is leftwards.
    assert bottom.colour_at(500 - 40, 40.0) == bottom.colour_at(500, 0.0)


def test_a_strips_bitmap_has_room_to_flow_and_is_strongest_at_the_edge():
    top, right, bottom, _ = glow.strips((0, 0, 1280, 720), thickness=20)
    image = glow.render(top)
    assert image.size == (1280 + top.period, 20)
    assert image.getpixel((10, 0))[3] == 255 and image.getpixel((10, 19))[3] < 10
    assert glow.render(bottom).getpixel((10, 0))[3] < 10, "the bottom strip's edge is its last row"
    edge = glow.render(right)
    assert edge.size == (20, 720 + right.period)
    assert edge.getpixel((19, 5))[3] == 255 and edge.getpixel((0, 5))[3] < 10


@pytest.fixture
def held(monkeypatch):
    """Control held, without starting the thread that draws it."""
    monkeypatch.setattr(glow, "_ensure_thread", lambda: None)
    monkeypatch.setattr(glow, "_subscribe", lambda: None)
    glow.hold(still_in_control=lambda: True)
    yield
    glow.release()


def _event(kind, job):
    return {"kind": kind, "payload": {"job_id": job}}


def test_an_approval_card_or_a_question_holds_the_glow_steady(held):
    assert glow.current() == WORKING
    glow._on_event(_event("permission.request", "perm_1"))
    assert glow.current() == WAITING
    glow._on_event(_event("question.asked", "q_1"))
    glow._on_event(_event("permission.resolved", "perm_1"))
    assert glow.current() == WAITING, "the question is still waiting"
    glow._on_event(_event("question.resolved", "q_1"))
    assert glow.current() == WORKING
    glow._on_event(_event("tool.call", "job_9"))
    assert glow.current() == WORKING


def test_borrowing_the_mouse_brightens_the_glow_for_as_long_as_it_is_held(held):
    with input_watch.holding_input(5):
        assert glow.current() == BORROWED
    assert glow.current() == WORKING


def test_letting_go_ends_the_glow_and_forgets_waiting_cards(held):
    glow._on_event(_event("permission.request", "perm_2"))
    glow.release()
    assert glow.current() == OFF
    glow.hold(still_in_control=lambda: True)
    assert glow.current() == WORKING, "a card from before was carried into the next control"


def test_the_label_says_what_is_happening_and_how_to_stop_it():
    """The launch video's line, plus the one thing a person needs to know."""
    assert glow.LABEL.startswith("Primnox is using your computer") and "hold Esc to stop" in glow.LABEL
