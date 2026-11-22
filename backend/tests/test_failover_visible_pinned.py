"""Failover is visible, turn-pinned, and never silent for a user-pinned profile."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from primnox2.models import failures, gateway, health, routing   # noqa: E402
from test_model_failover import FakeProvider, candidate, chain_of, http_error   # noqa: E402


@pytest.fixture(autouse=True)
def clean_circuits():
    health.reset()
    yield
    health.reset()


MSG = [{"role": "user", "content": "hi"}]


def test_failover_produces_a_user_visible_notice(monkeypatch):
    dead = FakeProvider(raises=http_error(503, "unavailable"))
    alive = FakeProvider(base_url="http://127.0.0.1:8/v1", tokens=("ok",))
    monkeypatch.setattr(routing, "chain", chain_of(candidate("Claude Code", dead, "claude"),
                                                   candidate("Ollama", alive, "gemma")))
    route: list = []
    assert "".join(gateway.stream_completion(MSG, route=route)) == "ok"
    notice = gateway.failover_notice(route)
    assert notice is not None
    assert "Model fallback" in notice and "Claude Code" in notice
    assert failures.PROVIDER_5XX in notice and "answered by Ollama" in notice


def test_no_notice_when_the_first_candidate_answers(monkeypatch):
    monkeypatch.setattr(routing, "chain", chain_of(candidate("a", FakeProvider())))
    route: list = []
    list(gateway.stream_completion(MSG, route=route))
    assert gateway.failover_notice(route) is None


def test_later_steps_are_pinned_to_the_candidate_that_answered(monkeypatch):
    primary = FakeProvider(tokens=("primary",))
    fallback = FakeProvider(base_url="http://127.0.0.1:8/v1", tokens=("fallback",))
    monkeypatch.setattr(routing, "chain", chain_of(candidate("primary", primary),
                                                   candidate("fallback", fallback)))
    route: list = []
    out = "".join(gateway.stream_completion(MSG, route=route, pin_label="fallback"))
    assert out == "fallback"
    assert primary.calls == 0 and route[0]["provider"] == "fallback"


def test_a_pin_that_is_not_in_the_chain_is_ignored(monkeypatch):
    monkeypatch.setattr(routing, "chain", chain_of(candidate("primary", FakeProvider(tokens=("p",)))))
    assert "".join(gateway.stream_completion(MSG, pin_label="gone")) == "p"


def test_a_failing_pin_still_falls_back_to_the_rest(monkeypatch):
    bad = FakeProvider(raises=http_error(503, "x"))
    good = FakeProvider(base_url="http://127.0.0.1:8/v1", tokens=("good",))
    monkeypatch.setattr(routing, "chain", chain_of(candidate("good", good), candidate("bad", bad)))
    assert "".join(gateway.stream_completion(MSG, pin_label="bad")) == "good"


def test_user_pinned_profile_does_not_fail_over_on_unknown(monkeypatch):
    boom = FakeProvider(raises=ValueError("weird"))
    other = FakeProvider(base_url="http://127.0.0.1:8/v1", tokens=("x",))
    monkeypatch.setattr(routing, "chain", lambda limit=None, override_profile=None: iter(
        [candidate("mine", boom), candidate("other", other)]))
    with pytest.raises(ValueError):
        list(gateway.stream_completion(MSG, override_profile="mine"))
    assert other.calls == 0


def test_unpinned_unknown_still_fails_over(monkeypatch):
    boom = FakeProvider(raises=ValueError("weird"))
    other = FakeProvider(base_url="http://127.0.0.1:8/v1", tokens=("x",))
    monkeypatch.setattr(routing, "chain", chain_of(candidate("a", boom), candidate("b", other)))
    assert "".join(gateway.stream_completion(MSG)) == "x"


def test_user_pinned_profile_still_fails_over_on_a_5xx(monkeypatch):
    dead = FakeProvider(raises=http_error(503, "down"))
    other = FakeProvider(base_url="http://127.0.0.1:8/v1", tokens=("x",))
    monkeypatch.setattr(routing, "chain", lambda limit=None, override_profile=None: iter(
        [candidate("mine", dead), candidate("other", other)]))
    assert "".join(gateway.stream_completion(MSG, override_profile="mine")) == "x"
