"""Each turn says how much of the model's window its context took, and how
many older turns were left out to fit.

Before this, context.build dropped the oldest turns of a long session in
silence: the model forgot the start of the work and nothing on screen said
so. The Code view reads this event for its context meter.
"""
from __future__ import annotations

from conftest import run_turn, wait_for_turn

from primnox2.context import service as context
from primnox2.kernel.events import bus


def _used(conversation, turn_id, seen):
    return [e["payload"] for e in seen if e["turn_id"] == turn_id]


def test_a_turn_reports_its_context_size(scripted, conversation, monkeypatch):
    # A window of its own: the echo provider's 8k is smaller than today's
    # system prompt with every tool described, and the test passed only when an
    # earlier test happened to leave a bigger one set.
    monkeypatch.setattr(context, "budget_for_model", lambda *_a, **_k: 100_000)
    seen: list[dict] = []
    sid = bus.subscribe(lambda e: seen.append(e) if e.get("kind") == "context.used" else None)
    try:
        scripted("Hello!")
        turn_id = run_turn(conversation, "hi")
        assert wait_for_turn(turn_id) == "completed"
    finally:
        bus.unsubscribe(sid)
    [used] = _used(conversation, turn_id, seen)
    assert 0 < used["tokens"] <= used["budget"]
    assert used["dropped_turns"] == 0


def test_older_turns_left_out_are_counted(scripted, conversation, monkeypatch):
    for i in range(4):
        scripted(f"reply {i} " + "word " * 600)
        assert wait_for_turn(run_turn(conversation, f"question {i} " + "word " * 600)) == "completed"
    monkeypatch.setattr(context, "budget_for_model", lambda *_a, **_k: 3_000)
    seen: list[dict] = []
    sid = bus.subscribe(lambda e: seen.append(e) if e.get("kind") == "context.used" else None)
    try:
        scripted("ok")
        turn_id = run_turn(conversation, "and now?")
        assert wait_for_turn(turn_id) == "completed"
    finally:
        bus.unsubscribe(sid)
    [used] = _used(conversation, turn_id, seen)
    assert used["dropped_turns"] >= 1
    assert used["budget"] == 3_000
