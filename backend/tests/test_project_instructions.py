"""Every chat in a project is told the project's instructions."""
import pytest

from primnox2.chat import turns
from primnox2.context import service as context


def _sent(conversation_id):
    return [m["content"] for m in context.build(conversation_id, "hi", budget=50_000).messages]


def test_instructions_reach_the_chats_filed_in_the_project_only():
    project = turns.create_folder("Exam")["id"]
    inside = turns.create_conversation("in")["id"]
    outside = turns.create_conversation("out")["id"]
    turns.move_conversation(inside, project)
    turns.set_folder_instructions(project, "Always answer in French.")

    assert any("Always answer in French." in c for c in _sent(inside)[1:])
    assert not any("Always answer in French." in c for c in _sent(outside))
    # Not part of Primnox's own prompt, so the Privacy Mirror reads it.
    assert "Always answer in French." not in _sent(inside)[0]
    assert next(f for f in turns.list_folders() if f["id"] == project)["instructions"] == "Always answer in French."


def test_blank_removes_them_and_deleting_the_project_does_too():
    project = turns.create_folder("Temp")["id"]
    chat = turns.create_conversation("c")["id"]
    turns.move_conversation(chat, project)
    turns.set_folder_instructions(project, "Be brief.")
    turns.set_folder_instructions(project, "   ")
    assert turns.instructions_for(chat) == ""
    turns.set_folder_instructions(project, "Be brief.")
    turns.delete_folder(project)
    assert turns.instructions_for(chat) == ""


def test_an_unknown_project_and_an_oversized_text_are_refused():
    with pytest.raises(KeyError):
        turns.set_folder_instructions("folder_nope", "x")
    project = turns.create_folder("Big")["id"]
    with pytest.raises(ValueError):
        turns.set_folder_instructions(project, "x" * 8001)
