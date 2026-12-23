"""Ollama gets the context window Primnox's prompt needs.

Measured 2026-09-15 on Ollama 0.34 with qwen3.5:9b: Primnox reached Ollama
through its OpenAI-compatible `/v1` route, which takes no context size and
loads every model at 4,096 tokens — `options.num_ctx` in the body is ignored,
and a model already loaded larger is reloaded back down. The desktop system
prompt alone is 4,318 tokens, so every Computer Use turn lost the start of its
instructions: the model wrote "```list_windows```" instead of a tool call and
the turn ended on it. Only the native `/api/chat` honours `num_ctx`.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from primnox2.models import gateway


class _FakeOllama:
    """Records what was asked for and answers in the wire format of the path hit."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, dict]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append((self.path, body))
                self.send_response(200)
                self.end_headers()
                if self.path == "/api/chat":
                    for chunk in ({"message": {"role": "assistant", "content": "", "thinking": "hmm"}, "done": False},
                                  {"message": {"role": "assistant", "content": "Hel"}, "done": False},
                                  {"message": {"role": "assistant", "content": "lo"}, "done": False},
                                  {"message": {"role": "assistant", "content": ""}, "done": True,
                                   "model": "qwen3.5:9b", "prompt_eval_count": 4318, "eval_count": 2}):
                        self.wfile.write((json.dumps(chunk) + "\n").encode())
                else:
                    self.wfile.write(b'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\ndata: [DONE]\n\n')

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self) -> None:
        self.server.shutdown()


@pytest.fixture
def ollama():
    fake = _FakeOllama()
    yield fake
    fake.close()


def test_an_ollama_profile_is_called_natively_with_a_context_size(ollama, monkeypatch):
    monkeypatch.setattr(gateway, "_ollama_context", lambda: 32768)
    monkeypatch.setattr(gateway, "_temperature", lambda: 0.0)
    provider = gateway.OpenAICompatProvider(f"{ollama.url}/v1", "", "qwen3.5:9b", kind="ollama")
    usage: dict = {}
    thoughts: list[str] = []

    text = "".join(provider.stream([{"role": "system", "content": "tools"}, {"role": "user", "content": "hi"}],
                                   usage=usage, on_thinking=thoughts.append))

    assert text == "Hello"
    path, body = ollama.requests[0]
    assert path == "/api/chat", "the /v1 route cannot carry a context size"
    assert body["options"]["num_ctx"] == 32768
    assert body["options"]["temperature"] == 0.0
    assert body["stream"] is True and body["model"] == "qwen3.5:9b"
    assert "think" not in body, "thinking stays on the model's default, as it was on /v1"
    assert thoughts == ["hmm"]
    assert usage == {"input_tokens": 4318, "output_tokens": 2, "model": "qwen3.5:9b"}


def test_an_unclassified_profile_on_the_ollama_host_is_still_recognised(monkeypatch):
    monkeypatch.setattr(gateway, "OLLAMA_HOST", "http://127.0.0.1:11434")
    assert gateway.OpenAICompatProvider("http://127.0.0.1:11434/v1", "", "q").is_ollama
    assert gateway.OpenAICompatProvider("http://localhost:11434/v1", "", "q").is_ollama
    assert not gateway.OpenAICompatProvider("http://127.0.0.1:20128/v1", "", "q", kind="gateway").is_ollama
    assert not gateway.OpenAICompatProvider("https://api.openai.com/v1", "k", "q").is_ollama


def test_other_openai_compatible_servers_keep_the_v1_route(ollama, monkeypatch):
    monkeypatch.setattr(gateway, "_temperature", lambda: 0.0)
    provider = gateway.OpenAICompatProvider(f"{ollama.url}/v1", "", "local-model", kind="local")
    assert "".join(provider.stream([{"role": "user", "content": "hi"}])) == "Hello"
    assert ollama.requests[0][0] == "/v1/chat/completions"


def test_structured_content_falls_back_to_v1(ollama, monkeypatch):
    """The native route takes a string per message; an OpenAI content list
    (an image part, say) keeps the route that understands it."""
    monkeypatch.setattr(gateway, "_temperature", lambda: 0.0)
    provider = gateway.OpenAICompatProvider(f"{ollama.url}/v1", "", "qwen3.5:9b", kind="ollama")
    parts = [{"type": "text", "text": "hi"}]
    assert "".join(provider.stream([{"role": "user", "content": parts}])) == "Hello"
    assert ollama.requests[0][0] == "/v1/chat/completions"


def test_the_prompt_budget_never_exceeds_the_window_ollama_loads(monkeypatch):
    """Two numbers used to decide one thing. The prompt was sized from the
    model-name registry (32,768 for "qwen") while Ollama loaded whatever
    `models.ollama_context` said — so lowering that setting to save memory
    brought back the silent loss of the start of every long prompt."""
    from primnox2.context import service

    provider = gateway.OpenAICompatProvider("http://127.0.0.1:11434/v1", "", "qwen3.5:9b", kind="ollama")
    monkeypatch.setattr(gateway, "active_provider", lambda: (provider, "qwen3.5:9b"))
    monkeypatch.setattr(service, "output_reserve", lambda: 0.25)

    monkeypatch.setattr(gateway, "_ollama_context", lambda: 8192)
    assert service.budget_for_model() == 6144, "sized to the 8,192 Ollama loads, not the registry's 32,768"

    monkeypatch.setattr(gateway, "_ollama_context", lambda: 131072)
    assert service.budget_for_model() == 24576, "a larger setting can't exceed what the model itself takes"


def test_other_providers_keep_the_registry_window(monkeypatch):
    from primnox2.context import service

    provider = gateway.OpenAICompatProvider("https://api.example.com/v1", "k", "qwen3.5:9b", kind="cloud")
    monkeypatch.setattr(gateway, "active_provider", lambda: (provider, "qwen3.5:9b"))
    monkeypatch.setattr(service, "output_reserve", lambda: 0.25)
    monkeypatch.setattr(gateway, "_ollama_context", lambda: 8192)
    assert service.budget_for_model() == int(262_144 * 0.75), "what the model holds, not Ollama's 8,192"


def test_a_reply_on_another_model_is_sized_for_that_model(monkeypatch):
    """A chat or race reply can name its own model; its prompt used to be sized
    for the active one whatever it ran on."""
    from primnox2.context import service
    from primnox2.models import routing

    small = gateway.OpenAICompatProvider("https://api.example.com/v1", "k", "deepseek-chat", kind="cloud")
    large = gateway.OpenAICompatProvider("https://api.example.com/v1", "k", "gemini-3-pro", kind="cloud")
    monkeypatch.setattr(gateway, "active_provider", lambda: (large, "gemini-3-pro"))
    monkeypatch.setattr(service, "output_reserve", lambda: 0.25)
    head = routing.Candidate(label="DeepSeek", provider=small, model="deepseek-chat")
    monkeypatch.setattr(routing, "head_candidate_for", lambda name: head if name == "DeepSeek" else None)

    assert service.budget_for_model() == int(1_048_576 * 0.75)
    assert service.budget_for_model("DeepSeek") == int(163_840 * 0.75), "sized to DeepSeek V3, not Gemini's 1M"
    assert service.budget_for_model("Gone") == int(1_048_576 * 0.75), "a profile that no longer exists means the active one"
