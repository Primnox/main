"""Custom instructions: the user's own, and a project's.

Both are what ChatGPT and Claude call custom instructions and project
instructions. They are stored on this machine, reach the model as one system
block at the end of the system prompt, and a project's apply only to the
conversations filed in it.
"""
from __future__ import annotations

import pytest

from primnox2.chat import instructions, turns
from primnox2.context import service as context


@pytest.fixture(autouse=True)
def _clean():
    instructions.set_personal("")
    yield
    instructions.set_personal("")


def _system(conversation_id: str) -> str:
    bundle = context.build(conversation_id, "hello")
    return "\n\n".join(m["content"] for m in bundle.messages if m["role"] == "system")


def test_personal_instructions_round_trip_and_trim():
    instructions.set_personal("  Call me Ani. Answer in Hinglish.  ")
    assert instructions.get_personal() == "Call me Ani. Answer in Hinglish."


def test_personal_instructions_reach_the_system_prompt():
    conv = turns.create_conversation()
    instructions.set_personal("Always answer in metric units.")
    assert "Always answer in metric units." in _system(conv["id"])


def test_no_instructions_adds_no_block():
    conv = turns.create_conversation()
    assert instructions.HEADING not in _system(conv["id"])


def test_project_instructions_apply_only_inside_the_project():
    folder = turns.create_folder("Thesis")
    inside = turns.create_conversation()
    outside = turns.create_conversation()
    turns.move_conversation(inside["id"], folder["id"])
    instructions.set_project(folder["id"], "Cite sources in APA.")

    assert "Cite sources in APA." in _system(inside["id"])
    assert "Cite sources in APA." not in _system(outside["id"])


def test_both_apply_together_personal_first():
    folder = turns.create_folder("Work")
    conv = turns.create_conversation()
    turns.move_conversation(conv["id"], folder["id"])
    instructions.set_personal("Be blunt.")
    instructions.set_project(folder["id"], "This project is the Q4 launch.")
    text = _system(conv["id"])
    assert text.index("Be blunt.") < text.index("This project is the Q4 launch.")


def test_incognito_gets_personal_instructions_and_no_project():
    conv = turns.create_conversation(incognito=True)
    instructions.set_personal("Use short sentences.")
    assert "Use short sentences." in _system(conv["id"])


def test_too_long_is_refused_not_cut():
    with pytest.raises(ValueError):
        instructions.set_personal("x" * (instructions.MAX_CHARS + 1))


def test_unknown_folder_is_refused():
    with pytest.raises(KeyError):
        instructions.set_project("folder_does_not_exist", "anything")


def test_deleting_a_project_deletes_its_instructions():
    folder = turns.create_folder("Temp")
    instructions.set_project(folder["id"], "Temporary rules.")
    turns.delete_folder(folder["id"])
    assert instructions.get_project(folder["id"]) == ""


def test_folder_listing_says_which_have_instructions():
    folder = turns.create_folder("Listed")
    instructions.set_project(folder["id"], "Some rules.")
    row = next(f for f in turns.list_folders() if f["id"] == folder["id"])
    assert row["has_instructions"] is True


def test_instructions_are_their_own_system_message_after_primnox_s():
    conv = turns.create_conversation()
    instructions.set_personal("Reply in Telugu.")
    msgs = context.build(conv["id"], "hello").messages
    assert "Reply in Telugu." not in msgs[0]["content"]
    assert msgs[1]["role"] == "system" and "Reply in Telugu." in msgs[1]["content"]


def test_api_reads_and_writes_both_kinds():
    from fastapi.testclient import TestClient
    from primnox2.app import app
    folder = turns.create_folder("Via API")
    with TestClient(app) as c:
        assert c.put("/instructions", json={"text": "Be kind."}).json()["text"] == "Be kind."
        assert c.get("/instructions").json() == {"text": "Be kind.", "max_chars": instructions.MAX_CHARS}
        r = c.put(f"/folders/{folder['id']}/instructions", json={"text": "Project rules."})
        assert r.status_code == 200
        assert c.get(f"/folders/{folder['id']}/instructions").json()["text"] == "Project rules."
        assert c.put("/folders/nope/instructions", json={"text": "x"}).status_code == 404
        too_long = "x" * (instructions.MAX_CHARS + 1)
        assert c.put("/instructions", json={"text": too_long}).status_code == 400
