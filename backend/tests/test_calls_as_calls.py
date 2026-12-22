"""A Code request's steps are sent back to a hosted model as calls, not as text in our own form.

2026-12-22: the model saw one way of calling in its history and used another itself, and mixed them
(62 of 2,259 calls had the end of a JSON object in the command)."""
from __future__ import annotations

import json
import urllib.error

import pytest

from primnox2.coding import sessions
from primnox2.models import gateway, or_catalogue, suppliers
from primnox2.tools import runtime
from test_blank_replies import _code_turn, _reply, _serve


def _call(n, name, **args):
    return {"index": n, "function": {"name": name, "arguments": json.dumps(args)}}


@pytest.fixture(autouse=True)
def forget():
    from primnox2.settings import models as profiles
    yield
    profiles._write(suppliers._KEY, {})
    or_catalogue._prices.clear()


def _step(body, name):
    """(the message that made the call to `name`, its answer)."""
    for m in body["messages"]:
        for c in m.get("tool_calls") or ():
            if c["function"]["name"] == name:
                return m, next(x for x in body["messages"] if x.get("tool_call_id") == c["id"])
    raise AssertionError(f"no call to {name}: {body['messages'][1:]}")


def test_each_call_gets_its_own_answer_and_the_thinking_stays_with_it(monkeypatch, tmp_path):
    (tmp_path / "a.py").write_text("alpha = 1\n")
    (tmp_path / "b.py").write_text("beta = 2\n")
    two = [_call(0, "code_read", path="a.py"), _call(1, "code_read", path="b.py")]
    sent, _turn = _code_turn(monkeypatch, tmp_path, _reply("Reading both.", thinking="alpha matters", calls=two), _reply("Done.", thinking=""))
    made, first = _step(sent[1], "code_read")
    assert made["content"] == "Reading both." and made["reasoning"] == "alpha matters" and len(made["tool_calls"]) == 2
    assert json.loads(made["tool_calls"][1]["function"]["arguments"]) == {"path": "b.py"}
    answers = [m for m in sent[1]["messages"] if m["role"] == "tool"]
    assert "alpha = 1" in first["content"] and "beta" not in first["content"] and "beta = 2" in answers[1]["content"]
    text = json.dumps(sent[1])
    assert '<tool name=' not in text and not any(f'"{k}"' in text for k in ("results", "after", "thinking"))


def test_a_step_already_sent_is_never_written_differently(monkeypatch, tmp_path):
    """What a provider cached is only read back while the beginning is the same, byte for byte."""
    (tmp_path / "a.py").write_text("x = 1\n")
    steps = [_reply("", thinking=f"step {n}", calls=[_call(0, "code_search", pattern=f"x{n}?")]) for n in range(3)]
    sent, _turn = _code_turn(monkeypatch, tmp_path, *steps, _reply("Done.", thinking=""))
    for before, after in zip(sent, sent[1:]):
        assert after["messages"][:len(before["messages"])] == before["messages"] and before["tools"] == after["tools"]


def test_a_call_that_was_not_run_is_answered_too(monkeypatch, tmp_path):
    both = [_call(0, "code_run", command="echo hi"), _call(1, "code_write", path="b.txt", content="b")]
    monkeypatch.setattr(runtime, "execute", lambda name, args, ctx: {"status": "success", "summary": "ok", "output": "ok"})
    sent, _turn = _code_turn(monkeypatch, tmp_path, _reply("", thinking="", calls=both), _reply("Done.", thinking=""))
    assert _step(sent[1], "code_write")[1]["content"].startswith("Not run.")


def test_the_prompt_teaches_no_second_way_to_call(monkeypatch, tmp_path):
    sent, _turn = _code_turn(monkeypatch, tmp_path, _reply("Hi.", thinking=""))
    prompt = sent[0]["messages"][0]["content"]
    assert "<tool" not in prompt and "</tool>" not in prompt and "call them as functions" in prompt
    for kept in ("Never state a computed result", "Do not invent:", "read_skill", "This is a Code session"):
        assert kept in prompt


def test_a_model_that_refuses_the_tools_gets_our_form(monkeypatch, tmp_path):
    (tmp_path / "a.py").write_text("alpha = 1\n")
    read = '<tool name="code_read">\n{"path": "a.py"}\n</tool>'
    sent, turn = _code_turn(monkeypatch, tmp_path, 400, _reply(read, thinking=""), 400, _reply("Done.", thinking=""))
    last = sent[-1]
    assert "tools" not in last and '<tool name="code_read">' in last["messages"][-2]["content"]
    assert last["messages"][-1]["role"] == "user" and "alpha = 1" in last["messages"][-1]["content"]
    assert "reply with exactly this block" in last["messages"][0]["content"] and turn["assistant_message"]["text"] == "Done."


def test_a_chat_is_sent_as_it_was(monkeypatch):
    assert gateway.step_record([({"name": "x", "arguments": {}}, "y")]) == ({}, {})


# ── The repeat guard ─────────────────────────────────────────────────────────

