"""An incognito chat that does everything at once, and the whole database before and after it: the same, row by row.

Each part that keeps something had its own test. What nobody had looked at is all of them together, through the routes the
app uses: a wish never to hear of somebody, a new name, a way of answering, an answer on a card, an error, a retry, an
edit, a summary (2026-12-24)."""
from __future__ import annotations

import logging
import threading
import time

import pytest
from conftest import wait_for_turn, wait_until
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.chat import ephemeral, turns
from primnox2.context import compaction
from primnox2.memory import lately, service as memory
from primnox2.storage import db

SECRET = "zanzibar"          # in everything that is said, so that it is found wherever it was put


def everything() -> "dict[str, list]":
    conn = db.connect()
    names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
    return {n: sorted(repr(tuple(r)) for r in conn.execute(f'SELECT * FROM "{n}"')) for n in names}


@pytest.fixture
def client():
    return TestClient(app)


def test_nothing_of_it_is_left(client, scripted, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    memory.remember("Father Ramesh lives in Pune.")
    memory.remember("Name is Arjun.")
    scripted(f'Fine, {SECRET}.', f'<tool name="ask_user">\n{{"question": "Which {SECRET}?", "options": ["One", "Two"]}}\n</tool>', f"Then two, {SECRET}.",
             f'<tool name="remember">\n{{"text": "Likes {SECRET}."}}\n</tool>', "I can't save that here.", f"Shorter, {SECRET}.")
    monkeypatch.setattr(compaction, "due", lambda *a, **k: True)
    before, there_already = everything(), set(threading.enumerate())            # another test's may still be idle
    cid = client.post("/conversations", json={"incognito": True}).json()
    cid = cid.get("id") or cid["conversation_id"]
    say = lambda text: client.post(f"/conversations/{cid}/turns", json={"text": text}).json()["turn_id"]        # noqa: E731
    wait_for_turn(say(f"never mention my dad again. {SECRET}. don't save this. from now on keep it short"))
    asks = say(f"help me choose, {SECRET}")
    from primnox2.tools.permissions import broker
    wait_until(lambda: broker.pending_for_turn(asks), what="the question")
    client.post(f"/permissions/{broker.pending_for_turn(asks)['id']}", json={"choice": "__text__", "text": f"the second {SECRET}"})
    wait_for_turn(asks)
    assert "the second" in str(ephemeral.turn(asks)["said"]), "it is known while the chat is there"
    wait_for_turn(say(f"i'm aria now, not arjun. my girlfriend and i broke up yesterday, {SECRET}"))
    wait_for_turn(client.post(f"/turns/{asks}/retry", json={"adjust": "shorter"}).json()["turn_id"])
    wait_for_turn(client.post(f"/turns/{asks}/retry", json={"text": f"never mention my sister, {SECRET}"}).json()["turn_id"])
    client.get(f"/conversations/{cid}/history")
    lately.read(cid, call=lambda *a, **k: pytest.fail("an incognito chat was read"))
    wait_until(lambda: not [t for t in threading.enumerate() if t.name in ("primnox2-compact", "primnox2-lately") and t not in there_already], what="what goes on after a reply")
    time.sleep(0.3)
    after = everything()
    for table in after:
        new = [r for r in after[table] if r not in before.get(table, [])]
        assert not [r for r in new if SECRET in r.lower() or cid in r], f"left in {table}: {new[:2]}"
    assert SECRET not in caplog.text.lower(), "the log is a file on the disk"
    changed = {t for t in after if after[t] != before.get(t)}
    assert changed <= {"event_seq", "settings"}, f"rows changed in {changed}"
    client.delete(f"/conversations/{cid}")
    assert not ephemeral.is_incognito(cid) and not [t for t in ephemeral._turns.values() if t["conversation_id"] == cid]
    assert "Ramesh" in memory.render_for_prompt(said="hey"), "and what is known elsewhere is as it was"


def test_a_chat_with_memory_off_keeps_its_messages_and_nothing_else(client, scripted):
    scripted("Fine.")
    memory.remember("Father Ramesh lives in Pune.")
    cid = turns.create_conversation("Off")["id"]
    turns.set_memory_off(cid, True)
    kept = ("memories", "memory_kept_out", "memory_lately", "memory_likes", "memory_folders", "memory_actions")
    before = {t: rows for t, rows in everything().items() if t in kept}
    wait_for_turn(client.post(f"/conversations/{cid}/turns", json={"text": "never mention my dad again. from now on keep it short. riya and i broke up"}).json()["turn_id"])
    lately.read(cid, call=lambda *a, **k: pytest.fail("a chat with memory off was read"))
    assert {t: rows for t, rows in everything().items() if t in kept} == before
