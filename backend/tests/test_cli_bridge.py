"""The bridge to the Codex CLI, driven by a fake `codex`."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

FAKE_CODEX = r"""
import json, os, sys
said = sys.stdin.read()
reply = os.environ.get("FAKE_CODEX_REPLY") or json.dumps({"stdin": said, "files": os.listdir(".")})
print(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": reply}}))
"""


@pytest.fixture
def bridge(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("cli_bridge_with_a_fake_codex", BACKEND / "cli_bridge.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    script = tmp_path / "fake_codex.py"
    script.write_text(FAKE_CODEX, encoding="utf-8")
    monkeypatch.setattr(mod.clis, "find", lambda cli: "fake-codex")
    monkeypatch.setattr(mod.clis, "build_argv", lambda *a, **k: [sys.executable, str(script)])
    with TestClient(mod.app, headers={"Authorization": f"Bearer {mod.clis.bridge_key()}"}) as client:
        yield client


def ask(bridge, path="/codex/v1/chat/completions", **body):
    return bridge.post(path, json={"messages": [{"role": "system", "content": "be brief"}, {"role": "user", "content": "hi"}], **body})


def test_codex_gets_the_instructions_and_an_empty_folder(bridge):
    got = json.loads(ask(bridge).json()["choices"][0]["message"]["content"])
    assert got == {"stdin": "be brief\n\nhi", "files": []}


def test_a_tool_call_comes_back_as_one(bridge, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_REPLY", '<tool_call>{"name": "read_file", "arguments": {"path": "a.txt"}}</tool_call>')
    choice = ask(bridge, tools=[{"function": {"name": "read_file"}}]).json()["choices"][0]
    assert choice["finish_reason"] == "tool_calls"
    assert choice["message"]["tool_calls"][0]["function"]["name"] == "read_file"


@pytest.mark.parametrize("path,who", [("/v1", "Anthropic"), ("/claude/v1", "Anthropic"), ("/agy/v1", "Google")])
def test_a_claude_plan_and_antigravity_are_refused_with_the_reason(bridge, path, who):
    """Here as well as in Primnox: a program that kept the old address is told why."""
    for got in (ask(bridge, f"{path}/chat/completions"), bridge.get(f"{path}/models")):
        assert got.status_code == 410 and who in got.json()["detail"]


@pytest.mark.parametrize("headers", [
    {"Authorization": ""}, {"Authorization": "Bearer wrong"},
    {"Authorization": "", "Origin": "https://evil.example", "Content-Type": "text/plain"},
])
def test_a_web_page_or_another_program_can_not_use_the_plan_or_stop_the_bridge(bridge, monkeypatch, headers):
    """Until 2026-12-27 it asked for nothing: any page a browser had open could spend the person's plan."""
    monkeypatch.setattr("os._exit", lambda code: pytest.fail("the bridge was stopped"))
    for path in ("/codex/v1/chat/completions", "/quit"):
        got = bridge.post(path, content='{"messages": [{"role": "user", "content": "hi"}]}', headers=headers)
        assert got.status_code == 401 and "Open Primnox" in got.json()["detail"]


def test_a_name_nobody_knows_is_a_404(bridge):
    assert ask(bridge, "/nope/v1/chat/completions").status_code == 404
    assert bridge.get("/health").json()["clis"] == ["codex"]


def test_a_refused_program_hears_why_and_is_not_waited_for():
    """Answered before its question had arrived, it was told "connection aborted" now and then (2026-12-28)."""
    import asyncio
    import time
    spec = importlib.util.spec_from_file_location("cli_bridge_hears", BACKEND / "cli_bridge.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class Sent:
        def __init__(self, parts, gap=0.0):
            self.parts, self.gap, self.read = parts, gap, 0

        async def stream(self):
            for part in self.parts:
                await asyncio.sleep(self.gap)
                self.read += 1
                yield part

    whole = Sent([b"a" * 1000] * 5)
    asyncio.run(mod._hear_out(whole))
    assert whole.read == 5
    # Whoever this is has no key: not a great deal is read, and nobody is waited for.
    endless = Sent([b"a" * 100_000] * 1000)
    asyncio.run(mod._hear_out(endless))
    assert endless.read <= 11
    began = time.monotonic()
    asyncio.run(mod._hear_out(Sent([b"a"] * 1000, gap=0.05), within=0.2))
    assert time.monotonic() - began < 2
