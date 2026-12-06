"""Thumbs up or down on a reply (tracker 1.10): kept locally, shown per model."""
from __future__ import annotations

import json
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from primnox2.chat import feedback, turns, usage
from primnox2.storage import db

_seq = iter(range(1, 10_000))


def _turn(cid: str, status: str = "completed", model: str = "m-test") -> str:
    tid = f"turn_{uuid.uuid4().hex}"
    now = int(time.time() * 1000)
    conn = db.connect()
    conn.execute(
        "INSERT INTO turns (id, conversation_id, seq_in_conversation, status, created_at, completed_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (tid, cid, next(_seq), status, now, now if status in ("completed", "failed", "cancelled") else None),
    )
    conn.execute(
        "INSERT INTO messages (id, turn_id, role, text, usage, created_at) VALUES (?, ?, 'assistant', 'hi', ?, ?)",
        (f"msg_{uuid.uuid4().hex}", tid, json.dumps({"model": model, "input_tokens": 10, "output_tokens": 5}), now),
    )
    conn.commit()
    return tid


@pytest.fixture
def cid():
    return turns.create_conversation()["id"]


def test_a_rating_is_stored_changed_and_cleared(cid):
    t = _turn(cid)
    assert feedback.set_feedback(t, 1) == {"rating": 1, "reason": None}
    assert feedback.set_feedback(t, -1, "too_long") == {"rating": -1, "reason": "too_long"}
    assert feedback.for_conversation(cid) == {t: {"rating": -1, "reason": "too_long"}}
    assert feedback.set_feedback(t, None) is None
    assert feedback.for_conversation(cid) == {}


def test_a_reason_goes_with_a_thumbs_down_only_and_is_bounded(cid):
    t = _turn(cid)
    assert feedback.set_feedback(t, 1, "wrong")["reason"] is None
    long = "x" * 1000
    assert len(feedback.set_feedback(t, -1, long)["reason"]) == feedback.REASON_MAX
    assert feedback.set_feedback(t, -1, "   ")["reason"] is None


def test_unknown_unfinished_and_nonsense_are_refused(cid):
    with pytest.raises(feedback.FeedbackError, match="no saved reply"):
        feedback.set_feedback("turn_nope", 1)
    running = _turn(cid, status="streaming")
    with pytest.raises(feedback.FeedbackError, match="finished"):
        feedback.set_feedback(running, 1)
    failed = _turn(cid, status="failed")
    with pytest.raises(feedback.FeedbackError, match="finished"):
        feedback.set_feedback(failed, -1)
    with pytest.raises(feedback.FeedbackError, match="1 or -1"):
        feedback.set_feedback(_turn(cid), 5)


def test_deleting_the_conversation_takes_its_ratings(cid):
    t = _turn(cid)
    feedback.set_feedback(t, 1)
    conn = db.connect()
    conn.execute("DELETE FROM conversations WHERE id = ?", (cid,))
    conn.commit()
    n = db.connect().execute("SELECT COUNT(*) n FROM turn_feedback WHERE turn_id = ?", (t,)).fetchone()["n"]
    assert n == 0


def test_usage_shows_each_models_thumbs(cid):
    model = f"m-{uuid.uuid4().hex[:6]}"
    a, b, c = _turn(cid, model=model), _turn(cid, model=model), _turn(cid, model=model)
    feedback.set_feedback(a, 1)
    feedback.set_feedback(b, -1)
    row = next(m for m in usage.summary()["models"] if m["model"] == model)
    assert (row["liked"], row["disliked"], row["replies"]) == (1, 1, 3)


def test_the_routes(cid):
    from primnox2.app import app
    t = _turn(cid)
    with TestClient(app) as client:
        r = client.put(f"/turns/{t}/feedback", json={"rating": -1, "reason": "wrong"})
        assert r.status_code == 200 and r.json() == {"feedback": {"rating": -1, "reason": "wrong"}}
        assert client.get(f"/conversations/{cid}/feedback").json() == {"feedback": {t: {"rating": -1, "reason": "wrong"}}}
        assert client.put(f"/turns/{t}/feedback", json={"rating": None}).json() == {"feedback": None}
        assert client.put(f"/turns/{t}/feedback", json={"rating": "up"}).status_code == 400
        assert client.put("/turns/turn_missing/feedback", json={"rating": 1}).status_code == 400
