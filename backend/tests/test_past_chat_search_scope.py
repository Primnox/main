"""Searching earlier chats: scoped to the project, and switchable off."""
from __future__ import annotations

from primnox2.chat import turns
from primnox2.settings import tunables
from primnox2.tools import registry, runtime  # noqa: F401


def _chat(title, text, folder=None):
    cid = turns.create_conversation(title)["id"]
    if folder:
        turns.move_conversation(cid, folder)
    t = turns.create_turn(cid, text)
    return cid


def _search(from_chat, query):
    return registry.get("search_past_chats").handler(
        {"query": query}, registry.ToolContext(conversation_id=from_chat))


def test_a_plain_chat_searches_plain_chats_only_and_a_project_chat_its_own_project():
    folder = turns.create_folder("Zebra project")["id"]
    plain_hit = _chat("Quokka plain", "quokka habitat notes")
    project_hit = _chat("Quokka in project", "quokka breeding notes", folder)
    asker_plain = turns.create_conversation("asker plain")["id"]
    asker_project = turns.create_conversation("asker project")["id"]
    turns.move_conversation(asker_project, folder)

    plain = _search(asker_plain, "quokka")
    inside = _search(asker_project, "quokka")
    assert "Quokka plain" in plain["output"] and "Quokka in project" not in plain["output"]
    assert "Quokka in project" in inside["output"] and "Quokka plain" not in inside["output"]
    assert plain_hit and project_hit


def test_it_can_be_switched_off():
    asker = turns.create_conversation("asker")["id"]
    tunables.set_many({"chats.search_past": 0})
    try:
        out = _search(asker, "anything at all")
        assert out["status"] == "error" and "switched off" in out["output"]
    finally:
        tunables.set_many({"chats.search_past": 1})
