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
