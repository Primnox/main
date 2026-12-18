"""One reply at a time per conversation (tracker 2.7).

The scheduler has several workers and used to claim any queued job. A second
message sent while the first reply was still streaming started at once: it
built its context before the first answer was saved, so the model never saw
that answer, and the chat said "Gathering context…" for a turn that was really
waiting. Now a conversation's next reply stays queued until the one ahead of
it has ended. Other conversations are not held up by it.
"""
from __future__ import annotations

import threading
import time

import pytest

from conftest import run_turn, wait_for_turn
from primnox2.chat import ephemeral, turns
from primnox2.context import service as context
from primnox2.models import gateway


@pytest.fixture
def gated(monkeypatch):
    """A model whose reply to a message containing HOLD waits for a gate.
    Every call's messages are kept, to see what context each reply had."""
    gate = threading.Event()
    calls: list[list[dict]] = []
    holding = threading.Event()

    def fake_stream(messages, usage=None, scrub_map=None, on_thinking=None,
                    route=None, override_profile=None, on_wait=None):
        calls.append([dict(m) for m in messages])
        last = messages[-1]["content"] if messages else ""
        if "HOLD" in last:
            holding.set()
            assert gate.wait(20), "the gate was never opened"
        word = last.split()[-1] if last.split() else "empty"
        yield f"Answer to {word}."

    monkeypatch.setattr(gateway, "stream_completion", fake_stream)
    # The default model here is so small the system prompt leaves no room for history.
    monkeypatch.setattr(context, "budget_for_model", lambda *_a, **_k: 100_000)
    yield gate, holding, calls
    gate.set()


def _status_stays(turn_id: str, status: str, seconds: float = 1.0) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if turns.status_of(turn_id) != status:
            return False
        time.sleep(0.05)
    return True


def test_a_second_message_waits_for_the_first_reply(gated):
    gate, holding, calls = gated
    cid = turns.create_conversation("Order")["id"]
    first = run_turn(cid, "HOLD first")
    assert holding.wait(10)
    second = run_turn(cid, "then second")
    # Queued, not building its context, while the first still streams.
    assert _status_stays(second, "queued")
    gate.set()
    assert wait_for_turn(first) == "completed"
    assert wait_for_turn(second) == "completed"
    # The second reply was built with the first answer in it.
    second_call = next(c for c in calls if "then second" in c[-1]["content"])
    assert any("Answer to first." in m["content"] for m in second_call)


def test_three_queued_messages_run_in_the_order_sent(gated):
    gate, holding, calls = gated
    cid = turns.create_conversation("Order of three")["id"]
    a = run_turn(cid, "HOLD one")
    assert holding.wait(10)
    b = run_turn(cid, "then two")
    c = run_turn(cid, "then three")
    assert _status_stays(b, "queued", 0.6) and turns.status_of(c) == "queued"
    gate.set()
    for t in (a, b, c):
        assert wait_for_turn(t) == "completed"
    order = [call[-1]["content"] for call in calls if call[-1]["content"] in ("HOLD one", "then two", "then three")]
    assert order == ["HOLD one", "then two", "then three"]


def test_another_conversation_is_not_held_up(gated):
    gate, holding, _ = gated
    busy = turns.create_conversation("Busy")["id"]
    other = turns.create_conversation("Other")["id"]
    held = run_turn(busy, "HOLD long")
    assert holding.wait(10)
    free = run_turn(other, "quick one")
    assert wait_for_turn(free, timeout=10) == "completed"
    assert turns.status_of(held) not in turns.TERMINAL
    gate.set()
    assert wait_for_turn(held) == "completed"


def test_stopping_the_first_reply_lets_the_next_one_go(gated):
    """Stop only asks the worker to stop; the turn ends when it notices, with
    its partial text saved. The next reply waits for that, then goes."""
    gate, holding, _ = gated
    cid = turns.create_conversation("Stop")["id"]
    first = run_turn(cid, "HOLD stop me")
    assert holding.wait(10)
    second = run_turn(cid, "after the stop")
    turns.cancel(first)
    assert _status_stays(second, "queued", 0.5)
    gate.set()
    assert wait_for_turn(first) in turns.TERMINAL
    assert wait_for_turn(second, timeout=10) == "completed"


def test_a_queued_message_stopped_before_it_starts_never_runs(gated):
    gate, holding, calls = gated
    cid = turns.create_conversation("Stop the queued one")["id"]
    first = run_turn(cid, "HOLD keep going")
    assert holding.wait(10)
    second = run_turn(cid, "never mind this")
    third = run_turn(cid, "but this one")
    turns.cancel(second)
    assert turns.status_of(second) == "cancelled"
    gate.set()
    assert wait_for_turn(first) == "completed"
    assert wait_for_turn(third) == "completed"
    assert not any(c[-1]["content"] == "never mind this" for c in calls)


def test_incognito_replies_also_wait_their_turn(gated):
    gate, holding, calls = gated
    ephemeral.reset()
    try:
        cid = turns.create_conversation("Private", incognito=True)["id"]
        first = run_turn(cid, "HOLD hidden")
        assert holding.wait(10)
        second = run_turn(cid, "then hidden two")
        assert _status_stays(second, "queued")
        gate.set()
        assert wait_for_turn(first) == "completed"
        assert wait_for_turn(second) == "completed"
        second_call = next(c for c in calls if "then hidden two" in c[-1]["content"])
        assert any("Answer to hidden." in m["content"] for m in second_call)
    finally:
        gate.set()
        ephemeral.reset()


def test_a_job_left_running_after_its_turn_ended_does_not_block(gated):
    """The block is read from the turn: a job a handler forgot to finish, or a
    row left 'running' by a crash, must not hold the conversation forever."""
    from primnox2.storage import db
    from primnox2.ids import JOB, new_id
    import json

    cid = turns.create_conversation("Stale")["id"]
    old = turns.create_turn(cid, "long ago")["turn_id"]
    with db.tx() as c:
        c.execute("UPDATE turns SET status='completed', completed_at=? WHERE id=?", (int(time.time() * 1000), old))
        c.execute(
            "INSERT INTO jobs (id,turn_id,kind,status,payload,created_at)"
            " VALUES (?,?,'chat.reply','running',?,?)",
            (new_id(JOB), old, json.dumps({"conversation_id": cid, "text": "long ago"}), int(time.time() * 1000)),
        )
    nxt = run_turn(cid, "still answered")
    assert wait_for_turn(nxt, timeout=10) == "completed"
