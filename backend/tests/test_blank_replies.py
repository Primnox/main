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
    # Every step, the first too, since 2026-12-21: a cloud model calls natively
    # by default, not only on the retry after a blank (gateway.offering).
    assert ["tools" in s for s in sent] == [True, True, True]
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


def _tool(query):
    return [{"index": 0, "function": {"name": "recall_memory", "arguments": json.dumps({"query": query})}}]


def test_a_long_job_survives_a_blank_between_every_step(monkeypatch):
    """Two blanks in the whole turn ended a Code job at step 12, however much ran between them."""
    steps = [r for i in range(6) for r in (_reply(), _reply(calls=_tool(f"food {i}")))]
    sent, _ = _serve(monkeypatch, *steps, _reply(), _reply("All done."))
    conv = turns.create_conversation("t")["id"]
    wait_for_turn(run_turn(conv, "Look through everything you know about my food"))
    turn = turns.get_history(conv)[-1]
    assert turn["status"] == "completed" and turn["assistant_message"]["text"] == "All done."
    assert all("tools" in s for s in sent)          # native from the first step (2026-12-21)


def test_a_model_silent_three_times_in_a_row_is_given_up_on(monkeypatch):
    sent, _ = _serve(monkeypatch, _reply(calls=_tool("food")), _reply())
    conv = turns.create_conversation("t")["id"]
    wait_for_turn(run_turn(conv, "Look through what you know about my food"))
    assert turns.get_history(conv)[-1]["status"] == "failed"
    assert len(sent) == 5                                  # the call, the blank, and three more tries


def test_a_blank_that_says_it_was_a_tool_call_counts_against_the_supplier(monkeypatch):
    raw = _reply().getvalue().replace(b'"finish_reason": "stop"', b'"finish_reason": "tool_calls"')
    _, provider = _serve(monkeypatch, io.BytesIO(raw))
    assert _ask(provider) == ""
    assert suppliers.to_skip(MODEL) == ["blank-co"]


def test_a_call_that_broke_off_is_called_that(monkeypatch):
    sent, _ = _serve(monkeypatch, _reply(calls=_tool("food")), _reply('<tool name="recall_memory">\n{"query": "fo', supplier="Good Co"), _reply("Done."))
    conv = turns.create_conversation("t")["id"]
    wait_for_turn(run_turn(conv, "Look through what you know about my food"))
    asked_again = " ".join(str(m["content"]) for m in sent[2]["messages"][-2:])
    assert "broke off before its end" in asked_again or "unfinished" in asked_again.lower() or "could not be read" in asked_again.lower(), asked_again[:400]


# ── planning that never becomes work, and slow replies (2026-12-17) ──────────
def _code_turn(monkeypatch, tmp_path, *replies):
    from primnox2.coding import sessions
    sent, _ = _serve(monkeypatch, *replies)
    conv = sessions.create(str(tmp_path), "auto")["id"]
    wait_for_turn(run_turn(conv, "Build the app"), timeout=240)
    return sent, turns.get_history(conv)[-1]


