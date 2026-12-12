"""A project can keep its chats out of memory, both ways."""
from __future__ import annotations

import pytest

from primnox2.chat import turns
from primnox2.context import service as context
from primnox2.memory import service as memory
from primnox2.tools import registry, runtime  # noqa: F401


def _retrieved(cid: str) -> str:
    out = context._retrieve(cid, "What is my cat called? Do you remember?", 4000)
    return " ".join(f"{label} {text}" for label, text in out)


def _chat_in(folder_id: str) -> str:
    cid = turns.create_conversation("in a project")["id"]
    turns.move_conversation(cid, folder_id)
    return cid


def test_chats_in_the_project_use_no_memory_and_others_still_do():
    memory.remember("The user's cat is called Mochi")
    quiet = turns.create_folder("quiet")["id"]
    turns.set_folder_memory_off(quiet, True)
    inside, outside = _chat_in(quiet), turns.create_conversation("elsewhere")["id"]
    assert turns.memory_is_off(inside) is True
    assert "Mochi" not in _retrieved(inside)
    assert turns.memory_is_off(outside) is False
    assert "Mochi" in _retrieved(outside)


def test_the_switch_lists_and_turns_back_on():
    fid = turns.create_folder("toggle")["id"]
    assert next(f for f in turns.list_folders() if f["id"] == fid)["memory_off"] == 0
    turns.set_folder_memory_off(fid, True)
    assert next(f for f in turns.list_folders() if f["id"] == fid)["memory_off"] == 1
    cid = _chat_in(fid)
    listed = next(c for c in turns.list_conversations() if c["id"] == cid)
    assert listed["memory_off"] == 1
    turns.set_folder_memory_off(fid, False)
    assert turns.memory_is_off(cid) is False


def test_moving_a_chat_out_gives_its_memory_back():
    fid = turns.create_folder("leave")["id"]
    turns.set_folder_memory_off(fid, True)
    cid = _chat_in(fid)
    turns.move_conversation(cid, None)
    assert turns.memory_is_off(cid) is False


def test_the_remember_tool_refuses_inside_the_project_and_is_not_offered():
    fid = turns.create_folder("tool")["id"]
    turns.set_folder_memory_off(fid, True)
    cid = _chat_in(fid)
    before = len(memory.live())
    out = registry.get("remember").handler(
        {"text": "Should never be stored."}, registry.ToolContext(conversation_id=cid))
    assert out["status"] == "error"
    assert len(memory.live()) == before
    assert '<tool name="remember">' not in runtime.system_prompt(conversation_id=cid, user_text="hello")


def test_an_unknown_project_is_a_404_not_a_silent_row():
    with pytest.raises(KeyError):
        turns.set_folder_memory_off("folder_nope", True)


def test_deleting_the_project_clears_the_switch():
    from primnox2.storage import db
    fid = turns.create_folder("gone")["id"]
    turns.set_folder_memory_off(fid, True)
    turns.delete_folder(fid)
    assert db.connect().execute("SELECT 1 FROM folder_memory_off WHERE folder_id = ?", (fid,)).fetchone() is None
