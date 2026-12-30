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


def test_a_name_is_one_short_line_and_the_model_is_told_it(tmp_path):
    """Asked on the first screens. Not where nothing is remembered, and not in a Code session, which goes out as it is."""
    from primnox2.chat import turns
    from primnox2.coding import sessions
    assert settings.set_many({"person.name": "  Priya \n Nair "})["stored"]["person.name"] == "Priya Nair"
    assert "person.name" in settings.set_many({"person.name": "x" * (settings.NAME_MAX + 1)})["rejected"]
    settings.set_many({"chat.instructions": "Be brief."})

    def said(conversation_id: str, text: str = "hello") -> str:
        turn = turns.create_turn(conversation_id, text)
        bundle = context.build(conversation_id, text, turn_id=turn["turn_id"])
        return "\n".join(m["content"] for m in bundle.messages if m["role"] == "system")
    chat, quiet = turns.create_conversation()["id"], turns.create_conversation(incognito=True)["id"]
    assert 'asked to be called "Priya Nair"' in said(chat)
    assert "Priya" not in said(quiet) and "Be brief." in said(quiet)
    assert "Priya" not in said(sessions.create(str(tmp_path), "ask")["id"])
    assert "Priya" not in said(turns.create_conversation()["id"], "Hi, I'm her brother Rahul, using her laptop")
    settings.set_many({"person.name": "", "chat.instructions": ""})
    assert "asked to be called" not in said(chat)


def test_the_first_screens_are_marked_as_done():
    assert settings.set_many({"setup.done": "yes"})["stored"]["setup.done"] == "yes"
    assert "setup.done" in settings.set_many({"setup.done": "maybe"})["rejected"]


def test_forget_my_name_takes_the_one_from_the_first_screens_too():
    from primnox2.chat import turns
    from primnox2.tools import runtime
    from primnox2.tools.runtime import ToolContext
    chat = turns.create_conversation()["id"]

    def ask(said: str, query: str) -> dict:
        turn = turns.create_turn(chat, said)["turn_id"]
        return runtime.get("forget_memory").handler({"query": query}, ToolContext(job_id="j", turn_id=turn, conversation_id=chat))
    settings.set_many({"person.name": "Priya"})
    ask("forget my sister's name", "sister's name")
    ask("forget the name of my school", "school name")
    assert settings.get("person.name") == "Priya"
    out = ask("please forget my name", "name")
    assert not settings.get("person.name", "") and "gone too" in out["output"] and out["summary"].startswith("forgot")
