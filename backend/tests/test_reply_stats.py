"""How a reply on AI credits went goes to Admin from a PC as from the web: numbers, never words, and only once told."""
from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from primnox2.account import admin_proxy, reply_stats, state
from primnox2.app import app
from primnox2.settings import models

ORIGIN = {"Origin": "http://localhost:5273"}
UID = "11111111-2222-3333-4444-555555555555"


@pytest.fixture
def on_credits(monkeypatch):
    """Somebody signed in here whose replies are on AI credits. Gives what reached Primnox's server."""
    sent: list[tuple[str, str, dict | None]] = []

    def handle(req: httpx.Request) -> httpx.Response:
        sent.append((req.method, req.url.path, json.loads(req.content) if req.content else None))
        return httpx.Response(204)

    kept = {"account": {"user_id": UID, "email": "sam@example.com"}, "beta": state.default_beta()}
    monkeypatch.setattr(state, "load", lambda home=None: kept)
    monkeypatch.setattr(state, "update", lambda apply, home=None: apply(kept))
    real = httpx.Client
    monkeypatch.setattr(admin_proxy.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handle), **kw))
    monkeypatch.setattr(admin_proxy, "_server", lambda: "https://srv.test")
    monkeypatch.setattr(admin_proxy.identity, "access_token", lambda home=None: "tok")
    monkeypatch.setattr(admin_proxy, "_here", lambda: {"user_id": UID, "moved": False})
    monkeypatch.setattr(models, "profiles", lambda: [{"name": admin_proxy.CREDIT_PROFILE, "model": "deepseek/some-flash"}, {"name": "Mine", "model": "own"}])
    monkeypatch.setattr(models, "active_name", lambda: admin_proxy.CREDIT_PROFILE)
    monkeypatch.setattr("primnox2.chat.turns.model_profile_of_turn", lambda turn_id: None)
    reply_stats._under_way.clear()
    while not reply_stats._waiting.empty():
        reply_stats._waiting.get_nowait()
    return sent, kept


def reply(end: str = "turn.completed", payload: dict | None = None, **more) -> None:
    """One reply's events, as the scheduler and turns.py send them, and what the thread does with them."""
    said = {"assistant_message": {"text": "THE ANSWER", "blocks": []},
            "usage": {"model": "deepseek/some-flash-1214", "model_profile": "active", "prompt_tokens_total": 900, "input_tokens": 100, "output_tokens": 40}}
    for kind, body, ts in (("turn.status", {"status": "thinking"}, 1000), ("token", {"text": "THE ANSWER"}, 1400),
                           ("turn.status", {"status": "streaming"}, 1500), ("turn.status", {"status": "thinking"}, 2000),
                           ("turn.status", {"status": "streaming"}, 2500), (end, said if payload is None else payload, 4000)):
        reply_stats._on_event({"kind": kind, "payload": body, "ts": ts, "turn_id": "turn_1", "conversation_id": "conv_1", **more})
    while not reply_stats._waiting.empty():
        reply_stats._send(reply_stats._waiting.get_nowait())


def test_a_reply_on_ai_credits_is_told_in_numbers(on_credits):
    sent, _kept = on_credits
    reply_stats.told()
    reply()
    assert sent == [("POST", "/telemetry/turn", {
        "model": "deepseek/some-flash", "served_model": "deepseek/some-flash-1214", "input_tokens": 900, "output_tokens": 40,
        "first_token_ms": 500, "total_ms": 3000, "status": "completed", "error_code": None})]
    everything = json.dumps(sent)
    assert "ANSWER" not in everything and "conv_1" not in everything and "turn_1" not in everything


def test_one_that_failed_or_was_stopped_says_so_without_the_message(on_credits):
    sent, _kept = on_credits
    reply_stats.told()
    reply("turn.failed", {"code": "provider_error", "message": "It said: my secret", "retryable": True})
    reply("turn.cancelled", {"partial_text": "half of THE ANSWER"})
    assert [(s["status"], s["error_code"], s["model"]) for _m, _p, s in sent] == [
        ("failed", "provider_error", "deepseek/some-flash"), ("cancelled", None, "deepseek/some-flash")]
    assert "secret" not in json.dumps(sent) and "ANSWER" not in json.dumps(sent)


