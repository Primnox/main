"""Background tasks: a long job handed off with "/task …", left to run.

A turn already runs in the backend whatever the screen is doing; what made a
long job fail was its budget and its manners, not where it ran. A background
task is a turn with:

  - a bigger step budget and a time limit (tools.background_max_steps,
    tools.background_minutes), and its progress said as it goes;
  - no desktop control: driving the real mouse and keyboard needs the person
    at the computer, so those tools refuse inside a task (from the red-team
    cases: a session started while present must not carry on unattended);
  - the same permission rules as any turn: a call that asks, waits, and the
    task says what it is waiting for (nothing is ever auto-approved);
  - a desktop notification when it needs the person and when it ends
    (frontend), and Stop, as for any reply.

The marker is the text itself ("/task research laptops under 60k"), so a
retry, a regeneration or an edit of a task is a task again with no flag to
carry, and the chat shows plainly which messages were handed off.
"""
from __future__ import annotations

import re

PREFIX = re.compile(r"^\s*/(?:task|background|bg)\b[:\s]*", re.I)


def split(text: str) -> tuple[bool, str]:
    """(is a background task, the text the model should see)."""
    m = PREFIX.match(text or "")
    if not m:
        return False, text
    rest = text[m.end():].strip()
    return (True, rest) if rest else (False, text)


def max_steps() -> int:
    from ..settings import tunables
    return int(tunables.get("tools.background_max_steps"))


def time_limit_s() -> float:
    from ..settings import tunables
    return float(tunables.get("tools.background_minutes")) * 60.0
