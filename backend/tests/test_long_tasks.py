"""Long tasks: a budget that grows while the work moves, and Continue.

Launch-video gap 4b: one vague request ("I need this finished") produces the
whole chain. A turn stopped at 16 tool steps whatever it was doing, and what
it had done was lost to the next turn: history carries replies, not steps.
These run whole scripted turns through the scheduler.
"""
from __future__ import annotations

import pytest

from conftest import run_turn, wait_for_turn
from primnox2.agenda import reminders, tasks
from primnox2.chat import turns
from primnox2.kernel import checkpoints
from primnox2.kernel import scheduler as scheduler_module
from primnox2.models import gateway
from primnox2.settings import tunables
from primnox2.storage import db


@pytest.fixture(autouse=True)
def small_budget():
    """Base 4 steps, long ceiling 12, so a test runs a few model calls."""
    reminders.stop()
    tunables.set_many({"tools.max_steps": 4, "tools.max_steps_long": 12})
    tunables.invalidate()
    with db.tx() as c:
        c.execute("DELETE FROM tasks")
    yield
    tunables.reset("tools.max_steps")
    tunables.reset("tools.max_steps_long")
    with db.tx() as c:
        c.execute("DELETE FROM tasks")


def _add(i: int) -> str:
    return f'<tool name="task_add">\n{{"title": "Chapter {i} draft"}}\n</tool>'


def script(monkeypatch, replies):
    """Like conftest's `scripted`, but keeps what the model was sent."""
    seen: list[list[dict]] = []

    def fake_stream(messages, usage=None, scrub_map=None, on_thinking=None,
                    route=None, override_profile=None, on_wait=None):
        seen.append([dict(m) for m in messages])
        reply = replies[min(len(seen) - 1, len(replies) - 1)]
        if usage is not None:
            usage["model"] = "scripted"
        yield reply

    monkeypatch.setattr(gateway, "stream_completion", fake_stream)
    return seen


def _notices(turn_id: str) -> list[str]:
    rows = db.connect().execute(
        "SELECT payload FROM events WHERE turn_id=? AND kind='turn.notice'", (turn_id,)).fetchall()
    return [r["payload"] for r in rows]


def _final(conversation_id: str, turn_id: str) -> str:
    row = next(t for t in turns.get_history(conversation_id) if t["turn_id"] == turn_id)
    return (row.get("assistant_message") or {}).get("text") or ""


def test_a_task_still_making_progress_gets_more_steps(conversation, monkeypatch):
    script(monkeypatch, [_add(i) for i in range(1, 10)] + ["All nine chapters are on your list."])
    tid = run_turn(conversation, "Plan my thesis: one task per chapter, nine chapters.")
    assert wait_for_turn(tid) == "completed"
    assert len(tasks.query("all")) == 9                       # past the base budget of 4
    assert "All nine chapters" in _final(conversation, tid)
    assert not any("step_limit" in n for n in _notices(tid))
    assert checkpoints.get(tid) is None


def test_it_stops_at_the_ceiling_and_leaves_a_checkpoint(conversation, monkeypatch):
    script(monkeypatch, [_add(i) for i in range(1, 14)] + ["Here is what I have so far."])
    tid = run_turn(conversation, "Plan my thesis: one task per chapter, thirty chapters.")
    assert wait_for_turn(tid) == "completed"
    assert len(tasks.query("all")) == 12                      # the long ceiling, not 4 or 30
    saved = checkpoints.get(tid)
    assert saved["request"].startswith("Plan my thesis") and len(saved["steps"]) == 12
    assert saved["steps"][0].startswith("task_add (done)")
    assert any("Continue picks the task up" in n for n in _notices(tid))


def test_a_task_making_no_progress_stops_at_the_base_budget(conversation, monkeypatch):
    """Calls that fail are not progress: no more steps for them."""
    bad = '<tool name="task_complete">\n{"task_id": "task_missing_%d"}\n</tool>'
    script(monkeypatch, [bad % i for i in range(1, 6)] + ["I could not find those tasks."])
    tid = run_turn(conversation, "Finish the missing tasks.")
    assert wait_for_turn(tid) == "completed"
    assert len(checkpoints.get(tid)["steps"]) == 4


def test_continue_tells_the_model_what_was_done_and_adds_to_it(conversation, monkeypatch):
    script(monkeypatch, [_add(i) for i in range(1, 14)] + ["So far, so good."])
    first = run_turn(conversation, "Plan my thesis: thirty chapters.")
    assert wait_for_turn(first) == "completed"

    seen = script(monkeypatch, [_add(13), _add(14), "Chapters 13 and 14 added; the list is complete."])
    turn = turns.create_turn(conversation, "Continue")
    scheduler_module.enqueue(turn["turn_id"], "chat.reply",
                             {"conversation_id": conversation, "text": "Continue", "continue_from": first})
    assert wait_for_turn(turn["turn_id"]) == "completed"
    told = seen[0][-1]["content"]
    assert "Continuing a task that stopped at its step limit" in told
    assert "Plan my thesis: thirty chapters." in told and "12. task_add (done)" in told
    assert "do not redo them" in told and told.rstrip().endswith("Continue")
    assert len(tasks.query("all")) == 14


def test_continue_only_resumes_a_checkpoint_of_the_same_conversation(conversation, monkeypatch):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    client = TestClient(app)
    script(monkeypatch, [_add(i) for i in range(1, 14)] + ["So far."])
    first = run_turn(conversation, "Plan my thesis.")
    assert wait_for_turn(first) == "completed"
    other = turns.create_conversation("Elsewhere")["id"]
    seen = script(monkeypatch, ["Continue with what?"])
    turn = client.post(f"/conversations/{other}/turns", json={"text": "Continue", "continue_from": first}).json()
    assert wait_for_turn(turn["turn_id"]) == "completed"
    assert "Continuing a task" not in seen[0][-1]["content"]


def test_progress_is_new_calls_that_worked():
    assert checkpoints.still_progressing([True, True, False, True])
    assert not checkpoints.still_progressing([False, False, True, False, False, False])
    assert not checkpoints.still_progressing([True])          # too little to judge
