"""A server on this PC puts a request through the template its model came with, and some refuse what others take.

Gemma 3 and 3n, Ministral 3, Mistral 7B and Qwen 3.5 as its makers ship it want at most one system message, at the very
start, and then person and assistant in turn. Primnox sent one system message each for its instructions, what it knows of the
person and the summary, so on LM Studio and llama.cpp every chat with them ended in an error as soon as one fact was
remembered (found on 2026-12-24 by putting nine moments of a chat through 20 models' own templates)."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from primnox2.chat import turns
from primnox2.context import service as context
from primnox2.memory import service as memory
from primnox2.models import gateway
from primnox2.tools import runtime
from test_memory_lately import fresh  # noqa: F401 - a fixture


@pytest.fixture
def strict():
    """A server that is as strict as the strictest of them, and what it was sent."""
    got = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            messages = json.loads(self.rfile.read(int(self.headers["content-length"])))["messages"]
            got.append(messages)
            roles = [m["role"] for m in messages]
            talk = roles[1:] if roles[0] == "system" else roles
            ok = "system" not in talk and all(r == ("user", "assistant")[i % 2] for i, r in enumerate(talk)) and talk[-1] == "user"
            raw = (b"data: " + json.dumps({"choices": [{"index": 0, "delta": {"content": "hello"}, "finish_reason": "stop"}]}).encode() + b"\n\ndata: [DONE]\n\n" if ok
                   else json.dumps({"error": {"code": 500, "message": "System message must be at the beginning.", "type": "server_error"}}).encode())
            self.send_response(200 if ok else 500)
            self.send_header("content-type", "text/event-stream" if ok else "application/json")
            self.send_header("content-length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield gateway.OpenAICompatProvider(f"http://127.0.0.1:{s.server_port}/v1", "", "gemma-3"), got
    s.shutdown()


def _sent(steps: "list[tuple[str, str]]", last: str) -> "list[dict]":
    """What a chat with these steps sends for its last message."""
    cid = turns.create_conversation()["id"]
    for text, how in steps:
        turn = turns.create_turn(cid, text)["turn_id"]
        if how == "failed":
            turns.fail(turn, "model_error", "The model stopped.", True)
        elif how == "stopped":
            turns.finish_cancelled(turn, "Half of an ans")
        elif how == "stopped at once":
            turns.finish_cancelled(turn, "")
        else:
            turns.complete(turn, how)
    turn = turns.create_turn(cid, last)["turn_id"]
    tools = runtime.system_prompt(incognito=False, conversation_id=cid, user_text=last, budget=26_000)
    return [{"role": m["role"], "content": m["content"]} for m in context.build(cid, last, turn_id=turn, extra_system=tools, read_moment=True, budget=26_000).messages]


@pytest.mark.parametrize("steps", [
    [], [("hi", "Hello."), ("how are you", "Fine.")], [("hi", "failed")], [("hi", "Hello."), ("one", "failed"), ("two", "failed")], [("hi", "stopped")], [("hi", "stopped at once")],
], ids=["first message", "third message", "after one that failed", "after two that failed", "stopped halfway", "stopped at once"])
def test_a_chat_with_something_remembered_is_answered(fresh, strict, steps):  # noqa: F811
    provider, got = strict
    memory.remember("Lives in Pune.")
    messages = _sent(steps, "and now?")
    assert sum(m["role"] == "system" for m in messages) > 1             # or this shows nothing
    assert "".join(provider.stream(messages)) == "hello"
    # Whole, and in the order it had: what a server has read of it before stays the same.
    assert got[0][0]["content"] == "\n\n".join(m["content"] for m in messages if m["role"] == "system") and "Lives in Pune." in got[0][0]["content"]


def test_steps_with_tools_are_taken_too(strict):
    provider, _ = strict
    step = [{"role": "assistant", "content": '<tool name="web_search">\n{"query": "x"}\n</tool>'}, {"role": "user", "content": "Tool web_search completed successfully."}]
    assert "".join(provider.stream([{"role": "system", "content": "a"}, {"role": "system", "content": "b"}, {"role": "user", "content": "hi"}, *step, *step])) == "hello"


def test_what_goes_elsewhere_stays_as_it_was():
    """One system message, none, or a picture among them; and hosted models, whose cache lives on these being apart."""
    talk = [{"role": "user", "content": "hi"}]
    for messages in (talk, [{"role": "system", "content": "a"}, *talk]):
        assert gateway._one_system(messages) is messages
    parts = [{"role": "system", "content": "a"}, {"role": "system", "content": "b"}, {"role": "system", "content": [{"type": "text", "text": "c"}]}, *talk]
    assert gateway._one_system(parts) == [{"role": "system", "content": "a\n\nb"}, *parts[2:]]
    assert not gateway.OpenAICompatProvider("https://api.example.com/v1", "k", "m").is_local
