"""The system prompt is cached where it stops being the same.

Context building puts the fixed preamble (rules, tool grammar) in the first
system message and what was looked up for THIS question in the system
messages after it. The Claude adapter used to join them all into one string
and mark the whole thing: every turn whose lookup differed wrote a fresh cache
entry at 1.25x the input price and never read one back at 0.1x.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from primnox2.models import gateway

PREAMBLE = "Follow the tool grammar exactly. " * 400      # well over the cacheable minimum


class _FakeAnthropic:
    def __init__(self) -> None:
        self.bodies: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                outer.bodies.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'data: {"type": "message_stop"}\n\n')

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self) -> None:
        self.server.shutdown()


@pytest.fixture
def anthropic():
    fake = _FakeAnthropic()
    yield fake
    fake.close()


def _turn(provider, looked_up: str, question: str) -> None:
    list(provider.stream([{"role": "system", "content": PREAMBLE},
                          {"role": "system", "content": looked_up},
                          {"role": "user", "content": question}]))


def test_what_was_looked_up_does_not_break_the_cached_preamble(anthropic):
    provider = gateway.AnthropicProvider(anthropic.url, "k", "claude-haiku-4-5")
    _turn(provider, "Memory: the user prefers metric units.", "How far is 5 miles?")
    _turn(provider, "Document excerpt: Q3 revenue rose 4%.", "What did revenue do?")

    first, second = (b["system"] for b in anthropic.bodies)
    assert first[0] == second[0], "the preamble must be byte-identical across turns to be read back"
    assert first[0]["text"] == PREAMBLE
    assert first[0]["cache_control"] == {"type": "ephemeral"}
    assert all("cache_control" not in block for block in first[1:]), (
        "a marker after the per-question text caches a prefix no later turn shares")
    assert [b["text"] for b in first[1:]] == ["Memory: the user prefers metric units."]


def test_a_short_system_prompt_stays_a_plain_string(anthropic):
    provider = gateway.AnthropicProvider(anthropic.url, "k", "claude-haiku-4-5")
    list(provider.stream([{"role": "system", "content": "Be brief."},
                          {"role": "system", "content": "Memory: likes tea."},
                          {"role": "user", "content": "hi"}]))
    assert anthropic.bodies[0]["system"] == "Be brief. Memory: likes tea."
