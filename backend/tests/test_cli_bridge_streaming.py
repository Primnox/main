"""The bridge's live stream for Antigravity, driven by a fake `agy`.

The fake is a small script that prints Antigravity's stream-json lines with a
pause between them, so the tests can tell text that arrives as it is written
from text that arrives all at once at the end.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest
from fastapi import HTTPException

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

FAKE_AGY = r'''
import json, os, sys, time
time.sleep(float(os.environ.get("FAKE_AGY_START", "0")))  # the real one's init, before it reads stdin
sys.stdin.read()
mode = os.environ["FAKE_AGY_MODE"]
if mode == "refuse":
    sys.stderr.write("Eligibility check failed: Your current account is not eligible for Antigravity.")
    sys.exit(1)
pieces = json.loads(os.environ["FAKE_AGY_PIECES"])
for piece in pieces:
    print(json.dumps({"event": "step_update", "step_update": {
        "step_type": "agent_response", "state": "ACTIVE", "text_delta": piece}}), flush=True)
    time.sleep(float(os.environ.get("FAKE_AGY_PAUSE", "0.3")))
print(json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": "".join(pieces)}}), flush=True)
'''


@pytest.fixture
def bridge(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("claude_code_bridge_streaming", BACKEND / "claude_code_bridge.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    script = tmp_path / "fake_agy.py"
    script.write_text(FAKE_AGY, encoding="utf-8")
    monkeypatch.setattr(mod.clis, "find", lambda cli: "fake-agy")
    monkeypatch.setattr(mod.clis, "build_argv", lambda *a, **k: [sys.executable, str(script)])
    # Each test runs its own event loop, which a waiting process cannot outlive;
    # the tests that are about the waiting process turn it on themselves.
    monkeypatch.setattr(mod, "WARM_ON", False)
    yield mod
    mod._WARM.close()


def run_stream(bridge, monkeypatch, pieces, *, has_tools=False, mode="ok", pause="0.3"):
    monkeypatch.setenv("FAKE_AGY_MODE", mode)
    monkeypatch.setenv("FAKE_AGY_PIECES", json.dumps(pieces))
    monkeypatch.setenv("FAKE_AGY_PAUSE", pause)

    async def go():
        started = time.monotonic()
        response = await bridge._chat_streaming_agy({}, "default", "", "hi", has_tools)
        chunks = []
        async for raw in response.body_iterator:
            chunks.append((time.monotonic() - started, raw))
        return chunks

    return asyncio.run(go())


def events(chunks):
    out = []
    for at, raw in chunks:
        raw = raw.decode() if isinstance(raw, bytes) else raw
        for block in raw.split("\n\n"):
            if block.startswith("data: ") and block != "data: [DONE]":
                out.append((at, json.loads(block[6:])["choices"][0]))
    return out


def test_text_reaches_the_client_while_the_cli_is_still_writing(bridge, monkeypatch):
    chunks = run_stream(bridge, monkeypatch, ["Waves ", "roll ", "in."])
    texts = [(at, c["delta"]["content"]) for at, c in events(chunks) if c["delta"].get("content")]
    assert [t for _, t in texts] == ["Waves ", "roll ", "in."]
    assert texts[0][0] < texts[-1][0] - 0.3, "the first piece must arrive well before the last"


def test_the_stream_ends_with_a_stop_and_done(bridge, monkeypatch):
    chunks = run_stream(bridge, monkeypatch, ["Hi."], pause="0")
    assert events(chunks)[-1][1]["finish_reason"] == "stop"
    last = chunks[-1][1]
    assert (last.decode() if isinstance(last, bytes) else last).strip() == "data: [DONE]"


def test_tool_markup_is_held_back_and_arrives_as_a_tool_call(bridge, monkeypatch):
    call = '<tool_call>{"name": "read_file", "arguments": {"path": "a.txt"}}</tool_call>'
    chunks = run_stream(bridge, monkeypatch, ["Let me look. ", call[:20], call[20:]], has_tools=True)
    evs = [c for _, c in events(chunks)]
    shown = "".join(c["delta"].get("content") or "" for c in evs)
    assert "<tool_call" not in shown and shown.strip() == "Let me look."
    calls = [t for c in evs for t in c["delta"].get("tool_calls", [])]
    assert calls and calls[0]["function"]["name"] == "read_file"
    assert evs[-1]["finish_reason"] == "tool_calls"


def test_a_refusal_before_any_text_is_an_http_error_not_an_empty_stream(bridge, monkeypatch):
    with pytest.raises(HTTPException) as err:
        run_stream(bridge, monkeypatch, [], mode="refuse")
    assert err.value.status_code == 502
    assert "not eligible" in err.value.detail.lower() or "verify" in err.value.detail.lower()


def test_without_tools_everything_streams_including_angle_brackets(bridge, monkeypatch):
    chunks = run_stream(bridge, monkeypatch, ["if a ", "< b ", "then."], pause="0")
    shown = "".join(c["delta"].get("content") or "" for _, c in events(chunks))
    assert shown == "if a < b then."



async def _first_text_after(bridge, started):
    response = await bridge._chat_streaming_agy({}, "default", "", "hi", False)
    async for raw in response.body_iterator:
        raw = raw.decode() if isinstance(raw, bytes) else raw
        if '"content": "OK"' in raw:
            return time.monotonic() - started
    raise AssertionError("no text came")


def test_the_next_reply_meets_an_agy_that_has_already_started(bridge, monkeypatch):
    """The real agy spends 6-7 s starting before it reads the prompt."""
    monkeypatch.setattr(bridge, "WARM_ON", True)
    monkeypatch.setenv("FAKE_AGY_MODE", "ok")
    monkeypatch.setenv("FAKE_AGY_PIECES", json.dumps(["OK"]))
    monkeypatch.setenv("FAKE_AGY_PAUSE", "0")
    monkeypatch.setenv("FAKE_AGY_START", "1.0")

    async def go():
        cold = await _first_text_after(bridge, time.monotonic())
        await asyncio.sleep(1.5)  # the one started for next time gets through its start
        warm = await _first_text_after(bridge, time.monotonic())
        await bridge._WARM.aclose()
        return cold, warm

    cold, warm = asyncio.run(go())
    assert cold >= 1.0
    assert warm < 0.6, f"a started agy should answer at once, took {warm:.2f}s"


def test_a_waiting_agy_started_for_another_command_is_let_go(bridge, monkeypatch):
    monkeypatch.setattr(bridge, "WARM_ON", True)
    wait = [sys.executable, "-c", "import sys; sys.stdin.read()"]

    async def go():
        warm = bridge._WarmAgy()
        warm.last = wait
        warm.refill()
        await warm._spawning
        old = warm.proc
        assert old is not None and warm.take([sys.executable, "-c", "print(1)"]) is None
        await old.wait()
        assert warm.proc is None and warm.last[-1] == "print(1)"
        await warm.aclose()

    asyncio.run(go())


def test_a_waiting_agy_that_has_grown_old_is_not_used(bridge, monkeypatch):
    monkeypatch.setattr(bridge, "WARM_ON", True)
    wait = [sys.executable, "-c", "import sys; sys.stdin.read()"]

    async def go():
        warm = bridge._WarmAgy()
        warm.last = wait
        warm.refill()
        await warm._spawning
        warm.born -= bridge.WARM_MAX_AGE_S + 1
        old = warm.proc
        assert warm.take(wait) is None
        await old.wait()
        await warm.aclose()

    asyncio.run(go())


def test_nothing_is_kept_waiting_when_it_is_turned_off(bridge, monkeypatch):
    async def go():
        warm = bridge._WarmAgy()
        warm.last = [sys.executable, "-c", "import sys; sys.stdin.read()"]
        warm.refill()
        return warm._spawning

    assert asyncio.run(go()) is None



def test_a_waiting_agy_is_let_go_after_a_long_idle(bridge, monkeypatch):
    monkeypatch.setattr(bridge, "WARM_ON", True)
    monkeypatch.setattr(bridge, "WARM_TEND_S", 0.05)
    wait = [sys.executable, "-c", "import sys; sys.stdin.read()"]

    async def go():
        warm = bridge._WarmAgy()
        warm.last = wait
        warm.refill()
        await warm._spawning
        old = warm.proc
        warm.used_at -= bridge.WARM_IDLE_S + 1
        tending = asyncio.ensure_future(warm.tend())
        await asyncio.sleep(0.3)
        tending.cancel()
        await old.wait()
        assert warm.proc is None and warm.last is None
        await warm.aclose()

    asyncio.run(go())


def test_primnox_can_have_one_started_before_the_first_reply(bridge, monkeypatch):
    monkeypatch.setattr(bridge, "WARM_ON", True)
    started = []
    monkeypatch.setattr(bridge._WarmAgy, "refill", lambda self: started.append(list(self.last)))
    assert bridge._WarmAgy().prime("default") is True
    assert len(started) == 1
    monkeypatch.setattr(bridge.clis, "find", lambda cli: None)
    assert bridge._WarmAgy().prime("default") is False, "nothing to start when agy is not installed"
    monkeypatch.setattr(bridge, "WARM_ON", False)
    assert bridge._WarmAgy().prime("default") is False


def test_asking_for_another_model_replaces_the_one_waiting(bridge, monkeypatch):
    """Primnox warms for the chosen model; one waiting for another would make the next reply cold."""
    monkeypatch.setattr(bridge, "WARM_ON", True)
    old_cmd = [sys.executable, "-c", "import sys; sys.stdin.read()"]
    new_cmd = [sys.executable, "-c", "import sys; sys.stdin.read() # other model"]

    async def go():
        warm = bridge._WarmAgy()
        warm.last = old_cmd
        warm.refill()
        await warm._spawning
        old = warm.proc
        warm.last = new_cmd
        warm.refill()
        await old.wait()
        await warm._spawning
        assert warm.key == tuple(new_cmd)
        await warm.aclose()

    asyncio.run(go())
