"""Saved passwords: kept encrypted, never shown to the model, recoverable with
the 12-word phrase.

An explicit "remember my wifi password is chai2024" is saved; the password goes
into the locked store (AES-256-GCM, its own key) and memory keeps only "The
user's wifi password is [saved securely]". The key lives in the OS keychain;
with a recovery phrase set up it is derived from the phrase, so the phrase
opens the passwords on another PC. The keychain is faked here.
"""
from __future__ import annotations

import pytest

from primnox2.memory import locked
from primnox2.memory import service as memory
from primnox2.storage import db, vault
import primnox2.tools.builtins  # noqa: F401 - registers show_secret
from primnox2.tools.registry import ToolContext

PHRASE = None


@pytest.fixture(autouse=True)
def fake_keychain(monkeypatch):
    store: dict[str, str] = {}
    monkeypatch.setattr(locked, "_kc_get", lambda name: store.get(name))
    monkeypatch.setattr(locked, "_kc_set", lambda name, value: store.__setitem__(name, value))
    monkeypatch.setattr(locked, "_kc_del", lambda name: store.pop(name, None))
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: None)
    with db.tx() as c:
        c.execute("DELETE FROM locked_items")
        c.execute("DELETE FROM locked_meta")
    yield store


@pytest.fixture(scope="module")
def phrase():
    return vault.generate_mnemonic()


def test_a_value_round_trips_and_is_not_stored_in_clear():
    item = locked.save("The user's wifi password is [saved securely].", "chai2024")
    assert locked.reveal(item["id"]) == "chai2024"
    raw = db.connect().execute("SELECT * FROM locked_items WHERE id = ?", (item["id"],)).fetchone()
    assert b"chai2024" not in bytes(raw["ciphertext"]) and "chai2024" not in repr(dict(raw))


def test_listing_never_includes_the_value():
    locked.save("The user's locker code is [saved securely].", "4412")
    assert "4412" not in repr(locked.list_items())


def test_without_a_phrase_it_is_protected_by_this_pc_only():
    locked.save("x [saved securely]", "v")
    assert locked.protection() == "device"


def test_setting_up_the_phrase_reseals_everything_under_it(fake_keychain, phrase):
    item = locked.save("The user's PIN is [saved securely].", "4821")
    locked.reseal_under_phrase(phrase)
    assert locked.protection() == "phrase"
    assert locked.reveal(item["id"]) == "4821"


def test_the_phrase_recovers_them_on_a_new_pc(fake_keychain, phrase):
    locked.reseal_under_phrase(phrase)
    item = locked.save("The user's gmail password is [saved securely].", "Sunshine!2020")
    fake_keychain.clear()                       # a new PC: the keychain is empty
    with pytest.raises(locked.Locked):
        locked.reveal(item["id"])
    with pytest.raises(ValueError):
        locked.recover(vault.generate_mnemonic())     # the wrong phrase
    assert locked.recover(phrase) == 1
    assert locked.reveal(item["id"]) == "Sunshine!2020"


def test_a_new_pc_without_the_phrase_is_told_why_it_cannot_open_them(fake_keychain):
    item = locked.save("x [saved securely]", "v")
    fake_keychain.clear()
    with pytest.raises(locked.Locked, match="recovery phrase"):
        locked.reveal(item["id"])


def test_delete_and_export():
    a = locked.save("The user's wifi password is [saved securely].", "chai2024")
    locked.save("The user's locker code is [saved securely].", "4412")
    assert {e["value"] for e in locked.export()} == {"chai2024", "4412"}
    locked.delete(a["id"])
    assert [i["label"] for i in locked.list_items()] == ["The user's locker code is [saved securely]."]


def test_find_matches_what_the_user_asks_for():
    locked.save("The user's wifi password is [saved securely].", "chai2024")
    locked.save("The user's locker code is [saved securely].", "4412")
    assert "wifi" in locked.find("wifi password")["label"]
    assert "locker" in locked.find("my locker")["label"]
    assert locked.find("bank pin") is None


