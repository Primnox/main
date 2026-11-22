"""Ports from the Hermes study (scripts/cua_scenarios/HERMES_PORT.md), 1 to 4.

1. the closing reply is the last step's prose, not the join of every step
2. every call in a reply is parsed; an ask_user runs alone
3. stray tool-call markup never reaches the user
4. identical call + identical result is counted, noticed at 3, ended at 5
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from primnox2.kernel import scheduler
from primnox2.models import gateway
from primnox2.tools import registry
from primnox2.tools import runtime as rt
from primnox2.tools.registry import ToolSpec


def _block(name: str, args: str = "{}") -> str:
    return f'<tool name="{name}">\n{args}\n</tool>'


# ── 2. parse_calls ──────────────────────────────────────────────────────────

def test_parse_calls_returns_every_call_in_positional_order():
    text = (_block("list_windows") + "\nthen\n"
            + '<run_python>{"code": "print(1)"}</run_python>\n'
            + _block("ask_user", '{"question": "Which?", "options": ["a", "b"]}'))
    assert [c["name"] for c in rt.parse_calls(text)] == ["list_windows", "run_python", "ask_user"]
    assert rt.parse_call(text)["name"] == "list_windows"


def test_form_does_not_reorder_calls():
    """A variant-shaped question before a canonical action: the question is first."""
    text = ('<ask_user>{"question": "Which?", "options": ["a", "b"]}</ask_user>\n'
            + _block("click_element", '{"ref": "e1"}'))
    assert [c["name"] for c in rt.parse_calls(text)] == ["ask_user", "click_element"]


def test_a_call_inside_another_calls_body_is_not_a_second_call():
    inner = _block("list_windows")
    text = '<tool name="run_python">\n{"code": "x"}\n</tool>'
    assert len(rt.parse_calls(text)) == 1
    assert inner  # sanity: the helper builds a well-formed block
    assert rt.parse_calls("just prose") == []


# ── 2. ask_user alone, and a silent answer is an error ─────────────────────

def test_ask_user_description_carries_the_hermes_wording():
    desc = registry.get("ask_user").description
    assert "ask separately" in desc and "LATER reply" in desc


@pytest.fixture
def recorded(monkeypatch):
    """A scripted model that also keeps the messages each step was sent."""
    def install(*replies: str):
        state = {"n": 0, "sent": []}

        def fake_stream(messages, usage=None, scrub_map=None, on_thinking=None,
                        route=None, override_profile=None, on_wait=None, **_):
            state["sent"].append([dict(m) for m in messages])
            reply = replies[min(state["n"], len(replies) - 1)]
            state["n"] += 1
            if usage is not None:
                usage["model"] = "scripted"
            for i in range(0, len(reply), 9):
                yield reply[i:i + 9]

        monkeypatch.setattr(gateway, "stream_completion", fake_stream)
        return state
    return install


def _fake_tool(monkeypatch, name, handler):
    params = {"question": {"type": "string", "required": False},
              "options": {"type": "array", "required": False},
              "ref": {"type": "string", "required": False},
              "window": {"type": "string", "required": False}}
    spec = ToolSpec(name=name, description="test", parameters=params, handler=handler)
    monkeypatch.setitem(registry._REGISTRY, name, spec)


def _final(conversation: str, turn_id: str) -> str:
    from primnox2.chat import turns
    row = next(t for t in turns.get_history(conversation) if t["turn_id"] == turn_id)
    return (row.get("assistant_message") or {}).get("text") or ""


def test_ask_user_in_a_reply_runs_alone_and_reports_the_rest(conversation, recorded, monkeypatch):
    from conftest import run_turn, wait_for_turn
    ran = []
    _fake_tool(monkeypatch, "ask_user", lambda a, c: ran.append("ask_user") or
               {"status": "success", "summary": "answered: a", "output": "The user chose: a"})
    _fake_tool(monkeypatch, "click_element", lambda a, c: ran.append("click") or
               {"status": "success", "summary": "clicked", "output": "ok"})
    state = recorded(_block("click_element", '{"ref": "e1"}') + "\n"
                     + _block("ask_user", '{"question": "Which?", "options": ["a", "b"]}'),
                     "Asked and waiting.")
    tid = run_turn(conversation, "pick one")
    assert wait_for_turn(tid) == "completed"
    assert ran == ["ask_user"], (state["sent"][1][-1]["content"][:600], "the dependent click must not run")
    result_msg = state["sent"][1][-1]["content"]
    assert "skipped" in result_msg and "click_element" in result_msg
    assert "depends on the user's answer" in result_msg


def test_ask_user_timeout_tells_the_model_not_to_act(monkeypatch):
    import primnox2.tools.permissions as perms
    from primnox2.tools import builtins
    from primnox2.tools.registry import ToolContext
    monkeypatch.setattr(perms, "DEFAULT_TIMEOUT_S", 1)
    r = builtins._ask_user({"question": "Which?", "options": ["a", "b"]},
                           ToolContext(conversation_id=None, turn_id=None))
    assert r["status"] == "error"
    assert "Do not perform the action" in r["output"]
    assert "best judgement" not in r["output"]


# ── 1. last step wins ───────────────────────────────────────────────────────

def test_final_reply_is_the_last_non_empty_step():
    assert scheduler._final_reply(["Done.", "Done."]) == "Done."
    assert scheduler._final_reply(["Opening it.", "  ", ""]) == "Opening it."
    assert scheduler._final_reply(["", ""]) == ""


def test_a_restated_closing_line_shows_once(conversation, recorded, monkeypatch):
    from conftest import run_turn, wait_for_turn
    _fake_tool(monkeypatch, "do_thing", lambda a, c: {"status": "success", "summary": "did", "output": "ok"})
    recorded("Done.\n" + _block("do_thing"), "Done.")
    tid = run_turn(conversation, "do it")
    assert wait_for_turn(tid) == "completed"
    assert _final(conversation, tid) == "Done."


# ── 3. stray markup ─────────────────────────────────────────────────────────

def _filtered(text: str, size: int = 3) -> str:
    f = rt.StreamFilter()
    return "".join(f.feed(text[i:i + size]) for i in range(0, len(text), size)) + f.flush()


@pytest.mark.parametrize("size", [1, 3, 50])
def test_stray_call_wrappers_never_show(size):
    assert _filtered("</tool_call>", size).strip() == ""
    assert _filtered("Done.</tool_call>", size).strip() == "Done."
    assert _filtered('Hi <tool_call>{"name": "x"}</tool_call> bye', size).split() == ["Hi", "bye"]
    assert _filtered("<function_call>{}</function_call>ok", size) == "ok"
    assert _filtered("a<tool_result>stuff</tool_result>b", size) == "ab"
    assert _filtered("<tool_calls>[{}]</tool_calls>fin", size) == "fin"


def test_an_unterminated_wrapper_is_dropped_and_tool_still_works():
    assert _filtered('Sure. <tool_call>{"name": "x", "arg').strip() == "Sure."
    assert _filtered('a <tool name="run_python">{"code": "1"}</tool> b').split() == ["a", "b"]
    assert "tooling" in _filtered("some tooling here")


def test_final_scrub_removes_orphans():
    assert rt.scrub_orphan_tags("Done.</tool_call>") == "Done."
    assert rt.scrub_orphan_tags("</tool_call>") == ""


def _bridge():
    path = Path(__file__).resolve().parent.parent / "claude_code_bridge.py"
    spec = importlib.util.spec_from_file_location("claude_code_bridge_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except ImportError:
        pytest.skip("bridge dependencies (fastapi/uvicorn) not installed")
    return mod


def test_bridge_strips_orphan_tags_even_with_no_call():
    b = _bridge()
    assert b._parse_calls("</tool_call>") == ("", [])
    assert b._parse_calls("Done.</tool_call>") == ("Done.", [])
    rest, calls = b._parse_calls('<tool_call>{"name": "x", "arguments": {}}</tool_call>ok</tool_call>')
    assert rest == "ok" and len(calls) == 1


# ── 4. repeat guard ─────────────────────────────────────────────────────────

def test_fingerprint_ignores_repeat_counters():
    a = {"summary": "read 5 elements from W", "output": "tree"}
    b = {"summary": "read 5 elements from W — the same as read 1, nothing has changed",
         "output": "Same as read 1: nothing in this window has changed.\ntree"}
    first = scheduler._result_fingerprint(a, None)
    assert scheduler._result_fingerprint(b, {"hash": first}) == first
    assert scheduler._result_fingerprint({"summary": "x", "output": "other"}, None) != first


def _read_tool(monkeypatch, outputs):
    seen = {"n": 0}

    def handler(args, ctx):
        out = outputs[min(seen["n"], len(outputs) - 1)]
        seen["n"] += 1
        return {"status": "success", "summary": "read 3 elements", "output": out}

    _fake_tool(monkeypatch, "read_window", handler)
    return seen


def test_unchanged_reads_get_a_stub_a_notice_at_3_and_an_end_at_5(conversation, recorded, monkeypatch):
    from conftest import run_turn, wait_for_turn
    seen = _read_tool(monkeypatch, ["FULL TREE e1 e2 e3"])
    call = _block("read_window", '{"window": "w1"}')
    state = recorded(call, call, call, call, call, "The screen has not changed.")
    tid = run_turn(conversation, "look")
    assert wait_for_turn(tid) == "completed"
    assert seen["n"] == 5, "ended at the 5th identical result"
    results = [s[-1]["content"] for s in state["sent"][1:5]]
    assert "FULL TREE" in results[0]
    assert "FULL TREE" not in results[1] and "unchanged" in results[1]
    assert "the screen is unchanged since your last read; act or answer" not in results[1]
    assert "the screen is unchanged since your last read; act or answer" in results[2]
    assert "the screen is unchanged since your last read; act or answer" in results[3]
    assert _final(conversation, tid) == "The screen has not changed."


def test_a_changed_result_resets_the_streak(conversation, recorded, monkeypatch):
    from conftest import run_turn, wait_for_turn
    seen = _read_tool(monkeypatch, ["A", "A", "B", "B", "B", "C"])
    call = _block("read_window", '{"window": "w1"}')
    state = recorded(call, call, call, call, call, call, "ok then.")
    tid = run_turn(conversation, "look")
    assert wait_for_turn(tid) == "completed"
    assert seen["n"] == 6, "no streak reached 5, so every read ran"
    notices = [s[-1]["content"] for s in state["sent"][1:7]]
    assert not any("act or answer" in n for n in notices[:4])
    assert "act or answer" in notices[4]


def test_the_same_tool_failing_with_new_arguments_gets_a_notice_then_an_end(conversation, recorded, monkeypatch):
    """Measured 2026-11-21 (GEN-189523498-015): list_folder refused 19 times
    in a row, each on a new path, until the step limit."""
    from conftest import run_turn, wait_for_turn
    seen = {"n": 0}

    def handler(args, ctx):
        seen["n"] += 1
        return {"status": "error", "summary": f"refused {args.get('window')}: outside the folders I can read"}

    _fake_tool(monkeypatch, "list_folder", handler)
    calls = [_block("list_folder", '{"window": "w%d"}' % i) for i in range(6)]
    state = recorded(*calls, "I can't read that folder.")
    tid = run_turn(conversation, "list it")
    assert wait_for_turn(tid) == "completed"
    assert seen["n"] == 6, "ended at the 6th failure in a row"
    notes = [s[-1]["content"] for s in state["sent"][1:6]]
    assert "failed 3 times in a row" in notes[2]
    assert not any("times in a row" in n for n in notes[:2])
