"""A per-minute rate limit that clears in seconds is waited out once on the
same route. Measured on Groq's free tier: 8,000 tokens a minute against ~5,000
per request, so a turn's second request (after a tool) was told "try again in
7-26s" and the turn failed."""
from __future__ import annotations

import pytest

from primnox2.models import gateway, health, routing

from test_model_failover import candidate, chain_of, http_error

HI = [{"role": "user", "content": "hi"}]


@pytest.fixture(autouse=True)
def clean_circuits(monkeypatch):
    health.reset()
    monkeypatch.setattr(gateway.time, "sleep", lambda s: None)
    yield
    health.reset()


class LimitedThenFine:
    """Local, so nothing here touches the Privacy Mirror."""
    name, is_local, requires_key = "fake", True, False

    def __init__(self, retry_after: str, times: int = 1):
        self.base_url, self.api_key = "http://127.0.0.1:9/v1", ""
        self.retry_after, self.left, self.calls = retry_after, times, 0

    def stream(self, messages, model=None, usage=None, thinking=False, on_thinking=None):
        self.calls += 1
        if self.left:
            self.left -= 1
            raise http_error(429, "tokens per minute (TPM): Limit 8000", retry_after=self.retry_after)
        yield "fine"


def _clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(gateway.time, "time", lambda: now[0])
    monkeypatch.setattr(gateway.time, "sleep", lambda s: now.__setitem__(0, now[0] + max(s, 0.01)))


def test_a_short_wait_is_sat_out_and_the_same_model_answers(monkeypatch):
    _clock(monkeypatch)
    p = LimitedThenFine("7")
    monkeypatch.setattr(routing, "chain", chain_of(candidate("groq", p)))
    assert "".join(gateway.stream_completion(HI)) == "fine"
    assert p.calls == 2


def test_a_long_wait_is_not_sat_out(monkeypatch):
    p = LimitedThenFine("1368")
    monkeypatch.setattr(routing, "chain", chain_of(candidate("groq", p)))
    with pytest.raises(Exception):
        "".join(gateway.stream_completion(HI))
    assert p.calls == 1


def test_it_waits_once_per_turn(monkeypatch):
    _clock(monkeypatch)
    p = LimitedThenFine("7", times=2)
    monkeypatch.setattr(routing, "chain", chain_of(candidate("groq", p)))
    with pytest.raises(Exception):
        "".join(gateway.stream_completion(HI))
    assert p.calls == 2


def test_stop_during_the_wait_is_honoured(monkeypatch):
    _clock(monkeypatch)
    p = LimitedThenFine("20")
    monkeypatch.setattr(routing, "chain", chain_of(candidate("groq", p)))
    with pytest.raises(Exception):
        "".join(gateway.stream_completion(HI, on_wait=lambda ahead: False))
    assert p.calls == 1