# ── Through memory ───────────────────────────────────────────────────────────
def test_an_explicit_save_keeps_the_fact_and_locks_the_value():
    result = memory.remember("The user's wifi password is chai2024.", provenance=memory.EXPLICIT)
    texts = [m["text"] for m in memory.live(limit=500)]
    assert "The user's wifi password is [saved securely]." in texts
    assert not any("chai2024" in t for t in texts)
    assert result["locked"] and locked.reveal(result["locked"][0]) == "chai2024"


def test_an_unasked_save_still_refuses_secrets():
    with pytest.raises(memory.MemoryRejected):
        memory.remember("The user's wifi password is chai2024.", provenance=memory.INFERRED)


# ── The show_secret tool ─────────────────────────────────────────────────────
def test_show_secret_gives_the_model_no_value_and_the_screen_a_card():
    from primnox2.tools import registry
    item = locked.save("The user's wifi password is [saved securely].", "chai2024")
    result = registry.get("show_secret").handler({"what": "wifi password"}, ToolContext())
    assert result["status"] == "success"
    assert "chai2024" not in repr(result)
    assert result["secret"] == {"id": item["id"], "label": item["label"]}


def test_show_secret_says_what_is_saved_when_nothing_matches():
    from primnox2.tools import registry
    locked.save("The user's locker code is [saved securely].", "4412")
    result = registry.get("show_secret").handler({"what": "bank pin"}, ToolContext())
    assert result["status"] == "error" and "locker code" in result["output"] and "4412" not in repr(result)


def test_the_remember_tool_leaves_no_clear_copy_in_the_chat():
    import json
    from primnox2.chat import turns
    from primnox2.tools import runtime
    conv = turns.create_conversation()["id"]
    turn = turns.create_turn(conv, "remember my wifi password is chai2024")
    ctx = ToolContext(conversation_id=conv, turn_id=turn["turn_id"])
    result = runtime.execute("remember", {"text": "The user's wifi password is chai2024.",
                                          "asked_by_user": True}, ctx)
    assert result["status"] == "success" and "chai2024" not in repr(result)
    turns.complete(turn["turn_id"], "Done, saved chai2024 for you.")
    history = turns.get_history(conv)[-1]
    assert "chai2024" not in history["user_message"]["text"]
    assert "chai2024" not in history["assistant_message"]["text"]
    assert "chai2024" not in json.dumps(history["assistant_message"]["blocks"])
    assert any(b.get("code") == "locked_saved" for b in history["assistant_message"]["blocks"])
    from primnox2.storage import db as _db
    stored = _db.connect().execute("SELECT payload FROM events WHERE turn_id = ?", (turn["turn_id"],)).fetchall()
    assert stored and not any("chai2024" in r["payload"] for r in stored)


def test_api_lists_reveals_recovers_and_deletes(fake_keychain, phrase):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    item = locked.save("The user's locker code is [saved securely].", "4412")
    locked.reseal_under_phrase(phrase)
    with TestClient(app) as c:
        listed = c.get("/locked").json()
        assert listed["protection"] == "phrase" and "4412" not in repr(listed)
        assert c.post(f"/locked/{item['id']}/reveal").json() == {"value": "4412"}
        fake_keychain.clear()
        assert c.get("/locked").json()["can_open"] is False
        assert c.post(f"/locked/{item['id']}/reveal").status_code == 423
        assert c.post("/locked/recover", json={"phrase": "wrong words"}).status_code == 400
        assert c.post("/locked/recover", json={"phrase": phrase}).json()["opened"] == 1
        assert c.post("/locked/export").json()["items"][0]["value"] == "4412"
        assert c.delete(f"/locked/{item['id']}").status_code == 200
        assert c.post(f"/locked/{item['id']}/reveal").status_code == 404
