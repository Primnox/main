"""Margin notes: kept with their reply, never read by the model, gone with the chat."""
from __future__ import annotations

import time
import uuid

import pytest
from fastapi.testclient import TestClient

from primnox2.chat import margin, turns
from primnox2.storage import db

_seq = iter(range(1, 10_000))
PLACE = {"at": 4, "size": 9, "of": 40}


def _turn(cid: str, words: str = "Take the overnight train, it is cheaper.") -> str:
    tid, now, conn = f"turn_{uuid.uuid4().hex}", int(time.time() * 1000), db.connect()
    conn.execute("INSERT INTO turns (id, conversation_id, seq_in_conversation, status, created_at, completed_at)"
                 " VALUES (?, ?, ?, 'completed', ?, ?)", (tid, cid, next(_seq), now, now))
    for role, text in (("user", "How do we get there?"), ("assistant", words)):
        conn.execute("INSERT INTO messages (id, turn_id, role, text, created_at) VALUES (?, ?, ?, ?, ?)",
                     (f"msg_{uuid.uuid4().hex}", tid, role, text, now))
    conn.commit()
    return tid


@pytest.fixture
def cid():
    return turns.create_conversation()["id"]


@pytest.fixture
def client():
    from primnox2.app import app
    return TestClient(app)


def test_a_note_is_written_changed_and_deleted(client, cid):
    tid = _turn(cid)
    note = client.post(f"/turns/{tid}/margin-notes", json={**PLACE, "text": "  ask Bob  "}).json()
    assert (note["text"], note["turn_id"], note["at"], note["size"], note["of"]) == ("ask Bob", tid, 4, 9, 40)
    assert client.patch(f"/margin-notes/{note['id']}", json={"text": "ask Ada"}).json()["text"] == "ask Ada"
    assert [n["text"] for n in client.get(f"/conversations/{cid}/margin-notes").json()["notes"]] == ["ask Ada"]
    assert client.delete(f"/margin-notes/{note['id']}").json()["deleted"] is True
    assert client.get(f"/conversations/{cid}/margin-notes").json() == {"notes": []}


def test_they_come_in_reading_order(cid):
    first, second = _turn(cid), _turn(cid)
    margin.add(second, {**PLACE, "text": "c"})
    margin.add(first, {"at": 20, "size": 2, "of": 40, "text": "b"})
    margin.add(first, {**PLACE, "text": "a"})
    assert [n["text"] for n in margin.for_conversation(cid)] == ["a", "b", "c"]


@pytest.mark.parametrize("body, says", [
    ({**PLACE, "text": "   "}, "Write something"),
    ({**PLACE, "text": 7}, "Write something"),
    ({**PLACE, "text": "x" * (margin.TEXT_MAX + 1)}, "at most"),
    ({"at": 39, "size": 2, "of": 40, "text": "x"}, "Select the words"),
    ({"at": -1, "size": 2, "of": 40, "text": "x"}, "Select the words"),
    ({"at": True, "size": 2, "of": 40, "text": "x"}, "Select the words"),
    ({"text": "x"}, "Select the words"),
])
def test_what_cannot_be_a_note_is_refused_in_words(client, cid, body, says):
    r = client.post(f"/turns/{_turn(cid)}/margin-notes", json=body)
    assert r.status_code == 400 and says in r.json()["detail"]


def test_a_reply_or_note_that_is_gone_says_so_without_its_id(client):
    for r in (client.post("/turns/turn_nope/margin-notes", json={**PLACE, "text": "x"}),
              client.patch("/margin-notes/mnote_nope", json={"text": "x"}), client.delete("/margin-notes/mnote_nope")):
        assert r.status_code == 404 and "nope" not in r.json()["detail"]


def test_an_incognito_chat_keeps_none(client):
    cid = turns.create_conversation(incognito=True)["id"]
    tid = turns.create_turn(cid, "hello")["turn_id"]
    assert client.post(f"/turns/{tid}/margin-notes", json={**PLACE, "text": "secret"}).status_code == 404
    assert db.connect().execute("SELECT COUNT(*) FROM margin_notes WHERE text = 'secret'").fetchone()[0] == 0


def test_the_model_never_reads_one(cid):
    from primnox2.context import service as context
    margin.add(_turn(cid), {**PLACE, "text": "zanzibar-margin-secret"})
    now = _turn(cid)
    bundle = context.build(cid, "And back?", turn_id=now)
    assert "overnight train" in str(bundle.messages), "the reply itself is in the context"
    assert "zanzibar-margin-secret" not in str(bundle.messages)


def test_a_chat_carried_on_takes_its_notes_and_a_deleted_one_loses_them(cid):
    tid = _turn(cid)
    margin.add(tid, {**PLACE, "text": "mine"})
    other = turns.branch_before(tid, including=True)
    (copied,) = margin.for_conversation(other)
    assert copied["text"] == "mine" and copied["turn_id"] != tid
    turns.delete_conversation(cid)
    assert margin.for_conversation(cid) == []
    assert [n["text"] for n in margin.for_conversation(other)] == ["mine"]
