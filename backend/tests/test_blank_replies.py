"""Replies that arrive blank: passing the supplier over, and asking again through the request's
own tool field. And memories leaving this computer the way a chat does."""
from __future__ import annotations

import io
import json
import time
import urllib.error

import pytest
from conftest import run_turn, wait_for_turn

from primnox2.chat import turns
from primnox2.memory import agent
from primnox2.models import gateway, suppliers
from primnox2.settings import models as profiles
from primnox2.tools import registry, runtime

MODEL = "maker/some-model"


@pytest.fixture(autouse=True)
def _fresh():
    profiles._write(suppliers._KEY, {})
    yield
    profiles._write(suppliers._KEY, {})


def _reply(text="", thinking="I should look that up.", supplier="Blank Co", calls=None, tokens=40):
    delta = {"content": text, "reasoning": thinking, **({"tool_calls": calls} if calls else {})}
    lines = [{"provider": supplier, "choices": [{"delta": delta, "finish_reason": "stop"}]},
             {"provider": supplier, "choices": [], "usage": {"completion_tokens": tokens, "prompt_tokens": 9, "cost": 0}}]
    return io.BytesIO(b"".join(b"data: " + json.dumps(x).encode() + b"\n" for x in lines) + b"data: [DONE]\n")


def _serve(monkeypatch, *replies, base="https://openrouter.ai/api/v1", model=MODEL):
    """Answers each request in turn; returns the bodies it was sent."""
    sent = []

    def open_(req, **_):
        sent.append(json.loads(req.data))
        reply = replies[min(len(sent), len(replies)) - 1]
        if isinstance(reply, int):
            raise urllib.error.HTTPError(req.full_url, reply, "no", {}, io.BytesIO(b"{}"))
        return io.BytesIO(reply.getvalue())
    monkeypatch.setattr(gateway, "_open", open_)
    provider = gateway.OpenAICompatProvider(base, "k", model)
    monkeypatch.setattr(gateway.routing, "chain", lambda *a, **k: [gateway.routing.Candidate("active", provider, model)])
    return sent, provider


def _ask(provider):
    return "".join(provider.stream([{"role": "user", "content": "hi"}]))


def test_a_supplier_that_sends_blanks_is_passed_over_then_forgiven(monkeypatch):
    sent, provider = _serve(monkeypatch, _reply(supplier="Blank Co"), _reply("Hello.", supplier="Good Co"))
    assert _ask(provider) == ""
    assert "provider" not in sent[0]
    assert _ask(provider) == "Hello."
    assert sent[1]["provider"] == {"ignore": ["blank-co"]}
    seen = profiles._read(suppliers._KEY, {})
    seen[MODEL]["blank-co"] = [time.time() - 3600]                        # once, an hour ago: forgiven
    profiles._write(suppliers._KEY, seen)
    assert suppliers.to_skip(MODEL) == []
    seen[MODEL]["blank-co"] = [time.time() - 7200, time.time() - 3600]    # twice this week: not
    profiles._write(suppliers._KEY, seen)
    assert suppliers.to_skip(MODEL) == ["blank-co"]
    assert suppliers.to_skip("maker/other") == []


def test_deepseek_starts_without_the_three_that_sent_blanks():
    for name in ("deepseek/deepseek-v4.1-flash-1214", "deepseek/deepseek-v4.1-flash"):
        assert set(suppliers.to_skip(name)) == {"relace", "pearl-research", "sail-research"}
    for n in range(9):
        suppliers.blank("deepseek/deepseek-v4.1-flash-1214", f"Company {n}")
        time.sleep(0.002)
    skipped = suppliers.to_skip("deepseek/deepseek-v4.1-flash-1214")
    assert len(skipped) == suppliers.MOST and skipped[0] == "company-8"


