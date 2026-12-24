"""When the messages of a chat were written, for one that is picked up again later.

The model was told today's date and nothing of the messages'. "My rent is due in 10 days", and a week later in the same
chat "how many days until my rent is due?": "10 days. I also moved the calendar entry: it had been put on 3 Jan, which
was wrong." It was right, and so was the interview that was "tomorrow" three days ago (both 2026-12-24).

A chat written in one sitting has no marks, so nothing changes for it. Otherwise the first message of each sitting says
when it was sent; "tomorrow" and "tonight" in it, and in the replies to it, count from there. A mark never changes once
a later sitting has begun, so what a supplier or a local model has read of the chat already stays read.
"""
from __future__ import annotations

from datetime import datetime

GAP_MS = 2 * 3_600_000          # "in an hour" is over by then


def _at(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000)


def nice(ms: int) -> str:
    at = _at(ms)
    return f"{at:%a} {at.day} {at:%B %Y}"


def mark(ms: int) -> str:
    return f"[Sent on {nice(ms)}, {_at(ms):%H:%M}]"


def sittings(times: "list[int]") -> "list[int]":
    """Which of these (oldest first) begin a sitting: the first, one that comes two hours after the last, and one of
    another day, since "tomorrow" said at five to midnight is today ten minutes later."""
    return [i for i, ms in enumerate(times) if not i or ms - times[i - 1] >= GAP_MS or _at(ms).date() != _at(times[i - 1]).date()]


def span(first: int, last: int) -> str:
    """ "from Mon 21 December to Wed 23 December 2026", or the one day it was. "Mon 21" alone is no date to the Privacy
    Mirror (_is_a_date_of_these_years), and was hidden."""
    a, b = _at(first), _at(last)
    if a.date() == b.date():
        return f"on {nice(last)}"
    return f"from {a:%a} {a.day} {a:%B}{'' if a.year == b.year else f' {a.year}'} to {nice(last)}"
