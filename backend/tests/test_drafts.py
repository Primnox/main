"""Unsent text survives a restart, in the encrypted database (tracker 3.8)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from primnox2.chat import drafts, ephemeral, turns
from primnox2.storage import db


def _cid() -> str:
    return turns.create_conversation()["id"]


def test_a_draft_is_kept_replaced_and_cleared():
    cid = _cid()
    assert drafts.save(cid, "half a thought")
    assert drafts.all_drafts()[cid] == "half a thought"
    assert drafts.save(cid, "the whole thought")
    assert drafts.all_drafts()[cid] == "the whole thought"
    assert drafts.save(cid, "   ")             # emptied: removed, not stored blank
    assert cid not in drafts.all_drafts()


def test_incognito_keeps_nothing():
    cid = turns.create_conversation(incognito=True)["id"]
    assert ephemeral.is_incognito(cid)
    assert drafts.save(cid, "secret") is False
    assert db.connect().execute("SELECT COUNT(*) n FROM drafts WHERE conversation_id = ?", (cid,)).fetchone()["n"] == 0
    assert cid not in drafts.all_drafts()


def test_unknown_conversation_and_oversized_drafts_are_not_stored():
    assert drafts.save("conv_does_not_exist", "x") is False
    cid = _cid()
    assert drafts.save(cid, "y" * (drafts.MAX_CHARS + 1)) is False
    assert cid not in drafts.all_drafts()


def test_deleting_the_conversation_deletes_its_draft():
    cid = _cid()
    drafts.save(cid, "goes with it")
    with db.tx() as c:
        c.execute("DELETE FROM conversations WHERE id = ?", (cid,))
    assert db.connect().execute("SELECT 1 FROM drafts WHERE conversation_id = ?", (cid,)).fetchone() is None


def test_archived_conversations_are_left_out_of_the_list():
    cid = _cid()
    drafts.save(cid, "later")
    with db.tx() as c:
        c.execute("UPDATE conversations SET archived_at = 1 WHERE id = ?", (cid,))
    assert cid not in drafts.all_drafts()


def test_unicode_and_newlines_round_trip():
    cid = _cid()
    text = "line one\n  indented → ✓ 日本語\n"
    drafts.save(cid, text)
    assert drafts.all_drafts()[cid] == text


def test_routes():
    from primnox2.app import app
    cid = _cid()
    with TestClient(app) as c:
        assert c.put(f"/drafts/{cid}", json={"text": "from the app"}).json() == {"kept": True}
        assert c.get("/drafts").json()["drafts"][cid] == "from the app"
        assert c.put(f"/drafts/{cid}", json={"text": 5}).json() == {"kept": True}   # not text: cleared
        assert cid not in c.get("/drafts").json()["drafts"]
        assert c.put("/drafts/conv_nope", json={"text": "x"}).json() == {"kept": False}
