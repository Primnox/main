"""Instructions for every chat: stored as a setting, sent before the project's."""
from primnox2.context import service as context
from primnox2.settings import service as settings


def test_instructions_are_stored_and_capped():
    assert settings.set_many({"chat.instructions": "Answer briefly."})["stored"]["chat.instructions"] == "Answer briefly."
    out = settings.set_many({"chat.instructions": "x" * (settings.INSTRUCTIONS_MAX + 1)})
    assert "chat.instructions" in out["rejected"]
    settings.set_many({"chat.instructions": ""})


def test_the_block_carries_them_and_is_empty_without_them():
    settings.set_many({"chat.instructions": "Use British spelling."})
    block = context._personal_block(8000)
    assert "every chat" in block and "Use British spelling." in block
    settings.set_many({"chat.instructions": ""})
    assert context._personal_block(8000) == ""


def test_own_commands_are_kept_and_a_broken_list_is_not():
    good = '[{"name": "standup", "text": "Write my standup from: "}]'
    assert settings.set_many({"chat.commands": good})["stored"]["chat.commands"] == good
    for bad in ("not json", '{"name": "x"}', '[{"name": "x"}]', '["' + "x" * settings.COMMANDS_MAX + '"]'):
        assert "chat.commands" in settings.set_many({"chat.commands": bad})["rejected"]
    settings.set_many({"chat.commands": ""})
