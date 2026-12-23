"""How hard a Code session's model thinks (tracker 9.16).

The setting is the session's; what it means is the provider's: Ollama's
`think`, Anthropic's thinking budget, OpenAI-style `reasoning_effort`. A
model that refuses the field is asked again without it rather than failing
the turn. 'auto' leaves every request exactly as it was before this existed.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from primnox2.coding import sessions
from primnox2.models import auto_effort, gateway


# ── The session's setting ────────────────────────────────────────────────────

@pytest.fixture
def session(tmp_path):
    return sessions.create(str(tmp_path))


def test_a_new_session_is_auto_and_each_level_sticks(session):
    assert session["effort"] == "auto" and sessions.effort_for(session["id"]) == "auto"
    for level in ("low", "medium", "high", "auto"):
        assert sessions.set_effort(session["id"], level.upper()) == level
        assert sessions.effort_for(session["id"]) == level
    row = next(r for r in sessions.list_sessions() if r["id"] == session["id"])
    assert row["effort"] == "auto"


@pytest.mark.parametrize("bad", ["", "max", "extreme", " "])
def test_unknown_levels_are_refused(session, bad):
    with pytest.raises(sessions.FolderError):
        sessions.set_effort(session["id"], bad)
    assert sessions.effort_for(session["id"]) == "auto"


def test_a_chat_that_is_not_a_code_session_has_none():
    from primnox2.chat import turns
    assert sessions.effort_for(turns.create_conversation("x")["id"]) is None
    assert sessions.effort_for(None) is None


def test_the_route_changes_only_what_it_names(session):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    c = TestClient(app)
    url = f"/code/sessions/{session['id']}"
    assert c.patch(url, json={"mode": "edits"}).json()["mode"] == "edits"
    r = c.patch(url, json={"effort": "high"}).json()
    assert r == {"id": session["id"], "mode": "edits", "effort": "high"}, "setting effort used to reset the mode to ask"
    # One bad field: nothing at all changes.
    assert c.patch(url, json={"mode": "plan", "effort": "max"}).status_code == 400
    assert sessions.mode_for(session["id"]) == "edits" and sessions.effort_for(session["id"]) == "high"
    assert c.patch(url, json={"mode": "nope", "effort": "low"}).status_code == 400
    assert sessions.effort_for(session["id"]) == "high"
    assert c.patch(url, json={}).status_code == 400


# ── What reaches each provider ───────────────────────────────────────────────

class _Fake:
    def __init__(self, refuse_reasoning: bool = False, refuse=None) -> None:
        self.requests: list[tuple[str, dict]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.requests.append((self.path, body))
                if refuse_reasoning and "reasoning_effort" in body or refuse and refuse(body):
                    self.send_response(400)
                    self.end_headers()
                    self.wfile.write(b'{"error":"Unrecognized request argument supplied: reasoning_effort"}')
                    return
                self.send_response(200)
                self.end_headers()
                if self.path == "/api/chat":
                    self.wfile.write(b'{"message":{"role":"assistant","content":"ok"},"done":true}\n')
                elif self.path.endswith("/messages"):
                    self.wfile.write(b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"ok"}}\n\n'
                                     b'data: {"type":"message_stop"}\n\n')
                else:
                    self.wfile.write(b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n')

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"


@pytest.fixture
def fake():
    f = _Fake()
    yield f
    f.server.shutdown()


MSGS = [{"role": "user", "content": "hi"}]


def _ollama(fake, model="qwen3:8b"):
    return gateway.OpenAICompatProvider(f"{fake.url}/v1", "", model, kind="ollama")


@pytest.mark.parametrize("level,think", [("low", False), ("medium", True), ("high", True)])
def test_ollama_think_follows_the_effort(fake, level, think):
    with gateway.effort(level):
        assert "".join(_ollama(fake).stream(MSGS)) == "ok"
    assert fake.requests[-1][1]["think"] is think


def test_ollama_gpt_oss_takes_the_level_itself(fake):
    with gateway.effort("high"):
        "".join(_ollama(fake, "gpt-oss:20b").stream(MSGS))
    assert fake.requests[-1][1]["think"] == "high"


def test_auto_leaves_ollama_as_settings_say(fake, monkeypatch):
    "".join(_ollama(fake).stream(MSGS))
    assert "think" not in fake.requests[-1][1]
    monkeypatch.setattr(gateway, "ollama_load_options", lambda: {"keep_alive": "5m", "think": True})
    with gateway.effort("auto"):
        "".join(_ollama(fake).stream(MSGS))
    assert fake.requests[-1][1]["think"] is True
    with gateway.effort("low"):
        "".join(_ollama(fake).stream(MSGS))
    assert fake.requests[-1][1]["think"] is False, "the session's low beats Settings' on"


def test_openai_style_gets_reasoning_effort_and_auto_sends_none(fake):
    p = gateway.OpenAICompatProvider(f"{fake.url}/v1", "k", "o4-mini", kind="openai")
    with gateway.effort("medium"):
        assert "".join(p.stream(MSGS)) == "ok"
    assert fake.requests[-1][1]["reasoning_effort"] == "medium"
    "".join(p.stream(MSGS))
    assert "reasoning_effort" not in fake.requests[-1][1]


def test_a_server_that_refuses_reasoning_effort_is_asked_again_without(fake):
    refusing = _Fake(refuse_reasoning=True)
    try:
        p = gateway.OpenAICompatProvider(f"{refusing.url}/v1", "k", "gpt-4o", kind="openai")
        with gateway.effort("high"):
            assert "".join(p.stream(MSGS)) == "ok"
        assert [("reasoning_effort" in b) for _, b in refusing.requests] == [True, False]
    finally:
        refusing.server.shutdown()


def test_without_thinking_asks_for_none_and_a_model_that_must_think_for_little():
    """For a summary (context/compaction.py). Refused once, it isn't asked again; the other efforts stay."""
    refusing = _Fake(refuse=lambda body: body.get("reasoning_effort") == "none")
    try:
        p = gateway.OpenAICompatProvider(f"{refusing.url}/v1", "k", "o9", kind="cloud", on_device=False)
        for _ in range(2):
            with gateway.without_thinking():
                assert "".join(p.stream(MSGS)) == "ok"
        with gateway.effort("medium"):
            assert "".join(p.stream(MSGS)) == "ok"
        assert [b.get("reasoning_effort") for _, b in refusing.requests] == ["none", None, "low", "medium"]
    finally:
        refusing.server.shutdown()