def _planning(chars):
    """A reply that only thinks, in many pieces, for `chars` characters."""
    pieces = [{"provider": "Good Co", "choices": [{"delta": {"reasoning": f"Then file {n} holds part {n * 7} of it. "}}]} for n in range(chars // 30)]
    return io.BytesIO(b"".join(b"data: " + json.dumps(p).encode() + b"\n" for p in pieces) + _reply("Too late.", thinking="").getvalue())


def test_a_code_session_that_only_plans_is_told_to_act(monkeypatch, tmp_path):
    write = [{"index": 0, "function": {"name": "code_write", "arguments": json.dumps({"path": "a.txt", "content": "hello"})}}]
    sent, turn = _code_turn(monkeypatch, tmp_path, _planning(120_000), _reply(calls=write), _reply("Wrote it."))
    assert (tmp_path / "a.txt").read_text() == "hello"
    assert turn["status"] == "completed" and turn["assistant_message"]["text"] == "Wrote it."
    # The step it was sent back to thinks as little as it can, and only until it has written something.
    assert [b.get("reasoning_effort") for b in sent] == [None, "low", None]
    told = sent[1]["messages"][-1]["content"]
    assert "Act now" in told and "The end of your planning" in told and "Build the app" in told


def _writing(text, piece=500):
    """A reply that is one code_write call, `text` its content, arriving in pieces."""
    args = json.dumps({"path": "long.txt", "content": text})
    calls = [{"index": 0, "function": {"name": "code_write", "arguments": args[:piece]}}]
    pieces = [{"choices": [{"delta": {"tool_calls": calls}}]}]
    pieces += [{"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": args[i:i + piece]}}]}}]}
               for i in range(piece, len(args), piece)]
    return io.BytesIO(b"".join(b"data: " + json.dumps(p).encode() + b"\n" for p in pieces) + _reply("", thinking="").getvalue())


@pytest.mark.parametrize("text", ["SELECT DISTINCT a FROM x UNION ALL SELECT DISTINCT a FROM y GROUP BY a, 3;\n" * 2_000,
                                  "".join(f"case {n}: {n * 7919 % 10_007}\n" for n in range(20_000 * 3))])
def test_a_call_that_never_ends_is_stopped_and_told_to_be_short(monkeypatch, tmp_path, text):
    """2026-12-22: one command reached 409,306 characters, and a test file 27,857 lines."""
    sent, turn = _code_turn(monkeypatch, tmp_path, _writing(text), _reply("Short this time.", thinking=""))
    assert not (tmp_path / "long.txt").exists() and turn["assistant_message"]["text"] == "Short this time."
    assert "not coming to an end" in sent[1]["messages"][-1]["content"]


def test_a_long_file_that_does_end_is_written(monkeypatch, tmp_path):
    """An illustrated page is this long, and one was stopped at 120,426 characters."""
    text = "".join(f"def f{n}(x):\n    return x + {n * 31}\n\n\n" for n in range(5_500))
    assert 200_000 < len(text) < 280_000
    _code_turn(monkeypatch, tmp_path, _writing(text), _reply("Written.", thinking=""))
    assert (tmp_path / "long.txt").read_text() == text


def test_code_leaves_a_hosted_model_its_own_temperature(monkeypatch, tmp_path):
    sent, _turn = _code_turn(monkeypatch, tmp_path, _reply("Hi.", thinking=""))
    assert "temperature" not in sent[0]
    monkeypatch.setenv("PRIMNOX2_MODELS_TEMPERATURE", "0.4")          # the person's own choice
    (tmp_path / "b").mkdir()
    sent, _turn = _code_turn(monkeypatch, tmp_path / "b", _reply("Hi.", thinking=""))
    assert sent[0]["temperature"] == 0.4
    monkeypatch.delenv("PRIMNOX2_MODELS_TEMPERATURE")
    sent, provider = _serve(monkeypatch, _reply("Hi."))
    _ask(provider)
    assert sent[0]["temperature"] == 0


def test_a_code_session_may_think_for_a_while(monkeypatch, tmp_path):
    sent, turn = _code_turn(monkeypatch, tmp_path, _planning(9_000))
    assert turn["assistant_message"]["text"] == "Too late." and len(sent) == 1


def test_a_chat_may_think_as_long_as_it_needs(monkeypatch):
    sent, _ = _serve(monkeypatch, _planning(60_000))
    conv = turns.create_conversation("t")["id"]
    wait_for_turn(run_turn(conv, "A hard question"))
    assert turns.get_history(conv)[-1]["assistant_message"]["text"] == "Too late." and len(sent) == 1


class _Slow:
    """Lines that come `gap` seconds apart."""

    def __init__(self, lines, gap):
        self.lines, self.gap, self.open = lines, gap, True

    def __iter__(self):
        for line in self.lines:
            time.sleep(self.gap)
            if not self.open:
                return
            yield line

    def close(self):
        self.open = False


