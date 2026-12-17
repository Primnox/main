"""Every way a model family writes a tool call, whatever Primnox asked for.

Primnox teaches one form. A model under strain, or behind a supplier that drops
the system prompt, falls back to the one it was trained on. Each of these is the
documented or recorded form of a family people use here. If one fails, every
model of that family fails at the same task.
"""
from __future__ import annotations

import io
import json

import pytest

from primnox2.chat import turns
from primnox2.models import gateway
from primnox2.tools import native_calls, runtime

A = '{"query": "cheap laptops"}'
FAMILIES = {
    "ours":f'<tool name="web_search">\n{A}\n</tool>',
    "hermes/qwen":f'<tool_call>\n{{"name": "web_search", "arguments": {A}}}\n</tool_call>',
    "hermes unclosed":f'<tool_call>\n{{"name": "web_search", "arguments": {A}}}',
    "hermes string args":'<tool_call>\n{"name": "web_search", "arguments": "{\\"query\\": \\"cheap laptops\\"}"}\n</tool_call>',
    "qwen3-coder":'<tool_call>\n<function=web_search>\n<parameter=query>\ncheap laptops\n</parameter>\n</function>\n</tool_call>',
    "llama3 json":f'{{"name": "web_search", "parameters": {A}}}',
    "llama python_tag":f'<|python_tag|>{{"name": "web_search", "parameters": {A}}}',
    "llama python_tag call":'<|python_tag|>web_search.call(query="cheap laptops")',
    "llama function":f'<function=web_search>{A}</function>',
    "llama4 pythonic":'[web_search(query="cheap laptops")]',
    "mistral old":f'[TOOL_CALLS][{{"name": "web_search", "arguments": {A}}}]',
    "mistral new":f'[TOOL_CALLS]web_search[ARGS]{A}',
    "gemma tool_code":'```tool_code\nweb_search(query="cheap laptops")\n```',
    "gemma print":'```tool_code\nprint(default_api.web_search(query="cheap laptops"))\n```',
    "glm":'<tool_call>web_search\n<arg_key>query</arg_key>\n<arg_value>cheap laptops</arg_value>\n</tool_call>',
    "kimi":f'<|tool_calls_section_begin|><|tool_call_begin|>functions.web_search:0<|tool_call_argument_begin|>{A}<|tool_call_end|><|tool_calls_section_end|>',
    "deepseek v3":f'<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>function<｜tool▁sep｜>web_search\n```json\n{A}\n```<｜tool▁call▁end｜><｜tool▁calls▁end｜>',
    "deepseek v3.1":f'<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>web_search<｜tool▁sep｜>{A}<｜tool▁call▁end｜><｜tool▁calls▁end｜>',
    "dsml":'<｜DSML｜function_calls>\n<｜DSML｜invoke name="web_search">\n<｜DSML｜parameter name="query" string="true">cheap laptops</｜DSML｜parameter>\n</｜DSML｜invoke>\n</｜DSML｜function_calls>',
    "gpt-oss":f'<|channel|>commentary to=functions.web_search <|constrain|>json<|message|>{A}<|call|>',
    "gpt-oss start":f'<|start|>assistant<|channel|>commentary to=functions.web_search<|message|>{A}<|call|>',
    "granite":f'<|tool_call|>[{{"name": "web_search", "arguments": {A}}}]',
    "granite4":f'<tool_call>[{{"name": "web_search", "arguments": {A}}}]</tool_call>',
    "phi4":f'<|tool_call|>[{{"name": "web_search", "arguments": {A}}}]<|/tool_call|>',
    "cohere":f'<|START_ACTION|>[{{"tool_call_id": "0", "tool_name": "web_search", "parameters": {A}}}]<|END_ACTION|>',
    "minimax":'<minimax:tool_call>\n<invoke name="web_search">\n<parameter name="query">cheap laptops</parameter>\n</invoke>\n</minimax:tool_call>',
    "claude":'<function_calls>\n<invoke name="web_search">\n<parameter name="query">cheap laptops</parameter>\n</invoke>\n</function_calls>',
    "nemotron":f'<TOOLCALL>[{{"name": "web_search", "arguments": {A}}}]</TOOLCALL>',
    "json fence":f'```json\n{{"name": "web_search", "arguments": {A}}}\n```',
    "openai shape":f'{{"tool_calls": [{{"type": "function", "function": {{"name": "web_search", "arguments": "{{\\"query\\": \\"cheap laptops\\"}}"}}}}]}}',
    "tool tag single quote":f"<tool name='web_search'>\n{A}\n</tool>",
    "tool tag fenced":f'```xml\n<tool name="web_search">\n{A}\n</tool>\n```',
    "tool tag json fence":f'<tool name="web_search">\n```json\n{A}\n```\n</tool>',
    "lfm":'<|tool_call_start|>[web_search(query="cheap laptops")]<|tool_call_end|>',
    "inkling": '<|message_model|>web_search<|content_invoke_tool_json|>{"name":"web_search", "args":{"query":"cheap laptops"}}<|end_message|>',
    "inkling without its opening": 'web_search<|content_invoke_tool_json|>{"name":"web_search","args":{"query":"cheap laptops"}}',
    "seed":'<seed:tool_call>\n<function=web_search>\n<parameter=query>cheap laptops</parameter>\n</function>\n</seed:tool_call>',
}
WANT = [{"name": "web_search", "arguments": {"query": "cheap laptops"}}]