def test_openrouters_own_short_names_are_used():
    assert [suppliers._slug(n) for n in ("Sail Research", "InferenceNet", "Moonshot AI", "Io Net", "")] == [
        "sail-research", "inference-net", "moonshotai", "io-net", ""]


@pytest.mark.parametrize("reply", [_reply("Hello."), _reply(tokens=0),
                                   _reply(calls=[{"index": 0, "function": {"name": "web_search", "arguments": "{}"}}])])
def test_a_reply_with_something_in_it_is_nobodys_fault(monkeypatch, reply):
    _, provider = _serve(monkeypatch, reply)
    _ask(provider)
    assert suppliers.to_skip(MODEL) == []


def test_only_openrouter_is_told_about_suppliers(monkeypatch):
    sent, provider = _serve(monkeypatch, _reply("Hi."), base="https://api.example.com/v1", model="deepseek/deepseek-v4.1-flash")
    _ask(provider)
    assert "provider" not in sent[0]


def test_when_nobody_is_left_it_asks_without_passing_anyone_over(monkeypatch):
    sent, provider = _serve(monkeypatch, 404, _reply("Hi."), model="deepseek/deepseek-v4.1-flash")
    assert _ask(provider) == "Hi."
    assert "provider" in sent[0] and "provider" not in sent[1]


def test_the_second_try_offers_the_tools_in_the_request(monkeypatch):
    call = [{"index": 0, "function": {"name": "recall_memory", "arguments": '{"query": "food"}'}}]
    sent, _ = _serve(monkeypatch, _reply(), _reply(calls=call), _reply("Egg curry."))
    conv = turns.create_conversation("t")["id"]
    wait_for_turn(run_turn(conv, "Give me dinner ideas with eggs"))
    turn = turns.get_history(conv)[-1]
    assert turn["status"] == "completed" and turn["assistant_message"]["text"] == "Egg curry."
    assert ["tools" in s for s in sent] == [False, True, False]
    offered = {t["function"]["name"]: t["function"] for t in sent[1]["tools"]}
    assert "recall_memory" in offered and offered["recall_memory"]["parameters"]["required"] == [
        k for k, p in registry.get("recall_memory").parameters.items() if p.get("required")]
    assert sent[1]["provider"] == {"ignore": ["blank-co"]}


def test_a_server_that_refuses_tools_is_asked_without_them(monkeypatch):
    sent, provider = _serve(monkeypatch, 400, _reply("Hi."))
    with gateway.offering([{"type": "function", "function": {"name": "x", "parameters": {"type": "object"}}}]):
        assert _ask(provider) == "Hi."
    assert "tools" in sent[0] and "tools" not in sent[1]


def test_every_described_tool_becomes_a_valid_schema():
    prompt = runtime.system_prompt()
    schemas = runtime.schemas_in(prompt)
    assert len(schemas) > 20 and json.dumps(schemas)
    for s in schemas:
        for p in s["function"]["parameters"]["properties"].values():
            assert p["type"] in ("string", "integer", "number", "boolean", "array", "object")
            assert p["type"] != "array" or "items" in p


# ── memories ─────────────────────────────────────────────────────────────────
class _Session:
    to_original = {"§NAME_1§": "Asha"}

    def scrub(self, text):
        return text.replace("Asha", "§NAME_1§")

    def rehydrate(self, text):
        return text.replace("§NAME_1§", "Asha")


