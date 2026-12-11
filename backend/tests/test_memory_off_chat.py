"""A chat started with memory off neither reads nor writes memory, but is saved."""
from __future__ import annotations

from primnox2.chat import turns
from primnox2.context import service as context
from primnox2.memory import service as memory
from primnox2.tools import registry, runtime  # noqa: F401


def _retrieved(cid: str) -> str:
    out = context._retrieve(cid, "What is my dog called? Do you remember?", 4000)
    return " ".join(f"{label} {text}" for label, text in out)


def test_it_is_saved_and_listed_unlike_incognito():
    made = turns.create_conversation("quiet", memory_off=True)
    assert made["memory_off"] is True and made["incognito"] is False
    assert any(c["id"] == made["id"] for c in turns.list_conversations())
    assert turns.memory_is_off(made["id"]) is True


def test_a_normal_chat_has_memory_on_by_default():
    made = turns.create_conversation("plain")
    assert made["memory_off"] is False
    assert turns.memory_is_off(made["id"]) is False
    assert turns.memory_is_off(None) is False


def test_incognito_counts_as_memory_off():
    assert turns.memory_is_off(turns.create_conversation("s", incognito=True)["id"]) is True


def test_the_prompt_leaves_memory_out_only_for_the_memory_off_chat():
    memory.remember("The user's dog is called Biscuit")
    on = turns.create_conversation("on")["id"]
    off = turns.create_conversation("off", memory_off=True)["id"]
    assert "Biscuit" in _retrieved(on)
    assert "Biscuit" not in _retrieved(off)


def test_remember_is_refused_in_a_memory_off_chat_and_nothing_is_stored():
    cid = turns.create_conversation("off", memory_off=True)["id"]
    before = len(memory.live())
    out = registry.get("remember").handler(
        {"text": "Should never be stored."}, registry.ToolContext(conversation_id=cid))
    assert out["status"] == "error"
    assert len(memory.live()) == before


def test_the_memory_tools_are_not_advertised_in_that_chat_but_are_elsewhere():
    off = turns.create_conversation("off", memory_off=True)["id"]
    on = turns.create_conversation("on")["id"]
    off_prompt = runtime.system_prompt(conversation_id=off, user_text="hello")
    on_prompt = runtime.system_prompt(conversation_id=on, user_text="hello")
    assert '<tool name="remember">' not in off_prompt
    assert '<tool name="remember">' in on_prompt


def test_the_listing_reports_it_and_deleting_the_chat_clears_it():
    cid = turns.create_conversation("off", memory_off=True)["id"]
    listed = {c["id"]: c for c in turns.list_conversations()}
    assert listed[cid]["memory_off"] in (1, True)
    turns.delete_conversation(cid)
    assert turns.memory_is_off(cid) is False


def test_the_schema_version_did_not_move():
    from primnox2.storage import db
    assert db.SCHEMA_VERSION == 18


def test_it_can_be_chosen_on_an_empty_chat_and_not_after_the_first_message():
    import pytest

    cid = turns.create_conversation("later")["id"]
    assert turns.set_memory_off(cid, True)["memory_off"] is True
    assert turns.memory_is_off(cid) is True
    assert turns.set_memory_off(cid, False)["memory_off"] is False
    assert turns.memory_is_off(cid) is False
    turns.create_turn(cid, "hello")
    with pytest.raises(ValueError):
        turns.set_memory_off(cid, True)


def test_incognito_and_missing_chats_cannot_be_switched():
    import pytest

    with pytest.raises(ValueError):
        turns.set_memory_off(turns.create_conversation("s", incognito=True)["id"], True)
    with pytest.raises(KeyError):
        turns.set_memory_off("conv_does_not_exist", True)
