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


# ── what is off stays off (2026-12-24) ───────────────────────────────────────
def _talked(cid: str, *said: str) -> str:
    for text in said:
        last = turns.create_turn(cid, text)["turn_id"]
        turns.complete(last, "Okay.")
    return last


def test_other_chats_dont_find_it_either():
    from primnox2.chat import past
    cid = turns.create_conversation("Quiet", memory_off=True)["id"]
    _talked(cid, "the wedding dress is at the tailor in Koti, blue velvet")
    assert "velvet" not in past.look("wedding dress tailor")[1]
    _talked(turns.create_conversation("Loud")["id"], "the wedding dress is at the tailor in Koti, red silk")
    text = past.look("wedding dress tailor")[1]
    assert "silk" in text and "velvet" not in text


def test_an_older_message_edited_in_it_doesnt_turn_it_on():
    """The copy had memory on, with all that had been said in it."""
    cid = turns.create_conversation("Quiet", memory_off=True)["id"]
    last = _talked(cid, "my sister is pregnant, nobody knows", "what do i give her?")
    assert turns.memory_is_off(turns.branch_before(last)) and turns.memory_is_off(turns.branch_before(last, including=True))
    loud = turns.create_conversation("Loud")["id"]
    assert not turns.memory_is_off(turns.branch_before(_talked(loud, "hi", "and?")))


def test_dont_save_this_goes_along_with_the_copy():
    from primnox2.memory import kept_out
    cid = turns.create_conversation("Secret")["id"]
    last = _talked(cid, "don't save this: i'm leaving my job in march", "how do i tell them?")
    kept_out.chat(cid)
    copy = turns.branch_before(last)
    assert kept_out.loaded()(copy, "anything")


def test_a_project_with_memory_off_leaves_it_off_in_its_chats():
    """Moved out of the project, or left over when it was deleted, a chat had memory on."""
    folder = turns.create_folder("Private")["id"]
    turns.set_folder_memory_off(folder, True)
    moved, left, empty = (turns.create_conversation(t)["id"] for t in ("Moved", "Left", "Empty"))
    for cid in (moved, left, empty):
        turns.move_conversation(cid, folder)
    _talked(moved, "a secret")
    _talked(left, "another secret")
    turns.move_conversation(moved, None)
    turns.delete_folder(folder)
    assert turns.memory_is_off(moved) and turns.memory_is_off(left) and not turns.memory_is_off(empty)


def test_a_project_switched_on_again_is_not_read_backwards():
    from primnox2.memory import lately
    folder = turns.create_folder("Private")["id"]
    turns.set_folder_memory_off(folder, True)
    cid = turns.create_conversation("Chat")["id"]
    turns.move_conversation(cid, folder)
    _talked(cid, "my girlfriend riya and i broke up yesterday, i can't sleep")
    turns.set_folder_memory_off(folder, False)
    lately.read(cid, call=lambda *a, **k: (_ for _ in ()).throw(AssertionError("what was said while it was off was read")))
    asked = []
    _talked(cid, "my interview is tomorrow at nine")
    lately.read(cid, call=lambda m, *a, **k: asked.append(m[-1]["content"]))
    assert "interview" in asked[0] and "riya" not in asked[0]