@pytest.mark.parametrize("before", ["", "I'll look that up.\n"])
@pytest.mark.parametrize("family", FAMILIES)
def test_the_call_runs_and_is_never_shown(family, before):
    reply = before + FAMILIES[family]
    assert runtime.parse_calls(reply) == WANT
    assert runtime.visible_text(reply).strip() == before.strip()
    screen = runtime.StreamFilter()
    shown = "".join(screen.feed(c) for c in reply) + screen.flush()
    # What has no markup is taken back out once it is known to be a call (scheduler.py).
    shown = runtime.scrub_orphan_tags(runtime.without_empty_fence(native_calls.strip(shown)))
    assert shown.strip() == before.strip()


@pytest.mark.parametrize("prose", [
    'A tool looks like {"name": "web_search", "parameters": {"query": "x"}} and then you read the result.',
    'Call it like this:\n[web_search(query="x")]\nThat returns ten links.',
    "The list is:\n[1, 2, 3]",
    'Here is the JSON:\n{"name": "Asha", "age": 4}',
    "Use `web_search` for that.",
    "```python\nprint(web_search)\n```",
])
def test_talking_about_a_call_is_not_one(prose):
    assert runtime.parse_calls(prose) == []
    assert runtime.visible_text(prose).strip() == prose


def _server(monkeypatch, chunks, end=True):
    lines = [b"data: " + json.dumps(c).encode() + b"\n" for c in chunks] + ([b"data: [DONE]\n"] if end else [])
    monkeypatch.setattr(gateway, "_open", lambda *a, **k: io.BytesIO(b"".join(lines)))
    return "".join(gateway.OpenAICompatProvider("https://x.test/v1", "k", "m").stream([{"role": "user", "content": "hi"}]))


def _delta(finish=None, **delta):
    return {"choices": [{"delta": delta, "finish_reason": finish}]}


def test_a_call_the_server_lifted_out_of_the_text_still_runs(monkeypatch):
    parts = [_delta(tool_calls=[{"index": 0, "function": {"name": "web_search", "arguments": '{"query": '}}]),
             _delta(tool_calls=[{"index": 0, "function": {"arguments": '"cheap laptops"}'}}]), _delta("tool_calls")]
    assert runtime.parse_calls(_server(monkeypatch, parts)) == WANT
    # The connection dropped in the middle of the arguments: half a call never runs.
    assert _server(monkeypatch, parts[:1], end=False) == ""


def _turn(monkeypatch, replies):
    """A chat turn against a scripted model; each reply is (thinking, text)."""
    from conftest import run_turn, wait_for_turn
    asked = []

    def fake(messages, usage=None, on_thinking=None, **_):
        asked.append(messages)
        thinking, text = replies[min(len(asked), len(replies)) - 1]
        if thinking and on_thinking:
            on_thinking(thinking)
        if text:
            yield text
    monkeypatch.setattr(gateway, "stream_completion", fake)
    conv = turns.create_conversation("t")
    wait_for_turn(run_turn(conv["id"], "Give me dinner ideas"))
    return asked, turns.get_history(conv["id"])[-1]


def test_a_reply_lost_on_the_way_is_asked_for_once_more(monkeypatch):
    asked, turn = _turn(monkeypatch, [("I should check memory first.", ""), ("", "Egg curry.")])
    assert turn["status"] == "completed" and turn["assistant_message"]["text"] == "Egg curry."
    assert len(asked) == 2 and "Your last reply was empty" in asked[1][-1]["content"]


def test_a_model_that_stays_silent_is_not_asked_for_ever(monkeypatch):
    asked, turn = _turn(monkeypatch, [("Hmm.", "")])
    assert turn["status"] == "failed" and len(asked) == 2
    # Nothing at all, not even a thought: a supplier out of quota. Asking again only costs time.
    asked, turn = _turn(monkeypatch, [("", "")])
    assert turn["status"] == "failed" and len(asked) == 1


@pytest.mark.parametrize("garbled", ['{"name"""recall_memory","args":{"query":"savings"}}',
                                     '{"name":"recall_memory">{"query":"food allergies"}}'])
def test_a_garbled_call_is_asked_for_again_and_never_shown(monkeypatch, garbled):
    asked, turn = _turn(monkeypatch, [("", garbled), ("", "Save a fifth of it.")])
    assert turn["assistant_message"]["text"] == "Save a fifth of it." and len(asked) == 2


def test_json_somebody_asked_for_is_not_a_garbled_call():
    from primnox2.kernel.scheduler import _broken_call_markup
    assert not _broken_call_markup('{"name": "Asha", "age": 4}')
    assert not _broken_call_markup('{"title": "recall_memory"}')


def test_a_model_going_round_in_its_thoughts_is_stopped(monkeypatch):
    round_ = "I should search for current specs of both phones first. Let me do a web search. The user wants a comparison. "
    given = {"n": 0}

    def endless(messages, usage=None, on_thinking=None, **_):
        given["n"] += 1
        for i in range(3000):
            on_thinking(round_)
            if i > 20 and gateway._stop_asked.get()():
                given["stopped_at"] = i
                from primnox2.models import local_slots
                raise local_slots.Abandoned()
        yield "never"
    from conftest import run_turn, wait_for_turn
    monkeypatch.setattr(gateway, "stream_completion", endless)
    conv = turns.create_conversation("t")["id"]
    wait_for_turn(run_turn(conv, "Compare two phones"))
    turn = turns.get_history(conv)[-1]
    assert turn["status"] == "failed" and "stuck repeating" in turn["error"]["message"]
    assert given["n"] == 2 and given["stopped_at"] < 200        # asked once more, then said so


def test_long_thinking_that_gets_somewhere_is_left_alone():
    from primnox2.kernel.scheduler import _repeats_itself
    assert not _repeats_itself(" ".join(f"Step {i}: the total is now {i * 37}, so compare it with {i * 41}." for i in range(400)))
    assert _repeats_itself("Let me do a web search. The user wants a comparison of two phones. " * 200)
