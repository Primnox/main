"""Hold Esc to take control back; the user's own mouse stops a drawing.

Spec: .planning/specs/agent-presence.md. On 2026-09-25 a freehand scribble
ended up in a test sun: the user's mouse moved while `draw` held the real
button down. And there was no quick way to stop Primnox at all.

The rules are pure and tested here; the hook that feeds them is Windows'
low-level keyboard/mouse hook, which marks input a program sent (injected)
apart from input a person made.
"""
from __future__ import annotations

from primnox2.computer.input_watch import EscHold, MouseGuard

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


def test_the_users_mouse_trips_the_guard_but_primnoxs_does_not():
    guard = MouseGuard()
    guard.feed(injected=True)
    assert guard.tripped is False, "the driver's own strokes are injected"
    guard.feed(injected=False)
    assert guard.tripped is True
