"""When a person reaches for their own mouse, Primnox lets go.

The launch video's line (gap 1): "The user reaches for the mouse. Primnox
immediately releases control." Until this, only holding Esc or the Take back
control button ended a session.

What counts, outside a hold (input_watch.InputHold, the seconds Primnox itself
is drawing, when the user asked for their input to be held instead):

  A click or a turn of the wheel, which nobody does by accident.

  Movement, but only a real one: MOVE_PX of travel within WINDOW_S. A desk
  knocked or a mouse settling after being let go moves a few pixels, and
  ending a session for that would make control useless on a wobbly desk.

  Not the keyboard. A person typing to Primnox while it works ("also do the
  March sheet") is the normal case, and a key cannot say which window it is
  for without a look the hook cannot afford.

  Not input over Primnox's own windows: scrolling the chat to watch the work,
  or reaching for Stop, is not taking the desktop back. input_watch checks that
  only when this says a takeover happened, so the hook stays cheap.

Input Primnox sent itself is marked injected by Windows and never counts. This
module is the decision alone, with no Windows calls, so it is tested anywhere.
"""
from __future__ import annotations

import math
import os
from collections import deque

WM_MOUSEMOVE = 0x0200
WM_MOUSEWHEEL, WM_MOUSEHWHEEL = 0x020A, 0x020E
BUTTON_DOWNS = frozenset({0x0201, 0x0204, 0x0207, 0x020B})

MOVE_PX = 150
WINDOW_S = 0.5

REASON = "the user took the mouse back"


def enabled() -> bool:
    """Settings › "computer.let_go_on_mouse"; on unless turned off. Read on
    every session, so a change applies to the next window handed over."""
    return (os.getenv("PRIMNOX2_LET_GO_ON_MOUSE") or "on").strip().lower() != "off"


class Takeover:
    """Fires once when the user's own mouse says they want the computer back."""

    def __init__(self, move_px: float = MOVE_PX, window_s: float = WINDOW_S) -> None:
        self.move_px, self.window_s = move_px, window_s
        self._trail: "deque[tuple[float, int, int]]" = deque()
        self.fired = False

    def reset(self) -> None:
        """Forget the trail: a hold began, or control was handed over again."""
        self._trail.clear()
        self.fired = False

    def feed(self, message: int, x: int, y: int, *, injected: bool, at: float) -> bool:
        if injected or self.fired:
            return False
        if message in BUTTON_DOWNS or message in (WM_MOUSEWHEEL, WM_MOUSEHWHEEL):
            self.fired = True
            return True
        if message != WM_MOUSEMOVE:
            return False
        self._trail.append((at, x, y))
        while self._trail and at - self._trail[0][0] > self.window_s:
            self._trail.popleft()
        points = list(self._trail)
        travelled = sum(math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(points, points[1:]))
        if travelled >= self.move_px:
            self.fired = True
            return True
        return False
