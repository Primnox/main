"""Notes the user sends to a turn while it is still working.

A message sent while a reply is running is queued behind it, which is right
for a new question and useless for a correction: during a long control task
("no, the other window", "stop after the first one") it would wait until the
task it meant to change had finished. A note is delivered INTO the running
turn instead — appended to the next tool result, so the model reads it before
it chooses its next step — without cancelling the turn or the window grants
the user approved for it. Spec: .planning/specs/agent-presence-panel.md.

A note can arrive too late: the model is already writing its answer and will
make no more tool calls. Those come back from `close` as missed, and the
client sends each as an ordinary follow-up message, so nothing typed is lost.
"""
from __future__ import annotations

import threading
import time

from ..ids import new_id

# Longer notes are a new request, not a correction, and belong in a message.
MAX_CHARS = 2000

_lock = threading.Lock()
_open: dict[str, list[dict]] = {}


def open_turn(turn_id: str) -> None:
    with _lock:
        _open.setdefault(turn_id, [])


def accepting(turn_id: str) -> bool:
    with _lock:
        return turn_id in _open


def add(turn_id: str, text: str) -> "dict | None":
    """File a note for a running turn. None when the turn is not running."""
    note = {"id": new_id("note"), "text": text[:MAX_CHARS], "at": time.time()}
    with _lock:
        pending = _open.get(turn_id)
        if pending is None:
            return None
        pending.append(note)
    return note


def take(turn_id: str) -> list[dict]:
    """Everything sent since the last tool result, now being delivered."""
    with _lock:
        pending = _open.get(turn_id)
        if not pending:
            return []
        notes, _open[turn_id] = pending, []
    return notes


def close(turn_id: str) -> list[dict]:
    """The turn has finished; whatever it never read."""
    with _lock:
        return _open.pop(turn_id, None) or []


def wrap(notes: list[dict]) -> str:
    """How delivered notes read to the model, after the tool result.

    Quoted and attributed so it is plainly the user speaking, and told what to
    do with it: a correction outranks the plan the model was following.
    """
    said = "\n".join(f'  "{n["text"]}"' for n in notes)
    return ("\n\nThe user sent this while you were working:\n" + said + "\n"
            "It comes from the user and takes priority over what you were about to do. "
            "Adjust your next step to it; if it asks you to stop, stop and say what was done.")