def test_nothing_goes_up_before_the_person_is_told_or_once_it_is_switched_off(on_credits):
    sent, _kept = on_credits
    client = TestClient(app, headers=ORIGIN)
    reply()
    assert sent == []
    assert client.get("/web/beta/notice").json() == {"show": True}
    assert client.post("/web/beta/notice").status_code == 200
    assert client.get("/web/beta/notice").json() == {"show": False}
    assert sent == []                                       # and the server's own mark, which opens web chats, isn't set
    reply()
    assert len(sent) == 1
    client.post("/account/beta", json={"stats": False})
    reply()
    assert len(sent) == 1


def test_a_reply_somebody_else_paid_for_is_nobodys_business(on_credits, monkeypatch):
    sent, _kept = on_credits
    reply_stats.told()
    reply(payload={"usage": {"model": "own", "model_profile": "Mine", "output_tokens": 3}})   # it fell back to their own key
    monkeypatch.setattr(models, "active_name", lambda: "Mine")
    reply()
    assert sent == []
    monkeypatch.setattr("primnox2.chat.turns.model_profile_of_turn", lambda turn_id: admin_proxy.CREDIT_PROFILE)
    reply("turn.failed", {"code": "rate_limited", "message": "x"})                                # chosen for this one reply
    assert [s["error_code"] for _m, _p, s in sent] == ["rate_limited"]


def test_a_reply_that_ended_before_a_model_was_asked_is_not_one(on_credits):
    sent, _kept = on_credits
    reply_stats.told()
    reply_stats._on_event({"kind": "turn.cancelled", "payload": {"partial_text": ""}, "ts": 5, "turn_id": "turn_2", "conversation_id": "c"})
    assert reply_stats._waiting.empty() and sent == []


def test_what_one_person_chose_is_not_the_next_ones(on_credits):
    _sent, kept = on_credits
    reply_stats.told()
    reply_stats.set_enabled(False)
    kept["account"]["user_id"] = "99999999-2222-3333-4444-555555555555"
    assert reply_stats._me() not in kept["beta"]["stats_told"] + kept["beta"]["stats_off"]
    assert not reply_stats.to_tell()                        # the key kept here isn't theirs


def test_a_whole_reply_and_a_refused_one_as_the_app_runs_them(on_credits, monkeypatch, conversation):
    """The scheduler's own events, not this file's idea of them."""
    from conftest import run_turn, wait_until
    from primnox2.models import gateway, health
    sent, _kept = on_credits
    reply_stats.told()

    class Answers:
        is_local, requires_key, base_url, api_key = False, True, "https://api.example.com/v1", "k"
        refuses = False

        def stream(self, messages, model=None, usage=None, thinking=False, on_thinking=None):
            if self.refuses:
                raise RuntimeError("HTTP Error 402: Payment Required")
            usage.update({"model": "deepseek/some-flash-1214", "input_tokens": 12, "output_tokens": 3, "prompt_tokens_total": 12})
            yield "Lisbon is lovely in May."

    told_so_far = lambda: [s for _m, path, s in sent if path == "/telemetry/turn"]             # noqa: E731
    provider = Answers()
    monkeypatch.setattr(gateway, "_scrub_watched", lambda messages: (None, messages))
    monkeypatch.setattr(gateway.routing, "chain", lambda *a, **k: [gateway.routing.Candidate("active", provider, "deepseek/some-flash")])
    health.reset()
    reply_stats.start()
    try:
        run_turn(conversation, "Where should I go in May?")
        wait_until(lambda: len(told_so_far()) == 1, what="the summary")
        provider.refuses = True
        run_turn(conversation, "And in June?")
        wait_until(lambda: len(told_so_far()) == 2, what="the second summary")
    finally:
        reply_stats.stop()
        health.reset()
    good, bad = told_so_far()
    assert good["status"] == "completed" and good["served_model"] == "deepseek/some-flash-1214" and good["output_tokens"] >= 3
    assert good["first_token_ms"] is not None and good["total_ms"] >= good["first_token_ms"]
    assert bad["status"] == "failed" and bad["error_code"]
    assert not any(word in json.dumps(sent) for word in ("Lisbon", "May", "June", "402"))


