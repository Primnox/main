"""What a local Ollama model is sent: keep-alive, the thinking choice, and the
startup warm-up. Checked against a stand-in Ollama on a real socket, so the
request body is the one that would cross the wire."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from primnox2.models import gateway


@pytest.fixture()
def fake_ollama():
    """An Ollama that records every body and answers /api/chat with one word.
    `refuse_think` makes it answer any `think` with Ollama's 400."""
    seen: list[tuple[str, dict]] = []
    state = {"refuse_think": False}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
            seen.append((self.path, body))
            if state["refuse_think"] and "think" in body:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b'{"error":"\\"m\\" does not support thinking"}')
                return
            self.send_response(200)
            self.end_headers()
            if self.path == "/api/chat":
                for chunk in ({"message": {"content": "hi"}, "done": False},
                              {"message": {"content": ""}, "done": True,
                               "prompt_eval_count": 3, "eval_count": 1}):
                    self.wfile.write((json.dumps(chunk) + "\n").encode())
            else:
                self.wfile.write(b'{"done": true}')

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/v1"
    yield url, seen, state
    server.shutdown()


def _provider(url: str):
    return gateway.OpenAICompatProvider(url, "", "gemma4:e2b", True, False, kind="ollama")


def _chat(url: str) -> str:
    return "".join(_provider(url).stream([{"role": "user", "content": "hey"}]))


def test_the_model_stays_loaded_and_thinking_is_left_to_the_model_by_default(fake_ollama, monkeypatch):
    url, seen, _ = fake_ollama
    monkeypatch.delenv("PRIMNOX2_MODELS_OLLAMA_THINK", raising=False)
    monkeypatch.delenv("PRIMNOX2_MODELS_OLLAMA_KEEP_ALIVE_MINUTES", raising=False)
    assert _chat(url) == "hi"
    path, body = seen[-1]
    assert path == "/api/chat" and body["keep_alive"] == "30m" and "think" not in body


@pytest.mark.parametrize("setting,sent", [("1", False), ("2", True)])
def test_thinking_off_or_on_is_sent_when_chosen(fake_ollama, monkeypatch, setting, sent):
    url, seen, _ = fake_ollama
    monkeypatch.setenv("PRIMNOX2_MODELS_OLLAMA_THINK", setting)
    _chat(url)
    assert seen[-1][1]["think"] is sent


def test_a_model_that_cannot_think_is_asked_again_without_it(fake_ollama, monkeypatch):
    url, seen, state = fake_ollama
    state["refuse_think"] = True
    monkeypatch.setenv("PRIMNOX2_MODELS_OLLAMA_THINK", "1")
    assert _chat(url) == "hi"
    assert [("think" in body) for _, body in seen] == [True, False]


def test_warm_up_loads_the_model_at_the_size_turns_will_use(fake_ollama, monkeypatch):
    url, seen, _ = fake_ollama
    monkeypatch.setenv("PRIMNOX2_MODELS_OLLAMA_THINK", "1")
    monkeypatch.setattr(gateway, "active_provider", lambda: (_provider(url), "gemma4:e2b"))
    assert "loaded" in gateway.warm_local_model()
    path, body = seen[-1]
    assert path == "/api/generate" and body["model"] == "gemma4:e2b" and body["prompt"] == ""
    assert body["options"]["num_ctx"] == gateway._ollama_context()
    assert body["keep_alive"] == "30m" and "think" not in body


def test_warm_up_leaves_a_cloud_model_alone(monkeypatch):
    cloud = gateway.OpenAICompatProvider("https://openrouter.ai/api/v1", "k", "x", False, True, kind="cloud")
    monkeypatch.setattr(gateway, "active_provider", lambda: (cloud, "x"))
    assert gateway.warm_local_model().startswith("skipped")


def test_warm_up_never_raises_when_ollama_is_down(monkeypatch):
    down = gateway.OpenAICompatProvider("http://127.0.0.1:9/v1", "", "m", True, False, kind="ollama")
    monkeypatch.setattr(gateway, "active_provider", lambda: (down, "m"))
    assert gateway.warm_local_model(timeout=2).startswith("not loaded")
