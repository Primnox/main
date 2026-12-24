"""A rate limit says how long to wait. Measured on Groq's free tier: "Give it
a moment" was shown for a 23-minute wait on a used-up daily token limit."""
from __future__ import annotations

from primnox2.kernel import scheduler
from primnox2.models import failures


def _limited(message: str, retry_after: "float | None") -> Exception:
    exc = RuntimeError("HTTP Error 429: Too Many Requests")
    exc.primnox_failure = failures.Failure(type="rate_limit", retryable=True, provider="groq",
                                           status=429, retry_after_s=retry_after, message=message)
    return exc


def test_a_used_up_daily_limit_says_so_and_how_long():
    code, message, retryable = scheduler._classify(_limited(
        "Too Many Requests {\"error\":{\"message\":\"Rate limit reached for model `openai/gpt-oss-20b` on "
        "tokens per day (TPD): Limit 200000, Used 199823. Please try again in 22m48s.\"}}", 1368.0))
    assert code == "provider_rate_limited" and retryable
    assert message == ("This model's daily limit with the provider is used up. It says to try again in "
                       "about 23 minutes. Pick another model in Settings to keep going now.")


def test_a_per_minute_limit_gives_the_seconds():
    _, message, _ = scheduler._classify(_limited("tokens per minute (TPM): Limit 8000", 26.0))
    assert message == "The provider is rate-limiting this key. It says to try again in about 26 seconds."


def test_the_wait_is_read_from_the_text_when_there_is_no_header():
    _, message, _ = scheduler._classify(_limited("Please try again in 1m30s.", None))
    assert "about 2 minutes" in message


def test_no_wait_given_keeps_the_short_message():
    _, message, _ = scheduler._classify(RuntimeError("HTTP Error 429: Too Many Requests"))
    assert message == "The provider is rate-limiting this key. Give it a moment."


def test_it_survives_a_wrapped_failover_error():
    inner = _limited("tokens per day (TPD)", 3600.0 * 5)
    outer = RuntimeError("All 2 providers failed this turn. groq: HTTP Error 429: Too Many Requests")
    outer.__cause__ = inner
    _, message, _ = scheduler._classify(outer)
    assert "about 5 hours" in message and "daily limit" in message


def test_a_model_paused_by_a_rate_limit_says_so_plainly(monkeypatch):
    """Groq, a used-up daily cap: the pause message was the provider's raw
    JSON cut mid-word, with the account's org id in it."""
    import types

    import pytest

    from primnox2.models import gateway, health
    p = gateway.OpenAICompatProvider("https://api.groq.com/openai/v1", "k", "openai/gpt-oss-120b",
                                     False, True, kind="cloud")
    cand = gateway.routing.Candidate(label="active", provider=p, model="openai/gpt-oss-120b")
    monkeypatch.setattr(gateway.routing, "chain", lambda *a, **k: iter([cand]))
    monkeypatch.setattr(health, "is_open", lambda key: True)
    monkeypatch.setattr(health, "circuit", lambda key: types.SimpleNamespace(
        last_error='Too Many Requests {"error":{"message":"Rate limit reached for model `openai/gpt-oss-120b` '
                   'in organization `org_01kexample` service tier `on_demand` on tokens per day (TPD): '
                   'Limit 200000"}}', reason="rate_limit", state="open"))
    monkeypatch.setattr(health, "opens_in_s", lambda key: 756.0)
    with pytest.raises(gateway.ProviderBenched) as err:
        list(gateway.stream_completion([{"role": "user", "content": "hi"}]))
    assert str(err.value) == ("active (openai/gpt-oss-120b) hit the provider's daily rate limit, so Primnox "
                              "is holding off for about 13 minutes. It will try again by itself; pick another "
                              "model in Settings to keep going now.")
    assert "org_" not in scheduler._classify(err.value)[1]


def test_a_model_paused_for_want_of_credit_says_so_plainly(monkeypatch):
    """A free allowance used up (2026-12-24): the pause message ended `Payment Required {"error":{"message":"Top up … "billi.`"""
    import types

    import pytest

    from primnox2.models import gateway, health
    p = gateway.OpenAICompatProvider("https://api.example.com/v1", "k", "glm-5.3", False, True, kind="cloud")
    monkeypatch.setattr(gateway.routing, "chain", lambda *a, **k: iter([gateway.routing.Candidate(label="active", provider=p, model="glm-5.3")]))
    monkeypatch.setattr(health, "is_open", lambda key: True)
    monkeypatch.setattr(health, "opens_in_s", lambda key: 593.0)

    def said(last_error: str) -> str:
        monkeypatch.setattr(health, "circuit", lambda key: types.SimpleNamespace(last_error=last_error, reason="other", state="open"))
        with pytest.raises(gateway.ProviderBenched) as err:
            list(gateway.stream_completion([{"role": "user", "content": "hi"}]))
        return str(err.value)

    assert said('Payment Required {"error":{"message":"Top up at least $7 in total to unlock"}}') == (
        "The account behind glm-5.3 is out of credit or has used up its allowance, so Primnox is holding off for about "
        "10 minutes. Top it up with the provider, or pick another model in Settings to keep going now.")
    assert "{" not in said('Bad Gateway {"error":{"message":"upstream"}}')