def test_memories_leave_this_computer_without_the_names_in_them(monkeypatch):
    def scrub(messages):
        s = _Session()
        return s, [{**m, "content": s.scrub(m["content"])} for m in messages]
    monkeypatch.setattr(gateway, "_scrub_outbound", scrub)
    seen = {}

    def send(body):
        seen.update(body)
        return {"choices": [{"message": {"content": "Filed §NAME_1§.", "tool_calls": [
            {"id": "c", "function": {"name": "new_folder", "arguments": '{"name": "§NAME_1§", "aliases": ["sis §NAME_1§"]}'}}]}}]}
    earlier = {"role": "assistant", "content": "", "tool_calls": [
        {"id": "b", "type": "function", "function": {"name": "search_memory", "arguments": '{"query": "Asha"}'}}]}
    reply = agent._off_device({"messages": [{"role": "user", "content": 'New memory: "Asha is my sister"'}, earlier]}, send)
    assert "Asha" not in json.dumps(seen, ensure_ascii=False) and "§NAME_1§" in json.dumps(seen, ensure_ascii=False)
    message = reply["choices"][0]["message"]
    assert message["content"] == "Filed Asha."
    assert json.loads(message["tool_calls"][0]["function"]["arguments"]) == {"name": "Asha", "aliases": ["sis Asha"]}


def test_a_model_on_this_computer_is_sent_memories_as_they_are(monkeypatch):
    monkeypatch.setattr(gateway, "active_provider", lambda: (gateway.OpenAICompatProvider("http://127.0.0.1:1/v1", "", "m"), "m"))
    monkeypatch.setattr(gateway, "_scrub_outbound", lambda m: pytest.fail("nothing leaves, so nothing is hidden"))
    monkeypatch.setattr(agent, "_send_active", lambda body: body)
    assert agent._post_active({"messages": [{"role": "user", "content": "Asha"}]})["messages"][0]["content"] == "Asha"


def test_with_the_mirror_off_memories_go_as_they_are(monkeypatch):
    """The person's own switch, the same one chat has (asked for 2026-12-17)."""
    from primnox2.settings import service as settings_service
    real = settings_service.get
    monkeypatch.setattr(settings_service, "get",
                        lambda key, *a: "off" if key == "privacy.mirror_enabled" else real(key, *a))
    body = {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "Asha lives at 12 Park Road"}]}
    assert agent._off_device(body, lambda b: {"sent": b})["sent"] == body


def test_a_lesson_stopped_by_the_daily_limit_says_only_that(monkeypatch):
    from primnox2.models import oneshot, spend

    def stopped(*_a, **_k):
        raise spend.LimitReached("Today's limit is used up.")
    monkeypatch.setattr(gateway, "active_provider", lambda: (gateway.OpenAICompatProvider("https://api.example.com/v1", "k", "m"), "m"))
    monkeypatch.setattr(gateway, "stream_completion", stopped)
    got = oneshot.complete_json_any([{"role": "user", "content": "x"}], {"type": "object"}, max_tokens=10)
    assert got.error == "Today's limit is used up."


def test_a_blank_structured_reply_is_asked_again_as_it_was(monkeypatch):
    from primnox2.models import oneshot
    sent, _ = _serve(monkeypatch, _reply(), _reply('{"a": 1}'))
    monkeypatch.setattr(gateway, "active_provider", lambda: (gateway.OpenAICompatProvider("https://openrouter.ai/api/v1", "k", MODEL), MODEL))
    got = oneshot.complete_json_any([{"role": "user", "content": "x"}], {"type": "object"}, max_tokens=10)
    assert got.data == {"a": 1}
    assert sent[0]["messages"] == sent[1]["messages"]          # no empty assistant message between
    assert sent[1]["provider"] == {"ignore": ["blank-co"]}


def test_a_structured_failure_is_told_in_the_chats_words(monkeypatch):
    from primnox2.models import oneshot

    def refuse(*_a, **_k):
        raise RuntimeError("HTTP Error 401: Unauthorized <urlopen blah>")
    monkeypatch.setattr(gateway, "active_provider", lambda: (gateway.OpenAICompatProvider("https://api.example.com/v1", "k", "m"), "m"))
    monkeypatch.setattr(gateway, "stream_completion", refuse)
    got = oneshot.complete_json_any([{"role": "user", "content": "x"}], {"type": "object"}, max_tokens=10)
    assert got.unanswered == "error" and "urlopen" not in got.error and got.error.endswith(".")
