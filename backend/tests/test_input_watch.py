"""Hold Esc to take control back; the user's own mouse stops a drawing.

Spec: .planning/specs/agent-presence.md. On 2026-09-25 a freehand scribble
ended up in a test sun: the user's mouse moved while `draw` held the real
button down. And there was no quick way to stop Primnox at all.

The rules are pure and tested here; the hook that feeds them is Windows'
low-level keyboard/mouse hook, which marks input a program sent (injected)
apart from input a person made.
"""
from __future__ import annotations

from primnox2.computer.input_watch import MAX_HOLD_S, EscHold, InputHold

ESC = 0x1B


def test_a_short_esc_press_is_just_an_esc():
    hold = EscHold(threshold_s=1.0)
    assert hold.feed(ESC, down=True, injected=False, at=0.0) is False
    assert hold.feed(ESC, down=False, injected=False, at=0.2) is False
    assert hold.feed(ESC, down=True, injected=False, at=5.0) is False


def test_holding_esc_for_a_second_takes_control_back_once():
    hold = EscHold(threshold_s=1.0)
    fired = [hold.feed(ESC, down=True, injected=False, at=t / 10) for t in range(0, 20)]
    assert fired.count(True) == 1 and fired.index(True) == 10


def test_esc_that_primnox_sent_itself_never_counts():
    hold = EscHold(threshold_s=1.0)
    fired = [hold.feed(ESC, down=True, injected=True, at=t / 10) for t in range(0, 30)]
    assert True not in fired


def test_other_keys_do_not_count_or_reset_nothing():
    hold = EscHold(threshold_s=1.0)
    hold.feed(ESC, down=True, injected=False, at=0.0)
    hold.feed(0x41, down=True, injected=False, at=0.5)          # typing an "a" meanwhile
    assert hold.feed(ESC, down=True, injected=False, at=1.1) is True


MOVE, LEFT_DOWN, LEFT_UP = 0x0200, 0x0201, 0x0202
SHIFT = 0x10


def test_a_hold_keeps_the_users_mouse_and_keys_but_not_primnoxs():
    held = InputHold(10, now=0.0)
    assert held.swallows_mouse(MOVE, injected=False, at=1.0)
    assert held.swallows_mouse(LEFT_DOWN, injected=False, at=1.1)
    assert held.swallows_key(0x41, down=True, injected=False, at=1.2)
    assert not held.swallows_mouse(MOVE, injected=True, at=1.3), "Primnox's own strokes are injected"
    assert not held.swallows_key(0x41, down=True, injected=True, at=1.4)


def test_a_release_whose_press_came_before_the_hold_still_gets_through():
    """Holding Shift when a drawing starts and letting go during it: a held
    back release would leave Shift down in the app after the drawing."""
    held = InputHold(10, now=0.0)
    assert not held.swallows_key(SHIFT, down=False, injected=False, at=1.0)
    assert not held.swallows_mouse(LEFT_UP, injected=False, at=1.0)
    assert held.swallows_key(SHIFT, down=True, injected=False, at=2.0)
    assert held.swallows_key(SHIFT, down=False, injected=False, at=2.1), "its press was held back"
    assert held.swallows_mouse(LEFT_DOWN, injected=False, at=2.2)
    assert held.swallows_mouse(LEFT_UP, injected=False, at=2.3)


def test_a_hold_ends_by_itself_and_never_lasts_past_the_cap():
    held = InputHold(5, now=100.0)
    assert held.swallows_mouse(MOVE, injected=False, at=104.9)
    assert not held.swallows_mouse(MOVE, injected=False, at=105.0)
    forever = InputHold(10_000, now=0.0)
    assert not forever.swallows_mouse(MOVE, injected=False, at=MAX_HOLD_S), "nobody is locked out"


def test_holding_esc_hands_input_back_at_once():
    held = InputHold(10, now=0.0)
    held.released = True
    assert not held.swallows_mouse(MOVE, injected=False, at=1.0)
    assert not held.swallows_key(0x41, down=True, injected=False, at=1.0)
