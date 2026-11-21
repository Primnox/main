"""A tool call a reasoning model leaves at the end of its reasoning is run.

Measured on Groq with gpt-oss-120b: asked to remember a birthday, its
reasoning ended with `<tool name="remember">{"text": "my mom's birthday is
March 3"}</tool>` and its reply said "Your mom's birthday has been saved."
Nothing was saved."""
from __future__ import annotations

import pytest

from primnox2.chat import turns
from primnox2.models import gateway
from primnox2.tools import registry
from primnox2.tools import runtime as rt
from primnox2.tools.registry import LOW, ToolSpec

from conftest import run_turn, wait_for_turn

CALL = '<tool name="probe_note">\n{"text": "Mom\'s birthday is March 3."}\n</tool>'


@pytest.fixture
def probe_tool():
    ran: list[dict] = []
    registry.register(ToolSpec(name="probe_note", description="t", danger=LOW, parameters={
        "text": {"type": "string", "required": True}},
        handler=lambda args, ctx: ran.append(args) or {"status": "success", "summary": "noted"}))
    yield ran
    registry._REGISTRY.pop("probe_note", None)


def test_a_call_closing_the_reasoning_is_found(probe_tool):
    found = rt.call_in_reasoning("User wants this saved. Output the tool call." + CALL + "\n")
    assert found == ({"name": "probe_note", "arguments": {"text": "Mom's birthday is March 3."}}, CALL)


@pytest.mark.parametrize("thinking", [
    "Maybe " + CALL + " but that would be wrong, so I will just answer from what I know instead of saving it.",
    '<tool name="format_disk">\n{}\n</tool>',
    '<tool name="probe_note">\n{"text": "Mom\'s birthday</tool>',
    "No tool needed here; I will just answer the question.",
])
def test_a_draft_an_unknown_tool_or_a_broken_block_is_not_run(probe_tool, thinking):
    assert rt.call_in_reasoning(thinking) is None


def test_the_turn_runs_it_and_drops_the_premature_reply(conversation, probe_tool, monkeypatch):
    replies = iter([("Your mom's birthday has been saved.", "User wants it saved." + CALL),
                    ("Saved: your mom's birthday is March 3.", "")])

    def fake_stream(messages, usage=None, scrub_map=None, on_thinking=None, route=None,
                    override_profile=None, on_wait=None):
        text, thinking = next(replies)
        if thinking and on_thinking is not None:
            on_thinking(thinking)
        yield text

    monkeypatch.setattr(gateway, "stream_completion", fake_stream)
    tid = run_turn(conversation, "jot down moms bday march 3")
    status = wait_for_turn(tid)
    row = next(t for t in turns.get_history(conversation) if t["turn_id"] == tid)
    assert status == "completed", (row.get("error"), row.get("error_code"), row.get("error_message"))
    assert probe_tool == [{"text": "Mom's birthday is March 3."}]
    row = next(t for t in turns.get_history(conversation) if t["turn_id"] == tid)
    assert (row.get("assistant_message") or {}).get("text") == "Saved: your mom's birthday is March 3."