def test_without_thinking_on_anthropic(fake):
    with gateway.without_thinking():
        "".join(_anthropic(fake).stream(MSGS, thinking=True))
    assert "thinking" not in fake.requests[-1][1]


def _anthropic(fake):
    return gateway.AnthropicProvider(fake.url, "k", "claude-x")


def test_anthropic_thinking_budget_follows_the_effort(fake):
    with gateway.effort("high"):
        "".join(_anthropic(fake).stream(MSGS))
    body = fake.requests[-1][1]
    assert body["thinking"] == {"type": "enabled", "budget_tokens": 8192}
    assert body["max_tokens"] > 8192, "the API refuses a budget at or over max_tokens"
    with gateway.effort("medium"):
        "".join(_anthropic(fake).stream(MSGS))
    assert fake.requests[-1][1]["thinking"]["budget_tokens"] == 2048


def test_anthropic_low_turns_thinking_off_even_when_settings_turn_it_on(fake):
    with gateway.effort("low"):
        "".join(_anthropic(fake).stream(MSGS, thinking=True))
    assert "thinking" not in fake.requests[-1][1]


def test_anthropic_auto_is_as_before(fake):
    "".join(_anthropic(fake).stream(MSGS, thinking=True))
    body = fake.requests[-1][1]
    assert body["thinking"]["budget_tokens"] == 1024 and body["max_tokens"] == 1024 + gateway.REPLY_TOKENS