def test_a_reply_still_arriving_is_not_cut_at_its_deadline():
    words = [b'data: {"choices":[{"delta":{"content":"word "}}]}\n'] * 8
    assert len(list(gateway._bounded_stream(_Slow(words, 0.1), 0.3))) == 8


@pytest.mark.parametrize("line", [b": OPENROUTER PROCESSING\n", b'data: {"choices":[{"delta":{"content":""}}]}\n', b'data: {"type": "ping"}\n'])
def test_a_connection_with_nothing_in_it_still_is(line):
    with pytest.raises(TimeoutError):
        list(gateway._bounded_stream(_Slow([line] * 20, 0.1), 0.3))


def test_even_steady_words_have_an_end():
    words = [b'data: {"choices":[{"delta":{"content":"word "}}]}\n'] * 60
    with pytest.raises(TimeoutError):
        list(gateway._bounded_stream(_Slow(words, 0.05), 0.2))


def test_a_code_job_gets_more_steps_than_a_chat(monkeypatch, tmp_path):
    """Stopped at a chat's 30, fourteen files into building an app (2026-12-17)."""
    writes = [_reply(calls=[{"index": 0, "function": {"name": "code_write", "arguments": json.dumps({"path": f"f{n}.txt", "content": str(n)})}}]) for n in range(35)]
    _, turn = _code_turn(monkeypatch, tmp_path, *writes, _reply("Built."))
    assert len(list(tmp_path.glob("f*.txt"))) == 35
    assert turn["assistant_message"]["text"].endswith("Built.")


def test_deepseek_has_no_step_limit_unless_the_person_set_one(monkeypatch):
    from primnox2.settings import tunables
    for code in (False, True):
        assert runtime.max_tool_steps(code, "deepseek/deepseek-v4.1-flash-1214") == runtime.NO_LIMIT
        assert runtime.max_tool_steps(code, "deepseek-chat") == runtime.NO_LIMIT
    assert runtime.max_tool_steps(True, "openai/gpt-6-luna") == 500 and runtime.max_tool_steps(False, "") == 30
    assert runtime.max_tool_steps(True, "someone/not-deepseek") == 500
    real = tunables.get
    monkeypatch.setattr(tunables, "get", lambda k: 12 if k == "tools.code_max_steps" else real(k))
    assert runtime.max_tool_steps(True, "deepseek/deepseek-v4.1-flash") == 12


def _write_call(n, text=None):
    return _reply(calls=[{"index": 0, "function": {"name": "code_write", "arguments": json.dumps({"path": f"f{n}.txt", "content": text or str(n)})}}])


def test_a_deepseek_job_goes_past_every_old_limit(monkeypatch, tmp_path):
    """160 files, with a broken call now and then: past 30 and 150 steps, and past the second slip."""
    from primnox2.coding import sessions
    broken = _reply('<tool name="code_write">\n{"path": "x.txt", "content": "a" b}\n</tool>')
    replies = [r for n in range(160) for r in ([broken, _write_call(n)] if n % 50 == 10 else [_write_call(n)])]
    _serve(monkeypatch, *replies, _reply("Built."), model="deepseek/deepseek-v4.1-flash")
    monkeypatch.setattr(gateway, "active_provider", lambda: (gateway.OpenAICompatProvider("https://openrouter.ai/api/v1", "k", "deepseek/deepseek-v4.1-flash"), "deepseek/deepseek-v4.1-flash"))
    conv = sessions.create(str(tmp_path), "auto")["id"]
    wait_for_turn(run_turn(conv, "Build the app"), timeout=400)
    turn = turns.get_history(conv)[-1]
    assert len(list(tmp_path.glob("f*.txt"))) == 160, turn["status"]
    assert turn["status"] == "completed" and turn["assistant_message"]["text"].endswith("Built.")
