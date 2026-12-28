"""How much each question sends."""
from __future__ import annotations

import pytest

from primnox2.chat import turns
from primnox2.cognition.tool_domain import families
from primnox2.tools import registry, runtime
from primnox2.tools.registry import ToolContext


# ── how much each question sends ─────────────────────────────────────────────
@pytest.mark.parametrize("said, family", [
    ("make me a pdf of my notes", "making"), ("I need a CV", "making"), ("a budget spreadsheet please", "making"),
    ("build a snake game", "making"), ("turn this into slides", "making"), ("draw a flowchart of login", "making"),
    ("write a letter to my bank", "making"), ("remind me to call mum at 6pm", "calendar"),
    ("what's on tomorrow?", "calendar"), ("move my dentist appointment", "calendar"), ("am I free on Friday", "calendar"),
    ("make a skill for my weekly report", "own_tools"), ("from now on do this every time", "own_tools"),
    ("install that skill", "own_tools"),
])
def test_a_request_about_something_has_its_tools(said, family):
    assert family in families([(said, "")])


def test_small_talk_needs_none_of_them_and_other_scripts_lose_nothing():
    for said in ("hi", "thanks!", "What does per se mean?", "I'm feeling really low", "dinner ideas with eggs"):
        assert families([(said, "")]) == set(), said
    assert families([("कल मुझे याद दिलाना", "")]) == set(registry.FAMILIES)
    assert families([("请帮我做一个表格", "")]) == set(registry.FAMILIES)


def test_yes_is_read_with_what_it_answers_and_a_chat_keeps_its_tools():
    assert "calendar" in families([("yes please", "Shall I put it in your calendar?")])
    assert "making" in families([("make a poster", ""), ("shorter", "Here it is.")])


def test_a_simple_question_sends_much_less_and_hides_nothing():
    conv = turns.create_conversation("t")["id"]
    small = runtime.system_prompt(conversation_id=conv, user_text="hi")
    full = runtime.system_prompt(conversation_id=conv)
    assert len(small) < len(full) * 0.75
    for _, names in registry.FAMILIES.values():
        for name in names:
            if (spec := registry.get(name)) and spec.is_available():
                assert name in small and spec.to_grammar_line() in full, name
    assert '<tool name="artifact_create">' not in small
    assert '<tool name="artifact_create">' in runtime.system_prompt(conversation_id=conv, user_text="make a poster")


def test_a_tool_only_named_explains_itself_when_called():
    conv = turns.create_conversation("t")["id"]
    result = runtime.execute("calendar_add", {}, ToolContext(conversation_id=conv, turn_id=None))
    assert result["status"] == "error" and '<tool name="calendar_add">' in result["output"]
    assert '<tool name="calendar_add">' in runtime.format_result(result)


def test_a_model_still_thinking_at_the_deadline_is_not_a_connection_problem():
    from primnox2.kernel import scheduler
    _, words, retry = scheduler._classify(RuntimeError(
        "All 2 providers failed this turn. active: provider sent no complete reply within 180s "
        "(connection force-closed; see _bounded_stream)"))
    assert "still working" in words and "internet" not in words and retry
