"""Long tasks: a step budget that grows while the work is moving, and a place
to pick up from when it runs out (launch-video gap 4b).

One vague request ("I need this finished") can take more tool steps than the
16 a turn starts with. Stopping there was right for a model going round in
circles and wrong for one working through a plan. So:

  A turn that is still making progress at its budget is given EXTEND_BY more
  steps, up to the long-task ceiling (tunable `tools.max_steps_long`).
  Progress is new calls that worked: of the last PROGRESS_WINDOW steps, at
  least half. A model repeating itself is stopped sooner than this anyway
  (the scheduler's repeat check); one whose calls keep failing is not
  "working", and gets no more.

  A turn that stops at its budget leaves a checkpoint: the request and one
  line per step it ran. "Continue" sends a new turn that names it, and the
  model is told what was already done, because a conversation's history
  carries each question and final reply but not the tool steps between.
"""
from __future__ import annotations

import json
import time

from ..storage import db

EXTEND_BY = 8
PROGRESS_WINDOW = 6
MAX_STEP_LINES = 40


def still_progressing(log: "list[bool]") -> bool:
    """`log` has one entry per step that ran: True for a new call that worked."""
    recent = log[-PROGRESS_WINDOW:]
    return len(recent) >= 2 and sum(recent) * 2 >= len(recent)


def step_line(name: str, result: dict) -> str:
    status = result.get("status", "success")
    summary = " ".join(str(result.get("summary") or "").split())[:160]
    return f"{name} ({'done' if status == 'success' else status}){': ' + summary if summary else ''}"


def save(turn_id: str, conversation_id: str, request: str, steps: "list[str]") -> None:
    with db.tx() as c:
        c.execute("INSERT OR REPLACE INTO turn_checkpoints (turn_id, conversation_id, request, steps,"
                  " created_at) VALUES (?,?,?,?,?)",
                  (turn_id, conversation_id, request, json.dumps(steps[-MAX_STEP_LINES:]),
                   int(time.time() * 1000)))


def get(turn_id: str) -> "dict | None":
    row = db.connect().execute("SELECT * FROM turn_checkpoints WHERE turn_id=?", (turn_id,)).fetchone()
    if row is None:
        return None
    return {**dict(row), "steps": json.loads(row["steps"] or "[]")}


def continuation_note(checkpoint: dict) -> str:
    """What the model is told when "Continue" picks a task up."""
    steps = checkpoint["steps"]
    lines = "\n".join(f"{i}. {line}" for i, line in enumerate(steps, 1))
    return (f"[Continuing a task that stopped at its step limit before it was finished. "
            f"The request was:\n{checkpoint['request']}\n\n"
            f"Steps already done ({len(steps)}; do not redo them):\n{lines}\n\n"
            "Carry on from where it stopped. When the whole task is finished, say what was done "
            "overall.]")