def test_it_still_tells_after_a_stop_and_a_start(on_credits):
    """The app's window can close and open in one process, and a full queue mustn't leave the old thread behind."""
    from conftest import run_turn, wait_until
    sent, _kept = on_credits
    reply_stats.told()
    reply_stats.start()
    first = reply_stats._thread
    reply_stats.stop()
    reply_stats.start()
    second = reply_stats._thread
    try:
        wait_until(lambda: not first.is_alive(), what="the first thread to end")
        assert second.is_alive()
        for n in range(reply_stats._UNDER_WAY_AT_MOST + 5):                     # more than wait at once: dropped, not an error
            reply_stats._on_event({"kind": "turn.status", "payload": {"status": "thinking"}, "ts": 1, "turn_id": f"t{n}"})
            reply_stats._on_event({"kind": "turn.completed", "payload": {"usage": {"model_profile": "active"}}, "ts": 2, "turn_id": f"t{n}"})
        wait_until(lambda: bool(sent), what="a summary from the second start")
    finally:
        reply_stats.stop()
        reply_stats.stop()                                                       # twice is fine
    wait_until(lambda: not second.is_alive(), what="the second thread to end")


# ── incognito: counted, and never whose (2026-12-31) ─────────────────────────

@pytest.fixture
def unseen(on_credits, monkeypatch):
    from primnox2.settings import service
    choice = {"on": "on"}
    monkeypatch.setattr(service, "get", lambda key, default=None: choice["on"] if key == "privacy.count_incognito" else default)
    reply_stats._unseen.clear()
    return on_credits[0], choice


def test_an_incognito_reply_is_one_more_in_a_total_and_says_nothing_of_who_or_what(unseen):
    sent, _choice = unseen
    reply(ephemeral=True)                                   # not told anything about AI credits, and it isn't that either
    reply(ephemeral=True)
    reply("turn.failed", {"code": "provider_error", "message": "It said: my secret", "retryable": True}, ephemeral=True, conversation_id="conv_2")
    one = {"place": "pc", "model": "deepseek/some-flash", "status": "completed", "first_token_ms": 500, "total_ms": 3000}
    assert sent == [("POST", "/telemetry/incognito", {**one, "first_reply": True}), ("POST", "/telemetry/incognito", {**one, "first_reply": False}),
                    ("POST", "/telemetry/incognito", {**one, "status": "failed", "first_reply": True})]
    everything = json.dumps(sent)
    for word in ("ANSWER", "secret", "conv_", "turn_", UID, "sam@example.com", "tokens"):
        assert word not in everything


def test_switched_off_or_signed_out_none_is_counted(unseen, monkeypatch):
    sent, choice = unseen
    choice["on"] = "off"
    reply(ephemeral=True)
    choice["on"] = "on"
    monkeypatch.setattr(state, "load", lambda home=None: {"account": None, "beta": state.default_beta()})
    reply(ephemeral=True)
    assert sent == []


@pytest.mark.parametrize("url, usage, name", [
    ("https://api.openai.com/v1", {}, "gpt-x"), ("http://127.0.0.1:11434/v1", {}, "local"), ("https://llm.my-company.example/v1", {}, "other"),
    ("https://api.openai.com.evil.example/v1", {}, "other"), ("https://api.openai.com/v1", {"local": True}, "local")])
def test_only_a_models_public_name_goes(unseen, monkeypatch, url, usage, name):
    sent, _choice = unseen
    monkeypatch.setattr(models, "profiles", lambda: [{"name": "Mine", "model": "gpt-x", "base_url": url}])
    monkeypatch.setattr(models, "active_name", lambda: "Mine")
    reply(payload={"usage": usage}, ephemeral=True)
    assert [s["model"] for _m, _p, s in sent] == [name]


def test_the_terminal_says_so_before_anything_is_written():
    from primnox2 import cli
    assert "no words, no name" in cli.COUNTED and "PRIMNOX2_COUNT_INCOGNITO=off" in cli.COUNTED
