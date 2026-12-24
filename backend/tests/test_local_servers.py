"""One JSON object from any server on this PC (primnox2/models/oneshot.py `_ask_local`).

LM Studio and llama.cpp are in Primnox's list of providers, and everything that wants one JSON object went to Ollama's own
address, which they don't have: no summary of a long chat, no reading for memory, no titles, and not a word about it
(2026-12-24). Here each is a real server on a port of its own, answering as that one does."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from primnox2.models import oneshot

SCHEMA = {"type": "object", "properties": {"summary": {"type": "string"}, "n": {"type": "integer"}}, "required": ["summary", "n"]}
ANSWER = {"summary": "They plan a trip.", "n": 3}


@pytest.fixture
def server():
    """serve(kind) -> (its address, the requests it got)."""
    running = []

    def serve(kind: str, says: str = json.dumps(ANSWER)):
        got = []

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send(self, status, body):
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                got.append((self.path, body))
                if self.path == "/api/chat":
                    if kind == "ollama":
                        return self.send(200, {"message": {"role": "assistant", "content": says}, "done": True})
                    if kind == "ollama without the model":
                        return self.send(404, {"error": "model 'gemma4' not found"})
                    if kind == "lm studio":
                        return self.send(200, {"error": "Unexpected endpoint or method. (POST /api/chat)"})
                    return self.send(404, {"error": {"code": 404, "message": "File Not Found", "type": "not_found_error"}})
                if self.path == "/v1/chat/completions":
                    if kind == "old" and "response_format" in body:
                        return self.send(400, {"error": "response_format is not supported"})
                    return self.send(200, {"choices": [{"message": {"role": "assistant", "content": says}, "finish_reason": "stop"}]})
                self.send(404, {})

        s = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        running.append(s)
        return f"http://127.0.0.1:{s.server_port}/v1", got

    yield serve
    for s in running:
        s.shutdown()


def ask(base_url):
    return oneshot.complete_json([{"role": "system", "content": "Summarise."}, {"role": "user", "content": "the chat"}], SCHEMA, model="some-model", base_url=base_url, max_tokens=300, timeout_s=10)


@pytest.mark.parametrize("kind", ["ollama", "lm studio", "llama.cpp", "old"])
def test_every_kind_of_server_gives_the_object(server, kind):
    url, _ = server(kind)
    result = ask(url)
    assert result.data == ANSWER and result.error is None


def test_ollama_is_asked_as_ever(server):
    url, got = server("ollama")
    ask(url)
    assert [p for p, _ in got] == ["/api/chat"] and got[0][1]["format"] == SCHEMA and got[0][1]["think"] is False


def test_the_others_are_held_to_the_shape_and_the_wrong_address_is_tried_once(server):
    url, got = server("lm studio")
    ask(url)
    ask(url)
    assert [p for p, _ in got] == ["/api/chat", "/v1/chat/completions", "/v1/chat/completions"]
    sent = got[1][1]
    assert sent["response_format"]["json_schema"]["schema"] == SCHEMA and sent["model"] == "some-model"
    assert sent["max_tokens"] > 300, "a model that thinks first needs room for it"


def test_one_that_cant_be_held_to_it_is_asked_in_words(server):
    url, got = server("old")
    ask(url)
    assert "JSON Schema" in got[-1][1]["messages"][0]["content"] and "response_format" not in got[-1][1]
    ask(url)
    assert len(got) == 4, "and not asked the other way again"


def test_what_it_thought_first_is_not_the_answer(server):
    url, _ = server("llama.cpp", says="<think>\nMaybe {\"summary\": \"no\"}?\n</think>\n" + json.dumps(ANSWER))
    assert ask(url).data == ANSWER


def test_a_model_ollama_doesnt_have_is_said_and_not_looked_for_elsewhere(server):
    url, got = server("ollama without the model")
    result = ask(url)
    assert result.data is None and "404" in result.error and [p for p, _ in got] == ["/api/chat"]


def test_a_server_that_is_off_is_an_error_like_before():
    result = ask("http://127.0.0.1:9/v1")
    assert result.data is None and result.unanswered == "error"


@pytest.mark.parametrize("kind", ["lm studio", "llama.cpp"])
def test_a_long_chat_is_summarised_there(server, kind):
    from types import SimpleNamespace

    from primnox2.chat import turns
    from primnox2.context import compaction
    from primnox2.models import gateway
    url, _ = server(kind, says='{"summary": "They plan a trip to Goa."}')
    was = gateway.active_provider
    gateway.active_provider = lambda: (SimpleNamespace(base_url=url, is_local=True), "some-model")
    try:
        cid = turns.create_conversation("Long")["id"]
        for n in range(8):
            turns.complete(turns.create_turn(cid, f"question {n} " + "and so on " * 150)["turn_id"], "as it was " * 150)
        assert compaction.compact(cid, 4_000)["text"] == "They plan a trip to Goa."
    finally:
        gateway.active_provider = was
