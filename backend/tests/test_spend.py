"""What paid models cost, the daily limit, and how much each question sends."""
from __future__ import annotations

import io
import json

import pytest
from conftest import run_turn, wait_for_turn
from fastapi.testclient import TestClient

from primnox2.chat import turns
from primnox2.cognition.tool_domain import families
from primnox2.models import gateway, jev, spend
from primnox2.settings import models as profiles
from primnox2.tools import registry, runtime
from primnox2.tools.registry import ToolContext


@pytest.fixture
def client():
    from primnox2 import app
    return TestClient(app.app)


@pytest.fixture(autouse=True)
def _fresh():
    def clear():
        profiles._write("spend.today", {})
        profiles._write(spend._KEY, {})
    clear()
    yield
    clear()


def _reply(monkeypatch, cost=0.002, base="https://openrouter.ai/api/v1"):
    """A paid provider that answers "Hi." and says what it cost. Counts the requests it gets."""
    asked = []
    usage = {"prompt_tokens": 10, "completion_tokens": 2, **({} if cost is None else {"cost": cost})}

    def serve(*a, **k):
        asked.append(a)
        lines = [{"choices": [{"delta": {"content": "Hi."}, "finish_reason": "stop"}]}, {"choices": [], "usage": usage}]
        return io.BytesIO(b"".join(b"data: " + json.dumps(x).encode() + b"\n" for x in lines) + b"data: [DONE]\n")
    monkeypatch.setattr(gateway, "_open", serve)
    provider = gateway.OpenAICompatProvider(base, "k", "m")
    monkeypatch.setattr(gateway.routing, "chain", lambda *a, **k: [gateway.routing.Candidate("active", provider, "m")])
    return asked


def _say(text="hello"):
    conv = turns.create_conversation("t")["id"]
    wait_for_turn(run_turn(conv, text))
    return turns.get_history(conv)[-1]


def test_every_reply_is_counted_and_shows_its_price(monkeypatch, client):
    _reply(monkeypatch)
    assert _say()["assistant_message"]["cost_usd"] == 0.002
    now = client.get("/spend").json()
    assert now["spent"] == 0.002 and now["requests"] == 1 and not now["reached"]


def test_at_the_limit_nothing_is_sent_until_the_person_allows_more(monkeypatch, client):
    asked = _reply(monkeypatch, cost=0.06)
    assert client.put("/spend", json={"limit": 0.05}).json()["limit"] == 0.05
    assert _say()["status"] == "completed"                       # the one that passes it
    turn = _say()
    assert turn["status"] == "failed" and turn["error"]["code"] == "spend_limit"
    assert "nothing was sent" in turn["error"]["message"] and not turn["error"]["retryable"]
    assert len(asked) == 1
    assert client.post("/spend/allow").json()["reached"] is False
    assert _say()["status"] == "completed" and len(asked) == 2
    assert client.get("/spend").json()["reached"] is True        # allowed once, not for good


def test_no_limit_a_new_day_and_a_free_model(monkeypatch, client):
    _reply(monkeypatch, cost=9.0)
    client.put("/spend", json={"limit": 0})
    assert _say()["status"] == _say()["status"] == "completed"
    client.put("/spend", json={"limit": 1})
    assert _say()["status"] == "failed"
    profiles._write("spend.today", {**profiles._read("spend.today", {}), "day": "2020-01-01"})
    assert client.get("/spend").json()["spent"] == 0
    profiles._write("spend.today", {**spend._today(), "usd": 9.0})
    asked = _reply(monkeypatch, cost=None, base="http://127.0.0.1:1234/v1")
    assert _say()["status"] == "completed" and asked             # a model on this computer is never stopped
    assert client.get("/spend").json()["spent"] == 9.0


def test_a_free_model_still_answers_when_the_limit_is_used_up(monkeypatch, client):
    asked = _reply(monkeypatch, cost=0)
    profiles._write("spend.today", {**spend._today(), "usd": 9.0})
    assert _say()["status"] == "failed" and not asked
    chain = gateway.routing.chain()
    monkeypatch.setattr(gateway.routing, "chain",
                        lambda *a, **k: [gateway.routing.Candidate("active", chain[0].provider, "some/model:free")])
    assert _say()["status"] == "completed" and asked
    assert client.get("/spend").json()["spent"] == 9.0


def test_a_provider_that_gives_no_price_is_said_to(monkeypatch, client):
    _reply(monkeypatch, cost=None)
    assert "cost_usd" not in _say()["assistant_message"]
    assert client.get("/spend").json()["unpriced"] == 1


@pytest.mark.parametrize("limit", [-1, 5000, "lots", True])
def test_a_limit_that_makes_no_sense_is_refused_in_words(client, limit):
    r = client.put("/spend", json={"limit": limit})
    assert r.status_code == 400 and "dollars a day" in r.json()["detail"]


def test_the_expensive_model_is_only_used_when_chosen():
    at = ("https://openrouter.ai/api/v1", "~typesafe/jev-latest")
    with jev.turn(jev.Turn(level="hard")):
        assert jev.writer(*at)[0] == jev.WRITERS["easy"][0]
        spend.change(strong=True)
        assert jev.writer(*at)[0] == jev.WRITERS["hard"][0]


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
