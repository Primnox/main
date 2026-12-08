"""The context window comes from the provider when it says, not a name guess."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from primnox2.models import context_probe, gateway


@pytest.fixture(autouse=True)
def _fresh():
    context_probe.forget()
    yield
    context_probe.forget()


def test_listing_shapes():
    # OpenRouter
    assert context_probe.window_in_listing(
        {"data": [{"id": "z-ai/glm-5.2:free", "context_length": 202752}]}, "z-ai/glm-5.2:free") == 202752
    # OpenRouter's nested form, LM Studio, vLLM, Anthropic-style, Gemini-style
    assert context_probe.window_in_row({"top_provider": {"context_length": 131072}}) == 131072
    assert context_probe.window_in_row({"max_context_length": 32768}) == 32768
    assert context_probe.window_in_row({"max_model_len": 65536}) == 65536
    assert context_probe.window_in_row({"max_input_tokens": 1_000_000}) == 1_000_000
    assert context_probe.window_in_row({"inputTokenLimit": 1048576}) == 1048576
    # A provider prefix on one side still matches; a row that says nothing gives None.
    assert context_probe.window_in_listing({"data": [{"id": "qwen3-coder", "context_window": 262144}]}, "openrouter/qwen3-coder") == 262144
    assert context_probe.window_in_listing({"data": [{"id": "gpt-x"}]}, "gpt-x") is None
    # Noise is not a window.
    assert context_probe.window_in_row({"context_length": 12}) is None


def test_ollama_show():
    body = {"model_info": {"general.architecture": "qwen2", "qwen2.context_length": 32768}}
    assert context_probe.window_in_ollama_show(body) == 32768


@pytest.mark.parametrize("message, tokens", [
    ("This model's maximum context length is 128000 tokens. However, you requested 130512 tokens", 128000),
    ("prompt is too long: 210432 tokens > 200000 maximum", 200000),
    ("Input exceeds the context window of 262,144 tokens", 262144),
    ("The input is longer than the limit of 32768 tokens", 32768),
    ("rate limited", None),
])
def test_refusals_name_the_window(message, tokens):
    assert context_probe.window_in_error(message) == tokens


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path.endswith("/v1/models"):
            body = {"data": [{"id": "mystery-model", "context_length": 524288}]}
            raw = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(raw)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *a):
        pass


def test_the_provider_is_asked_and_the_answer_wins():
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        provider = gateway.OpenAICompatProvider(f"http://127.0.0.1:{srv.server_port}", "", "mystery-model",
                                                on_device=False, needs_key=False, kind="custom")
        # Unknown name: the registry's guess until the provider has answered.
        assert gateway.context_window_info(provider, "mystery-model") in ((32_768, "estimate"), (524288, "provider"))
        assert context_probe.detected(provider, "mystery-model", wait=True) == (524288, "provider")
        assert gateway.context_window_info(provider, "mystery-model") == (524288, "provider")
    finally:
        srv.shutdown()


def test_a_refusal_teaches_the_window():
    provider = gateway.OpenAICompatProvider("http://example.invalid/v1", "", "m", on_device=False, needs_key=False)
    context_probe.learn_from_error(provider, "m", "maximum context length is 16384 tokens")
    assert gateway.context_window_info(provider, "m") == (16384, "error")


def test_echo_is_never_asked():
    assert context_probe.detected(gateway.EchoProvider(), "echo") is None