def test_unknown_values_are_auto_and_the_level_never_leaks():
    with gateway.effort("ultra"):
        assert gateway.turn_effort() == "auto"
    with gateway.effort("high"):
        seen = []
        t = threading.Thread(target=lambda: seen.append(gateway.turn_effort()))
        t.start()
        t.join()
        assert seen == ["auto"], "work on other threads (titles, summaries) is not the turn's"
    assert gateway.turn_effort() == "auto"


# ── Through a real turn ──────────────────────────────────────────────────────

def test_a_code_session_turn_runs_at_its_effort_and_a_chat_at_auto(session, monkeypatch):
    from conftest import run_turn, wait_for_turn
    from primnox2.chat import turns

    seen: list[str] = []

    def stream(*_a, **_kw):
        seen.append(gateway.turn_effort())
        yield "done"

    monkeypatch.setattr(gateway, "stream_completion", stream)
    sessions.set_effort(session["id"], "high")
    assert wait_for_turn(run_turn(session["id"], "fix it")) == "completed"
    chat = turns.create_conversation("plain")["id"]
    assert wait_for_turn(run_turn(chat, "hi")) == "completed"
    assert seen[0] == "high" and seen[-1] == "auto"


# ── What auto comes to (models/auto_effort.py) ───────────────────────────────

@pytest.mark.parametrize("text,level", [
    ("rename getUser to fetchUser", "low"), ("Fix the typo in README", "low"), ("where is the login form?", "low"),
    ("please bump the version to 1.2.0", "low"), ("change the button label to Save", "low"),
    ("add a dark mode toggle", None), ("the login button does nothing when I click it", None),
    ("rename getUser to fetchUser, then work out why the tests fail", "medium"),
    ("rename x and explain how it is used", None), ("fix the typo\nand add retries to the client", None),
    ("refactor the auth module", "medium"), ("why does the sync job hang on Mondays", "medium"),
    ("update a.py, b.py, src/c.ts and d.css to match", "medium"), ("word " * 300, "medium"), ("", None)])
def test_only_the_plainly_small_and_the_plainly_big_are_told_apart_in_code(text, level):
    assert auto_effort.choose(text, code=True) == level


@pytest.mark.parametrize("text,level", [
    ("translate this to French: good morning", "low"), ("thanks!", "low"), ("fix my grammar: he go home", "low"),
    ("how many primes are below 100?", None), ("what should I cook tonight", None), ("rename getUser to fetchUser", None),
    ("prove that the square root of 2 is irrational", "medium"), ("hello, can you check my tax return for mistakes in it", None)])
def test_a_chat_has_its_own_small_things(text, level):
    assert auto_effort.choose(text, code=False) == level


def test_a_plan_is_thought_about():
    assert auto_effort.choose("add a dark mode toggle", code=True, mode="plan") == "medium"


def test_automatic_reaches_a_hosted_model_only_and_never_beats_a_choice(fake, monkeypatch):
    with gateway.effort(None, "medium"):
        assert gateway.effort_for_request(is_local=False) == "medium"
        assert gateway.effort_for_request(is_local=True) == "auto"
        "".join(_ollama(fake).stream(MSGS))
        assert "think" not in fake.requests[-1][1]
    with gateway.effort("low", "medium"):
        assert gateway.effort_for_request(is_local=False) == "low"
        gateway.think_harder()
        assert gateway.effort_for_request(is_local=False) == "low"
    with gateway.effort(None, "low"):
        gateway.think_harder()
        assert gateway.effort_for_request(is_local=False) == "medium"
    assert gateway.effort_for_request(is_local=False) == "auto"


def test_a_model_that_refuses_the_level_is_not_asked_with_it_again():
    f = _Fake(refuse_reasoning=True)
    try:
        p = gateway.OpenAICompatProvider(f"{f.url}/v1", "k", "plain-model", kind="openai")
        for _ in range(3):
            with gateway.effort("medium"):
                assert "".join(p.stream(MSGS)) == "ok"
        assert ["reasoning_effort" in body for _path, body in f.requests] == [True, False, False, False]
    finally:
        f.server.shutdown()
