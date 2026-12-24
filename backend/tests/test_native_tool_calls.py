"""A model that writes a tool call in its own trained syntax still gets it run.

Each reply is the shape that family's chat template produces, written against
two probe tools: one shaped like a desktop action (a ref and a flag) and one
that takes a single string, like run_python.
"""
from __future__ import annotations

import pytest

from primnox2.tools import native_calls, registry
from primnox2.tools import runtime as rt
from primnox2.tools.registry import LOW, ToolSpec

CLICK = {"ref": "e12@3", "double": True}
NOTE = {"text": "Prefers metric units."}


@pytest.fixture(autouse=True)
def probe_tools():
    def ok(args, ctx):
        return {"status": "success", "summary": "ok"}
    registry.register(ToolSpec(name="probe_click", description="t", danger=LOW, handler=ok, parameters={
        "ref": {"type": "string", "required": True}, "double": {"type": "boolean"}}))
    registry.register(ToolSpec(name="probe_note", description="t", danger=LOW, handler=ok, parameters={
        "text": {"type": "string", "required": True}}))
    yield
    registry._REGISTRY.pop("probe_click", None)
    registry._REGISTRY.pop("probe_note", None)


NATIVE = [
    ("hermes / qwen", '<tool_call>\n{"name": "probe_click", "arguments": {"ref": "e12@3", "double": true}}\n</tool_call>',
     "probe_click", CLICK),
    ("hermes, cut before its closer", '<tool_call>\n{"name": "probe_note", "arguments": {"text": "Prefers metric units."}}',
     "probe_note", NOTE),
    ("qwen3-coder xml", "<tool_call>\n<function=probe_click>\n<parameter=ref>\ne12@3\n</parameter>\n"
     "<parameter=double>\ntrue\n</parameter>\n</function>\n</tool_call>", "probe_click", CLICK),
    ("glm", "<tool_call>probe_click\n<arg_key>ref</arg_key>\n<arg_value>e12@3</arg_value>\n"
     "<arg_key>double</arg_key>\n<arg_value>true</arg_value>\n</tool_call>", "probe_click", CLICK),
    ("kimi", '<|tool_calls_section_begin|><|tool_call_begin|>functions.probe_click:0<|tool_call_argument_begin|>'
     '{"ref": "e12@3", "double": true}<|tool_call_end|><|tool_calls_section_end|>', "probe_click", CLICK),
    ("kimi, special tokens dropped", 'functions.probe_note:0 {"text": "Prefers metric units."}', "probe_note", NOTE),
    ("deepseek v3", '<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>function<｜tool▁sep｜>probe_click\n```json\n'
     '{"ref": "e12@3", "double": true}\n```<｜tool▁call▁end｜><｜tool▁calls▁end｜>', "probe_click", CLICK),
    ("deepseek v3.1", '<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>probe_click<｜tool▁sep｜>{"ref": "e12@3", '
     '"double": true}<｜tool▁call▁end｜><｜tool▁calls▁end｜>', "probe_click", CLICK),
    ("mistral", '[TOOL_CALLS] [{"name": "probe_click", "arguments": {"ref": "e12@3", "double": true}}]',
     "probe_click", CLICK),
    ("mistral, newer", '[TOOL_CALLS]probe_click[ARGS]{"ref": "e12@3", "double": true}', "probe_click", CLICK),
    ("llama 3.1 json", '{"name": "probe_click", "parameters": {"ref": "e12@3", "double": true}}',
     "probe_click", CLICK),
    ("llama 3.1 python_tag", '<|python_tag|>{"name": "probe_note", "parameters": {"text": "Prefers metric units."}}'
     '<|eom_id|>', "probe_note", NOTE),
    ("llama 3.2 / 4 pythonic", '[probe_click(ref="e12@3", double=True)]', "probe_click", CLICK),
    ("gemma tool_code", '```tool_code\nprint(default_api.probe_click(ref="e12@3", double=True))\n```',
     "probe_click", CLICK),
    ("gpt-oss harmony", '<|channel|>commentary to=functions.probe_click <|constrain|>json<|message|>'
     '{"ref": "e12@3", "double": true}<|call|>', "probe_click", CLICK),
    ("claude-style xml", '<function_calls>\n<invoke name="probe_click">\n<parameter name="ref">e12@3</parameter>\n'
     '<parameter name="double">true</parameter>\n</invoke>\n</function_calls>', "probe_click", CLICK),
    ("minimax", '<minimax:tool_call>\n<invoke name="probe_note">\n<parameter name="text">Prefers metric units.'
     '</parameter>\n</invoke>\n</minimax:tool_call>', "probe_note", NOTE),
    ("granite", '<|tool_call|>[{"name": "probe_click", "arguments": {"ref": "e12@3", "double": true}}]',
     "probe_click", CLICK),
    ("phi-4", '<|tool_call|>[{"name": "probe_note", "arguments": {"text": "Prefers metric units."}}]<|/tool_call|>',
     "probe_note", NOTE),
    ("command-r", 'Action: ```json\n[\n  {\n    "tool_name": "probe_click",\n    "parameters": {"ref": "e12@3", '
     '"double": true}\n  }\n]\n```', "probe_click", CLICK),
    ("openai-shaped json", '{"type": "function", "function": {"name": "probe_click", "arguments": '
     '"{\\"ref\\": \\"e12@3\\", \\"double\\": true}"}}', "probe_click", CLICK),
    ("fenced json after prose", 'I\'ll click it.\n```json\n{"tool": "probe_click", "args": {"ref": "e12@3", '
     '"double": true}}\n```', "probe_click", CLICK),
    ("react", 'Thought: I need to click Play.\nAction: probe_click\nAction Input: {"ref": "e12@3", "double": true}',
     "probe_click", CLICK),
]


