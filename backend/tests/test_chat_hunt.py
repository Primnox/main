"""Chat interface bug hunt, 2026-09-23 — the backend half. Each test states what
must hold and was written to fail against the code as it stood."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from primnox2 import app as app_module
from primnox2.app import app
from primnox2.chat import turns
from primnox2.kernel.events import bus


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _conversation(client) -> str:
    return client.post("/conversations", json={"title": "hunt"}).json()["id"]


def test_c19_a_stale_attachment_does_not_leave_a_turn_that_never_runs(client, monkeypatch):
    """The turn row was written before its attachments were linked. A file
    removed in the meantime (Library › Delete, or a chat switch clearing the
    composer's uploads) failed the link on a foreign key: the request 500'd
    AFTER the turn existed, and nothing ever enqueued it — a turn "Thinking…"
    for ever, beside the draft the UI handed back for a second try."""
    enqueued: list[str] = []
    monkeypatch.setattr(app_module.scheduler, "enqueue", lambda turn_id, *a, **k: enqueued.append(turn_id))
    cid = _conversation(client)
    before = len(turns.get_history(cid))
    resp = client.post(f"/conversations/{cid}/turns", json={"text": "see attached", "asset_ids": ["no-such-asset"]})
    assert resp.status_code in (400, 404, 409), resp.text
    after = turns.get_history(cid)
    assert len(after) == before, "a turn was created that nothing will run"


def test_c16_a_replay_that_hit_its_limit_asks_for_a_resync_instead_of_skipping(client, monkeypatch):
    """bus.replay stops at 5,000 events. After a reconnect with more than that
    to catch up on — a noisy sandbox run is one event per line — the handler
    still sent sync.complete with the true head, so the client jumped over
    everything past the 5,000th, turn.completed included."""
    cid = _conversation(client)
    full_page = [{"event_id": f"e{i}", "sequence": i + 1, "ts": 0, "scope": "conversation",
                  "conversation_id": cid, "turn_id": "t", "kind": "sandbox.stdout",
                  "payload": {"line": "x"}} for i in range(5000)]
    monkeypatch.setattr(bus, "replay", lambda *_a, **_k: full_page)
    monkeypatch.setattr(bus, "min_retained", lambda: 0)
    with client.websocket_connect("/ws", headers={"origin": "http://localhost:5273"}) as ws:
        ws.send_text(json.dumps({"type": "hello", "last_event_seen": 0, "conversations": [cid]}))
        kinds = []
        for _ in range(5001):
            msg = json.loads(ws.receive_text())
            kinds.append(msg["kind"])
            if msg["kind"] in ("sync.complete", "sync.required"):
                break
    assert kinds[-1] == "sync.required"


def test_c14b_a_retried_turn_says_which_turn_it_retries(client, monkeypatch):
    """Without it the screen cannot tell a failure that was already retried
    from one that wasn't, and keeps offering Retry on both."""
    monkeypatch.setattr(app_module.scheduler, "enqueue", lambda *a, **k: None)
    cid = _conversation(client)
    first = client.post(f"/conversations/{cid}/turns", json={"text": "hello"}).json()
    turns.set_status(first["turn_id"], "failed")
    seen: list[dict] = []
    unsubscribe = bus.subscribe(lambda e: seen.append(e))
    try:
        client.post(f"/turns/{first['turn_id']}/retry")
    finally:
        bus.unsubscribe(unsubscribe) if hasattr(bus, "unsubscribe") else None
    created = [e for e in seen if e["kind"] == "turn.created"]
    assert created and created[-1]["payload"].get("retry_of") == first["turn_id"]
    history = turns.get_history(cid)
    assert history[-1].get("retry_of") == first["turn_id"]