def test_an_edit_sent_again_does_not_stop_what_came_with_it(monkeypatch, tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    edit = _call(0, "code_edit", path="a.py", old_text="x = 1", new_text="x = 2")
    again = [edit, _call(1, "code_read", path="a.py")]
    sent, turn = _code_turn(monkeypatch, tmp_path, _reply("", thinking="", calls=[edit]), *[_reply("", thinking="", calls=again)] * 3,
                            _reply("Done.", thinking=""))
    assert turn["assistant_message"]["text"] == "Done." and not [b for b in turn["assistant_message"]["blocks"] if b["type"] == "notice"]
    answers = [m["content"] for m in sent[-1]["messages"] if m["role"] == "tool"][-2:]
    assert "already ran" in answers[0] and "x = 2" in answers[1]


def test_many_calls_with_nothing_changed_ask_for_a_second_look(monkeypatch, tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    looks = [_reply("", thinking="", calls=[_call(0, "code_search", pattern=f"p{n}")]) for n in range(31)]
    sent, _turn = _code_turn(monkeypatch, tmp_path, *looks, _reply("Done.", thinking=""))
    said = [n for n, body in enumerate(sent) if "read the request again" in str(body["messages"][-1]["content"])]
    assert said == [30]
    edited = [*looks[:20], _reply("", thinking="", calls=[_call(0, "code_edit", path="a.py", old_text="x = 1", new_text="x = 2")]), *looks[20:]]
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "a.py").write_text("x = 1\n")
    sent, _turn = _code_turn(monkeypatch, tmp_path / "b", *edited, _reply("Done.", thinking=""))
    assert not any("read the request again" in str(body["messages"][-1]["content"]) for body in sent)


# ── A quick company, at about the usual price ────────────────────────────────

def _priced(*pairs):
    return [{"pricing": {"prompt": str(a / 1e6), "completion": str(b / 1e6)}} for a, b in pairs]


def test_the_usual_price_is_the_middle_one_and_a_quarter():
    assert or_catalogue._absorb_prices(_priced((0.02, 0.1), (0.1, 0.4), (0.9, 3.6))) == (0.125, 0.5)
    assert or_catalogue._absorb_prices(_priced((0.1, 0.4), (0.1, 0.4))) is None                # nobody to choose between
    assert or_catalogue._absorb_prices([{"pricing": {}}, None, {}, *_priced((0, 0))]) is None


@pytest.mark.parametrize("speed,asked", [
    ("1", {"sort": "throughput", "max_price": {"prompt": 0.125, "completion": 0.5}}), ("2", {"sort": "throughput"}), ("0", {})])
def test_code_asks_for_a_quick_company(monkeypatch, tmp_path, speed, asked):
    monkeypatch.setattr(or_catalogue, "usual_price", lambda model: (0.125, 0.5))
    monkeypatch.setenv("PRIMNOX2_MODELS_SPEED", speed)
    sent, _turn = _code_turn(monkeypatch, tmp_path, _reply("Hi.", thinking=""))
    assert {k: v for k, v in (sent[0].get("provider") or {}).items() if k != "ignore"} == asked
    sent, provider = _serve(monkeypatch, _reply("Hi."))
    list(provider.stream([{"role": "user", "content": "hi"}]))
    assert "sort" not in (sent[0].get("provider") or {})                                       # not a chat


def test_with_nobody_that_quick_the_tools_are_kept(monkeypatch, tmp_path):
    monkeypatch.setattr(or_catalogue, "usual_price", lambda model: (0.1, 0.1))
    sent, turn = _code_turn(monkeypatch, tmp_path, 404, _reply("Hi.", thinking=""))
    assert "provider" in sent[0] and "provider" not in sent[1] and sent[1]["tools"] and turn["assistant_message"]["text"] == "Hi."


def test_prices_are_never_waited_for(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_OPENROUTER_CATALOGUE", "1")
    asked = []
    monkeypatch.setattr(or_catalogue, "_fetch_prices", asked.append)
    assert or_catalogue.usual_price("maker/model-1") is None and or_catalogue.usual_price("../../etc") is None
    import time
    time.sleep(0.2)
    assert asked == ["maker/model-1"]
    or_catalogue._asking.clear()


# ── What is said about a step that was cut ───────────────────────────────────

def _cut(**kw):
    import io
    return io.BytesIO(_reply(**kw).getvalue().replace(b'"finish_reason": "stop"', b'"finish_reason": "length"'))


def test_only_the_last_step_cut_short_is_told(monkeypatch, tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    read = [_call(0, "code_read", path="a.py")]
    codes = lambda turn: [b.get("code") for b in turn["assistant_message"]["blocks"] if b["type"] == "notice"]   # noqa: E731
    _sent, turn = _code_turn(monkeypatch, tmp_path, _cut(thinking="", calls=read), _reply("All of it.", thinking=""))
    assert codes(turn) == [] and "cut_off_why" not in json.dumps(turn)
    (tmp_path / "b").mkdir()
    _sent, turn = _code_turn(monkeypatch, tmp_path / "b", _cut(text="Only the beg", thinking=""))
    assert codes(turn) == ["reply_cut_off"]


def test_the_second_look_sends_for_other_eyes(monkeypatch, tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    looks = [_reply("", thinking="", calls=[_call(0, "code_search", pattern=f"p{n}")]) for n in range(61)]
    sent, _turn = _code_turn(monkeypatch, tmp_path, *looks, _reply("Done.", thinking=""))
    last = [str(body["messages"][-1]["content"]) for body in sent]
    assert "public functions" in last[30] and "code_agent" not in last[30] and "code_agent" in last[60]