@pytest.mark.parametrize("family,reply,name,args", NATIVE, ids=[n[0] for n in NATIVE])
def test_each_familys_own_syntax_is_run(family, reply, name, args):
    assert rt.parse_call(reply) == {"name": name, "arguments": args}


# These have no markup of their own, so they are a call only as the whole reply.
WHOLE_REPLY = {"llama 3.1 json", "llama 3.2 / 4 pythonic", "openai-shaped json"}
OWN_PROSE = {"fenced json after prose": "I'll click it.", "react": "Thought: I need to click Play."}


@pytest.mark.parametrize("family,reply,name,args", NATIVE, ids=[n[0] for n in NATIVE])
def test_the_call_never_reaches_the_user(family, reply, name, args):
    lead = "" if family in WHOLE_REPLY else "On it. "
    reply = lead + reply
    expected = (lead + OWN_PROSE.get(family, "")).strip()
    f = rt.StreamFilter()
    streamed = "".join(f.feed(reply[i:i + 3]) for i in range(0, len(reply), 3)) + f.flush()
    shown = native_calls.strip(streamed).strip()
    assert shown == expected, (family, shown)
    assert rt.visible_text(reply) == expected


def test_prose_after_a_tagged_call_still_shows():
    reply = 'Clicking. <tool_call>{"name": "probe_click", "arguments": {"ref": "e1@1"}}</tool_call> Then I check.'
    f = rt.StreamFilter()
    streamed = "".join(f.feed(reply[i:i + 2]) for i in range(0, len(reply), 2)) + f.flush()
    assert streamed == "Clicking.  Then I check."


@pytest.mark.parametrize("reply", [
    # An explanation, not a call: prose continues after it.
    'A call looks like {"name": "probe_click", "arguments": {"ref": "e1@1"}} in JSON.',
    '```json\n{"name": "probe_click", "arguments": {"ref": "e1@1"}}\n```\nThat is what I would send.',
    # Data that mentions a tool is not a call.
    '[{"name": "probe_click", "description": "Clicks an element."}]',
    # An unknown name is never a call.
    '<tool_call>{"name": "format_disk", "arguments": {}}</tool_call>',
    "[format_disk(drive='C')]",
    # Cut off mid-arguments: running half a call is worse than none.
    '<tool_call>\n{"name": "probe_note", "arguments": {"text": "Prefers',
    # Code that happens to call something with the same name is not run.
    "Here is the code:\n```python\nprobe_note(text='hi')\nprint('done')\n```",
])
def test_things_that_are_not_calls_stay_prose(reply):
    assert rt.parse_call(reply) is None


