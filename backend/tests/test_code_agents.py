"""code_agent: read-only helpers that look through the project (coding/agents.py)."""
from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from primnox2.coding import agents, sessions
from primnox2.coding import tools as code_tools
from primnox2.kernel.events import bus
from primnox2.models import gateway
from primnox2.tools.registry import ToolContext


@pytest.fixture
def ctx(tmp_path: Path) -> ToolContext:
    (tmp_path / "auth.py").write_text("def login(user):\n    return check(user)\n", encoding="utf-8")
    (tmp_path / "cache.py").write_text("CACHE = {}\ndef put(k, v):\n    CACHE[k] = v\n", encoding="utf-8")
    return ToolContext(job_id="job_x", conversation_id=sessions.create(str(tmp_path))["id"])


def _fake(monkeypatch, *, delay=0.0, misbehave=False):
    seen = {"threads": set(), "systems": []}

    def stream(messages, usage=None, **_):
        seen["threads"].add(threading.get_ident())
        seen["systems"].append(messages[0]["content"])
        time.sleep(delay)
        task = messages[1]["content"]
        last = messages[-1]["content"]
        if len(messages) == 2:
            if misbehave:
                yield '<tool name="code_write">{"path": "x.py", "content": "boom"}</tool>'
            else:
                pattern = "login" if "auth" in task else "CACHE"
                yield f'<tool name="code_search">{{"pattern": "{pattern}"}}</tool>'
        else:
            yield f"Report for '{task}'. Saw: {last.splitlines()[0][:80]}"
    monkeypatch.setattr(gateway, "stream_completion", stream)
    return seen


def test_helpers_run_at_once_and_each_report_comes_back(ctx, monkeypatch):
    seen = _fake(monkeypatch, delay=0.3)
    lines = []
    real = bus.emit
    monkeypatch.setattr(bus, "emit", lambda kind, p, **kw: lines.append(p["line"]) if kind == "code.output" else real(kind, p, **kw))
    started = time.monotonic()
    out = code_tools._agent({"tasks": ["Where is auth handled?", "What writes the cache?"]}, ctx)
    took = time.monotonic() - started
    assert out["status"] == "success" and out["summary"] == "2 helpers reported back"
    assert "## Helper 1: Where is auth handled?" in out["output"]
    assert "Report for 'What writes the cache?'" in out["output"]
    assert "[tool code_search] success" in out["output"]
    assert took < 1.1                       # 2 helpers x 2 calls x 0.3s, side by side
    assert len(seen["threads"]) == 2
    assert any(l.startswith("[1] Search “login”") for l in lines)
    assert any(l.startswith("[2] Search “CACHE”") for l in lines)
    assert "helper 1 of 2" in seen["systems"][0] or "helper 2 of 2" in seen["systems"][0]


def test_helpers_can_only_look(ctx, monkeypatch, tmp_path):
    _fake(monkeypatch, misbehave=True)
    out = code_tools._agent({"tasks": "Fix auth"}, ctx)
    assert "not available: a helper can only use" in out["output"]
    assert not (tmp_path / "x.py").exists()


def test_limits(ctx, monkeypatch):
    _fake(monkeypatch)
    assert code_tools._agent({"tasks": []}, ctx)["status"] == "error"
    assert code_tools._agent({"tasks": ["a", "b", "c", "d"]}, ctx)["status"] == "error"


def test_a_helper_that_never_stops_is_made_to_report(ctx, monkeypatch):
    calls = {"n": 0}

    def stream(messages, usage=None, **_):
        calls["n"] += 1
        if "No more tool calls" in messages[-1]["content"]:
            yield "Ran out of steps; login is in auth.py:1."
        else:
            yield '<tool name="code_list">{}</tool>'
    monkeypatch.setattr(gateway, "stream_completion", stream)
    out = code_tools._agent({"tasks": ["Find login"]}, ctx)
    assert out["output"] == "Ran out of steps; login is in auth.py:1."
    assert calls["n"] == agents.MAX_STEPS + 1


def test_the_session_prompt_offers_helpers(ctx):
    from primnox2.tools.runtime import system_prompt
    prompt = system_prompt(conversation_id=ctx.conversation_id)
    assert '<tool name="code_agent">' in prompt and "send code_agent" in prompt


def test_what_each_helper_spent_is_counted(ctx, monkeypatch):
    """2026-12-21: every helper call passed usage={} and its tokens were lost."""
    def stream(messages, usage=None, **_):
        if usage is not None:
            usage.update({"input_tokens": 100, "output_tokens": 10, "cache_read_input_tokens": 900,
                          "cost_usd": 0.001, "model": "deepseek"})
        yield "Report." if len(messages) > 2 else '<tool name="code_search">{"pattern": "CACHE"}</tool>'
    monkeypatch.setattr(gateway, "stream_completion", stream)
    out = code_tools._agent({"tasks": ["Where is auth?", "What writes the cache?"]}, ctx)
    assert out["summary"] == "2 helpers reported back"             # counted, and not put in front of the person
    assert out["usage"]["model_calls"] == 4 and out["usage"]["cache_read_input_tokens"] == 3600
    assert [h["usage"]["model_calls"] for h in out["helpers"]] == [2, 2]
