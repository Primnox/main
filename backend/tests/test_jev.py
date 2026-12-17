"""Jev 1.13 decides; another model writes (models/jev.py)."""
from __future__ import annotations

import json
import time

import pytest

from primnox2.kernel import scheduler
from primnox2.models import gateway, jev, routing, spend
from primnox2.settings import models as profiles

OPENROUTER = "https://openrouter.ai/api/v1"


@pytest.fixture(autouse=True)
def _strong_model_on(monkeypatch):
    """These are about which level is chosen; that the expensive one is off until
    the person turns it on is in test_spend.py."""
    monkeypatch.setattr(spend, "strong_model", lambda: True)


@pytest.fixture
def on_jev(monkeypatch):
    for k, v in {"PRIMNOX_BASE_URL": OPENROUTER, "PRIMNOX_MODEL": jev.JEV, "PRIMNOX_API_KEY": "k-test",
                 "PRIMNOX_API_TYPE": "openai", "PRIMNOX_PROVIDER_KIND": "cloud"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PRIMNOX_PROVIDER", raising=False)
    jev._last.clear()


@pytest.fixture
def answers(monkeypatch):
    """What Jev is asked, and the answers it gives."""
    asked: list[dict] = []
    reply: dict = {}

    class Reply:
        def __init__(self, body): self.body = body
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read(self, *_): return json.dumps(self.body).encode()

    def urlopen(req, timeout=None):
        asked.append({"url": req.full_url, "auth": req.headers.get("Authorization"), **json.loads(req.data)})
        if reply.get("raise"):
            raise reply["raise"]
        return Reply({"answers": reply})
    monkeypatch.setattr(jev.urllib.request, "urlopen", urlopen)
    return asked, reply


def _says(level: float, screen: float) -> dict:
    return {"level": {"type": "score", "score": level}, "screen": {"type": "noul", "noul": screen}}


def test_only_the_decision_model_at_openrouter_is_jev():
    assert jev.is_jev(OPENROUTER, "typesafe/jev-1.13")
    assert jev.is_jev(OPENROUTER, "~typesafe/jev-latest")
    assert not jev.is_jev(OPENROUTER, "typesafe/jev-router")        # writes by itself
    assert not jev.is_jev(OPENROUTER, "openai/gpt-6.1-terra")
    assert not jev.is_jev("https://openrouter.ai.evil.test/v1", "typesafe/jev-1.13")


def test_a_chat_is_never_sent_to_jev_itself(on_jev):
    """Titles, summaries and memory ask outside a turn: they get the easy model."""
    provider, model = gateway.active_provider()
    assert model == provider.model == "anthropic/claude-haiku-5.5"
    assert provider.backups[0] == model
    with jev.turn(jev.Turn("hard")):
        provider, model = gateway.active_provider()
        assert model == "openai/gpt-6.1-terra"
        assert routing.head_candidate().model == model
    assert gateway.describe_active()["model"] == jev.JEV            # what the person picked


def test_no_sonnet_and_no_router_stand_in_for_it():
    every = [m for level in jev.WRITERS.values() for m in level]
    assert not [m for m in every if "sonnet" in m or "router" in m]


def test_another_model_is_sent_as_it_is(monkeypatch, on_jev):
    monkeypatch.setenv("PRIMNOX_MODEL", "anthropic/claude-haiku-5.5")
    provider, model = gateway.active_provider()
    assert (model, provider.backups) == ("anthropic/claude-haiku-5.5", [])
    assert jev.picked() is None


def test_the_backups_go_with_the_request(on_jev, monkeypatch):
    sent = {}
    def opened(req, timeout):
        sent.update(json.loads(req.data))
        raise RuntimeError("enough")
    monkeypatch.setattr(gateway, "_open", opened)
    provider, model = gateway.active_provider()
    with pytest.raises(RuntimeError):
        next(provider.stream([{"role": "user", "content": "hi"}], model))
    assert sent["model"] == model and sent["models"] == list(jev.WRITERS["easy"])


def test_it_is_asked_once_with_the_message_and_what_came_before(answers):
    asked, reply = answers
    reply.update(_says(1.9, 0.1))
    said = jev.decide(OPENROUTER, "k-test", "yes, go on", [{"role": "user", "content": "plan my thesis"},
                                                          {"role": "assistant", "content": "Shall I write it?"}])
    assert said == jev.Decision(1.9, 0.1)
    assert len(asked) == 1
    assert asked[0]["url"] == f"{OPENROUTER}/decisions" and asked[0]["model"] == jev.JEV
    assert asked[0]["state"]["message"] == "yes, go on"
    assert [m["from"] for m in asked[0]["state"]["earlier_in_this_chat"]] == ["person", "assistant"]


def test_what_it_is_sent_goes_through_the_privacy_mirror(answers, monkeypatch):
    asked, reply = answers
    reply.update(_says(0, 0))
    monkeypatch.setattr(gateway, "_scrub_outbound", lambda ms: (None, [
        {**m, "content": m["content"].replace("Asha", "§FIRSTNAME_1§")} for m in ms]))
    jev.decide(OPENROUTER, "k", "write to Asha", [{"role": "user", "content": "Asha is my boss"}])
    assert "Asha" not in json.dumps(asked[0], ensure_ascii=False)
    assert "§FIRSTNAME_1§" in asked[0]["state"]["message"]


@pytest.mark.parametrize("broken", [{"raise": TimeoutError("late")}, {}, {"level": {"score": 7}, "screen": {"noul": 0.2}},
                                    {"level": {"score": True}, "screen": {"noul": 0.2}}, {"level": None}])
def test_no_answer_or_an_odd_one_is_no_decision(answers, broken):
    answers[1].update(broken)
    assert jev.decide(OPENROUTER, "k", "hi", []) is None


def test_a_chat_moves_up_on_hard_down_on_simple_and_stays_otherwise():
    jev._last.clear()
    D = jev.Decision
    level = lambda d, **k: jev.settle(d, "conv_levels", **k).level
    assert level(D(1.0, 0)) == "easy"
    assert level(D(1.8, 0)) == "hard"
    assert level(D(1.0, 0)) == "hard"
    assert level(None) == "hard"                 # Jev was late: as it was
    assert level(D(0.2, 0)) == "easy"
    assert level(D(0.2, 0.9)) == "easy"          # "pause the song": on the computer, and simple
    assert level(D(1.9, 0.9)) == "hard"
    assert level(D(0.1, 0), controlling=True) == "hard"      # "yes", halfway through that job
    assert level(D(0.1, 0)) == "easy"
    assert jev.settle(D(0.2, 0.9), "c").screen and not jev.settle(D(2, 0.3), "c").screen


def test_the_turn_is_settled_before_it_starts_and_forgotten_after(on_jev, answers):
    answers[1].update(_says(1.9, 0.95))
    with jev.turn(None):
        jev.use(scheduler._ask_jev({"text": "tidy my downloads"}, "conv_none"))
        assert jev.needs_screen() and gateway.active_provider()[1] == "openai/gpt-6.1-terra"
    assert not jev.needs_screen() and gateway.active_provider()[1] == "anthropic/claude-haiku-5.5"


def test_nothing_is_asked_when_jev_is_not_the_chosen_model(on_jev, answers, monkeypatch):
    monkeypatch.setenv("PRIMNOX_MODEL", "typesafe/jev-router")
    assert scheduler._ask_jev({"text": "hi"}, "conv_none") == jev.Turn()
    assert answers[0] == []


def test_the_desktop_tools_are_listed_when_jev_says_so(monkeypatch):
    from primnox2.tools import runtime
    monkeypatch.setattr(runtime, "COMPUTER_USE", True)
    monkeypatch.setattr(runtime, "_open_window_titles", lambda: [])
    text = "can you sort out the mess on there"        # says nothing a word list would catch
    assert runtime._focus("conv_focus", text) == "no_desktop"
    with jev.turn(jev.Turn("hard", True)):
        assert runtime._focus("conv_focus", text) is None


@pytest.mark.parametrize("chosen", [jev.JEV, "typesafe/jev-1.13"])
def test_refreshing_the_model_list_keeps_jev_chosen(monkeypatch, chosen):
    name = f"OR {time.time_ns()}"
    profiles.save({"name": name, "base_url": OPENROUTER, "kind": "cloud", "model": chosen})
    try:
        monkeypatch.setattr(profiles, "get_key", lambda _: "k")
        monkeypatch.setattr(profiles, "_fetch", lambda *a, **k: {"data": [{"id": "a/first"}]})
        assert jev.JEV in profiles.discover(name)
        assert next(p for p in profiles.profiles() if p["name"] == name)["model"] == chosen
    finally:
        profiles.delete(name)


def test_pictures_go_nowhere_while_a_local_model_is_in_use(monkeypatch):
    monkeypatch.setenv("PRIMNOX_BASE_URL", "http://127.0.0.1:11434/v1")
    monkeypatch.setenv("PRIMNOX_MODEL", "gemma")
    monkeypatch.setenv("PRIMNOX_PROVIDER_KIND", "ollama")
    monkeypatch.delenv("PRIMNOX_PROVIDER", raising=False)
    monkeypatch.setattr(profiles, "profiles", lambda: [{"name": "OpenRouter", "base_url": OPENROUTER}])
    monkeypatch.setattr(profiles, "get_key", lambda _: "k")
    assert jev.connection() is None


def test_find_wants_both_a_place_and_that_it_is_there(answers):
    asked, reply = answers
    reply.update({"there": {"noul": 0.9}, "where": {"box": {"left": .1, "top": .2, "right": .3, "bottom": .4}}})
    assert jev.find((OPENROUTER, "k"), b"png", "the Save button") == (
        0.9, {"left": .1, "top": .2, "right": .3, "bottom": .4})
    assert asked[0]["state"][1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert asked[0]["model"] == jev.JEV
    for box in ({"left": .5, "top": .2, "right": .3, "bottom": .4}, {"left": 12, "top": 0, "right": 40, "bottom": 9}, None):
        reply["where"] = {"box": box}
        assert jev.find((OPENROUTER, "k"), b"png", "x") is None
