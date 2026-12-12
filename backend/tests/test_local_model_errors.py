"""A model on this computer that isn't loaded, is loading or doesn't fit is
said plainly (tracker 7.3).

The classifier was written for hosted providers. Measured on the real error
texts local servers send:
- Ollama's "model requires more system memory (…) than is available (…)"
  arrives as a 500, so it read "The provider is having trouble right now" with
  a Retry button that can never work;
- "insufficient memory" matched the quota check: "this account is out of
  quota", for a computer with no account;
- Ollama's `model "x" not found, try pulling it first` read "isn't available
  on this account" — it isn't downloaded;
- a model still loading read as the provider having trouble.
"""
from __future__ import annotations

import pytest

from primnox2.kernel.scheduler import _classify

OOM = [
    'HTTP Error 500: {"error":"model requires more system memory (12.3 GiB) than is available (6.1 GiB)"}',
    "HTTP Error 500: llama runner process has terminated: error loading model: unable to allocate CUDA0 buffer",
    "HTTP Error 500: CUDA error: out of memory",
    "HTTP Error 500: ggml_backend_cuda_buffer_type_alloc_buffer: allocating 9123.45 MiB on device 0: cudaMalloc failed: out of memory",
    "insufficient memory to load the model",
    "Error: failed to allocate memory for the KV cache",
]


@pytest.mark.parametrize("text", OOM)
def test_out_of_memory_says_so_and_offers_no_retry(text):
    code, message, retryable = _classify(RuntimeError(text))
    assert code == "model_unavailable"
    assert retryable is False, "retrying a model that doesn't fit can never work"
    assert "memory" in message.lower()
    assert "smaller model" in message.lower()
    assert "quota" not in message.lower() and "trouble" not in message.lower()


def test_the_sizes_ollama_gives_are_passed_on():
    _, message, _ = _classify(RuntimeError(
        'HTTP Error 500: {"error":"model requires more system memory (12.3 GiB) than is available (6.1 GiB)"}'))
    assert "12.3 GiB" in message and "6.1 GiB" in message


@pytest.mark.parametrize("text,name", [
    ('HTTP Error 404: {"error":"model \\"qwen3:8b\\" not found, try pulling it first"}', "qwen3:8b"),
    ("model 'llama3.2' not found, try pulling it first", "llama3.2"),
])
def test_a_model_that_is_not_downloaded_says_how_to_get_it(text, name):
    code, message, retryable = _classify(RuntimeError(text))
    assert code == "model_unavailable" and retryable is False
    assert "downloaded" in message and name in message
    assert f"ollama pull {name}" in message
    assert "account" not in message


@pytest.mark.parametrize("text", [
    "HTTP Error 503: Loading model",
    'HTTP Error 503: {"error":{"message":"Loading model","type":"unavailable_error"}}',
    "HTTP Error 503: model is loading, please retry",
    "HTTP Error 503: server busy, please try again.  maximum pending requests exceeded",
])
def test_a_model_still_loading_or_busy_is_worth_a_retry(text):
    code, message, retryable = _classify(RuntimeError(text))
    assert code == "provider_unreachable" and retryable is True
    assert "loading" in message.lower() or "busy" in message.lower()


def test_a_hosted_quota_is_still_quota():
    # The memory check must not swallow the cases it sits next to.
    assert _classify(RuntimeError("HTTP Error 402: insufficient_quota"))[0] == "provider_quota"
    assert _classify(RuntimeError("You exceeded your current quota, check billing"))[0] == "provider_quota"
    assert _classify(RuntimeError("HTTP Error 404: model_not_found"))[1].startswith(
        "That model isn't available on this account.")
    assert _classify(RuntimeError("HTTP Error 503: Service Unavailable"))[0] == "provider_unreachable"


def test_a_401_mentioning_memory_is_still_a_key_problem():
    assert _classify(RuntimeError("HTTP Error 401: invalid key (memory service)"))[0] == "provider_auth"


@pytest.mark.parametrize("text", [
    "no room left in the context for the reply",
    "zoom tool failed",
    "HTTP Error 500: Internal Server Error",
])
def test_words_that_only_contain_oom_are_not_memory(text):
    _, message, _ = _classify(RuntimeError(text))
    assert "memory" not in message.lower()


def test_a_bare_oom_is_memory():
    assert "memory" in _classify(RuntimeError("runner killed: OOM"))[1]


def test_messages_are_plain_text():
    # The chat shows errors as plain text: Markdown marks would show as-is.
    for text in OOM + ['model "qwen3:8b" not found, try pulling it first', "HTTP Error 503: Loading model"]:
        assert "`" not in _classify(RuntimeError(text))[1]


def test_end_to_end_a_turn_fails_with_the_plain_message(monkeypatch):
    """Through the real scheduler: the model call raises what Ollama sends,
    the turn fails with the plain sentence and no retry."""
    from conftest import run_turn, wait_for_turn
    from primnox2.chat import turns
    from primnox2.models import gateway
    from primnox2.storage import db

    def boom(*_a, **_kw):
        raise RuntimeError('HTTP Error 500: {"error":"model requires more system memory '
                           '(12.3 GiB) than is available (6.1 GiB)"}')
        yield  # pragma: no cover — a generator, as the real one is

    monkeypatch.setattr(gateway, "stream_completion", boom)
    cid = turns.create_conversation("Too big")["id"]
    tid = run_turn(cid, "hello")
    assert wait_for_turn(tid) == "failed"
    row = db.connect().execute(
        "SELECT error_code, error_message, error_retryable FROM turns WHERE id=?", (tid,)).fetchone()
    assert row["error_code"] == "model_unavailable"
    assert "doesn't fit in this computer's memory" in row["error_message"]
    assert "12.3 GiB" in row["error_message"]
    assert not row["error_retryable"]


def test_token_counts_in_an_overflow_are_not_status_codes():
    # "8429 tokens" once read as a 429 and offered a Retry that could never work.
    code, _, retryable = _classify(RuntimeError(
        "This model's maximum context length is 8192 tokens. However, you requested 8429 tokens."))
    assert code == "context_overflow" and retryable is False
    assert _classify(RuntimeError("request id 14021 failed: connection reset"))[0] == "provider_unreachable"