def test_a_pythonic_call_is_read_not_run():
    assert rt.parse_call("[probe_note(text=__import__('os').getcwd())]") is None


def test_the_canonical_form_still_wins():
    reply = '<tool name="probe_note">{"text": "a"}</tool><tool_call>{"name": "probe_note", "arguments": {"text": "b"}}</tool_call>'
    assert rt.parse_call(reply) == {"name": "probe_note", "arguments": {"text": "a"}}


def test_a_string_parameter_keeps_its_text():
    reply = "<tool_call>\n<function=probe_note>\n<parameter=text>\n123\n</parameter>\n</function>\n</tool_call>"
    assert rt.parse_call(reply)["arguments"] == {"text": "123"}


# Written by Gemma 4 E2B on 2026-12-24, asked the way Primnox asks a model on this PC. 10 of its 12 calls were like these.
LOOSE = [
    ('probe_note{"text": "Prefers metric units."}', "probe_note", NOTE),
    ('`probe_note`({"text": "Prefers metric units."})', "probe_note", NOTE),
    ("probe_note(text: Prefers metric units.)", "probe_note", NOTE),
    ('probe_note("Prefers metric units.")', "probe_note", NOTE),
    ("probe_note(Prefers metric units.)", "probe_note", NOTE),
    ("probe_click(ref: e12@3, double: true)", "probe_click", CLICK),
    ('probe_click("e12@3", true)', "probe_click", CLICK),
    ('probe_click("e12@3", double: true)', "probe_click", CLICK),
    ("probe_click(ref: 'e12@3', double: null)", "probe_click", {"ref": "e12@3"}),
    ('Let me note that.\n**probe_note**(text: "Prefers metric units.")', "probe_note", NOTE),
]


@pytest.mark.parametrize("reply, name, arguments", LOOSE)
def test_a_call_written_loosely_is_a_call(reply, name, arguments):
    call = rt.parse_call(reply)
    assert call and call["name"] == name and call["arguments"] == arguments
    assert "probe_" not in native_calls.strip(reply)


def test_a_whole_call_with_a_wrong_end_is_run():
    """And what the model said about it isn't taken for its result."""
    call = rt.parse_call('<tool name="probe_note">{"text": "Prefers metric units."}>\nThe note has been saved.')
    assert call == {"name": "probe_note", "arguments": NOTE}
    assert rt.parse_call('<tool name="probe_note">{"text": "Prefers met') is None
    assert rt.parse_call('<tool name="probe_note">{"colour": "red"}>\nDone.') is None


@pytest.mark.parametrize("reply", [
    "You could write probe_note{\"text\": \"x\"} to save it.",            # about a call
    "probe_note (the red one) is the tool I would use here.",
    "probe_note{\"text\": \"x\"} would save it. Shall I?",
    "probe_note{\"colour\": \"red\"}",                                     # not what it takes
    "probe_click(double: true)",                                          # without what it needs
    "probe_note(text: half of",                                           # cut off
    "```\nprobe_note(text: an example)\n",                                # inside a code block
    "not_a_tool(text: x)",
])
def test_what_only_mentions_one_is_not(reply):
    assert rt.parse_call(reply) is None


def test_going_round_in_circles_takes_no_time():
    """A model stuck on one letter: 200,000 of them are read in no time (four minutes once, for another form)."""
    import time
    for reply in ("probe_note(" * 20_000, "probe_note(text: " + "a, " * 60_000 + ")", "`" * 200_000 + "probe_note(", "probe_click(" + "ref: x, " * 20_000 + ")"):
        started = time.monotonic()
        rt.parse_call(reply)
        assert time.monotonic() - started < 3, reply[:40]
