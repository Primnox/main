"""What a chat put into memory, said beside the reply it came from (GET /conversations/{id}/remembered)."""
from __future__ import annotations

import time
import uuid

from fastapi.testclient import TestClient

from primnox2.chat import turns
from primnox2.memory import service as memory
from primnox2.storage import db


def _turn(cid: str) -> str:
    tid, now, conn = f"turn_{uuid.uuid4().hex}", int(time.time() * 1000), db.connect()
    conn.execute("INSERT INTO turns (id, conversation_id, seq_in_conversation, status, created_at, completed_at)"
                 " VALUES (?, ?, 1, 'completed', ?, ?)", (tid, cid, now, now))
    conn.commit()
    return tid


def test_only_what_is_still_there_and_only_from_that_chat():
    from primnox2.app import app
    client = TestClient(app)
    cid, other = turns.create_conversation()["id"], turns.create_conversation()["id"]
    tid = _turn(cid)
    words = f"Keeps bees called {uuid.uuid4().hex[:8]}"
    kept = memory.remember(words, conversation_id=cid, turn_id=tid)
    memory.remember(f"Plays the cello {uuid.uuid4().hex[:8]}", conversation_id=other, turn_id=_turn(other))
    read = lambda: client.get(f"/conversations/{cid}/remembered").json()["remembered"]   # noqa: E731
    assert read() == [{"id": kept["id"], "text": words, "turn_id": tid}]
    client.delete(f"/memories/{kept['id']}")
    assert read() == []
