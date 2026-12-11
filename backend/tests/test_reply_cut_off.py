"""A reply that hits the length limit is reported as cut off, by every adapter.

Before this, nothing read the provider's stop reason, so half a page looked like
a short, finished answer, and Claude was capped at 4,096 tokens."""
import io
import json
import urllib.error
import urllib.request

import pytest

from primnox2.models import gateway


class _Reply(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _sse(*events) -> _Reply:
    return _Reply(b"".join(b"data: " + json.dumps(e).encode() + b"\n" for e in events))


@pytest.mark.parametrize("reason, cut", [("length", True), ("stop", False)])
def test_openai_style(monkeypatch, reason, cut):
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: _sse(
        {"choices": [{"delta": {"content": "half"}}]},
        {"choices": [{"delta": {}, "finish_reason": reason}]},
    ))
    usage: dict = {}
    provider = gateway.OpenAICompatProvider("https://example.test/v1", "k", "m")
    assert "".join(provider.stream([{"role": "user", "content": "hi"}], usage=usage)) == "half"
    assert bool(usage.get("cut_off")) is cut


@pytest.mark.parametrize("reason, cut", [("max_tokens", True), ("end_turn", False)])
def test_anthropic(monkeypatch, reason, cut):
    sent = []

    def urlopen(req, timeout=None):
        sent.append(json.loads(req.data))
        return _sse(
            {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "half"}},
            {"type": "message_delta", "delta": {"stop_reason": reason}, "usage": {"output_tokens": 1}},
        )

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    usage: dict = {}
    provider = gateway.AnthropicProvider("https://example.test", "k", "m")
    assert "".join(provider.stream([{"role": "user", "content": "hi"}], usage=usage)) == "half"
    assert bool(usage.get("cut_off")) is cut
    assert sent[0]["max_tokens"] >= 16_000


def test_a_model_that_allows_less_is_asked_again_with_less(monkeypatch):
    sent = []

    def urlopen(req, timeout=None):
        sent.append(json.loads(req.data)["max_tokens"])
        if len(sent) == 1:
            raise urllib.error.HTTPError(req.full_url, 400, "max_tokens too large", {}, None)
        return _sse({"type": "content_block_delta", "delta": {"text": "ok"}})

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    provider = gateway.AnthropicProvider("https://example.test", "k", "m")
    assert "".join(provider.stream([{"role": "user", "content": "hi"}])) == "ok"
    assert sent[1] < sent[0]


def test_an_error_in_the_middle_of_an_anthropic_reply_is_an_error(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: _sse(
        {"type": "content_block_delta", "delta": {"text": "half"}},
        {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}},
    ))
    stream = gateway.AnthropicProvider("https://example.test", "k", "m").stream(
        [{"role": "user", "content": "hi"}])
    assert next(stream) == "half"
    with pytest.raises(RuntimeError, match="overloaded_error: Overloaded"):
        next(stream)


def test_an_error_in_the_middle_of_an_openai_style_reply_is_an_error(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: _sse(
        {"choices": [{"delta": {"content": "half"}}]},
        {"error": {"code": 502, "message": "Upstream went away"}},
    ))
    stream = gateway.OpenAICompatProvider("https://example.test/v1", "k", "m").stream(
        [{"role": "user", "content": "hi"}])
    assert next(stream) == "half"
    with pytest.raises(RuntimeError, match="Upstream went away"):
        next(stream)


@pytest.mark.parametrize("provider, events", [
    (gateway.OpenAICompatProvider, [{"choices": [{"delta": {"content": "half"}}]}]),
    (gateway.AnthropicProvider, [{"type": "content_block_delta", "delta": {"text": "half"}}]),
])
def test_a_stream_that_just_stops_is_not_a_finished_reply(monkeypatch, provider, events):
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: _sse(*events))
    usage: dict = {}
    p = provider("https://example.test/v1", "k", "m")
    assert "".join(p.stream([{"role": "user", "content": "hi"}], usage=usage)) == "half"
    assert usage["cut_off"] == "dropped"


@pytest.mark.parametrize("provider, events", [
    # A server that says it finished but never sends [DONE].
    (gateway.OpenAICompatProvider, [{"choices": [{"delta": {"content": "all"}, "finish_reason": "stop"}]}]),
    (gateway.AnthropicProvider, [{"type": "content_block_delta", "delta": {"text": "all"}},
                                 {"type": "message_stop"}]),
])
def test_a_stream_that_ends_properly_has_no_notice(monkeypatch, provider, events):
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: _sse(*events))
    usage: dict = {}
    p = provider("https://example.test/v1", "k", "m")
    assert "".join(p.stream([{"role": "user", "content": "hi"}], usage=usage)) == "all"
    assert not usage.get("cut_off")


@pytest.mark.parametrize("provider, events", [
    (gateway.OpenAICompatProvider, [{"choices": [{"delta": {}, "finish_reason": "content_filter"}]}]),
    (gateway.AnthropicProvider, [{"type": "message_delta", "delta": {"stop_reason": "refusal"}}]),
])
def test_a_refusal_is_reported(monkeypatch, provider, events):
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: _sse(*events))
    usage: dict = {}
    p = provider("https://example.test/v1", "k", "m")
    assert "".join(p.stream([{"role": "user", "content": "hi"}], usage=usage)) == ""
    assert usage["refused"] is True
