"""Who the bridge to the subscriptions answers, how it is started, and when it goes (claude_code_bridge.py,
settings/cli_connections.py).

It spends the person's plan. Until 2026-12-26 it answered whoever asked: posing as another website got a chat, and
"quit" was obeyed. And the installed app had no bridge at all, nor a way to start one."""
from __future__ import annotations

import importlib.util
import json
import os
import socket
import subprocess
import sys
import time
import types
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from primnox2.settings import cli_connections as cc

BACKEND = Path(__file__).resolve().parents[1]
KEY = "the-key-of-this-launch"
MINE = {cc.KEY_HEADER: KEY}
CHAT = {"model": "sonnet", "messages": [{"role": "user", "content": "hi"}]}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def load(name="claude_code_bridge_guarded"):
    spec = importlib.util.spec_from_file_location(name, BACKEND / "claude_code_bridge.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def bridge(monkeypatch):
    monkeypatch.setattr(cc, "GIVEN_KEY", KEY)
    mod = load()
    asked = []

    async def run(model, system, prompt, cli_id="claude"):
        asked.append(prompt)
        return "OK"

    monkeypatch.setattr(mod, "_run", run)
    monkeypatch.setattr(mod.os, "_exit", lambda code: asked.append("gone"))
    with TestClient(mod.app, base_url="http://127.0.0.1:4119") as c:
        c.asked = asked
        yield c


# ── who may ask ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("headers", [
    {"Origin": "https://evil.example"}, {"Origin": "null"}, {"Origin": "http://127.0.0.1:4119"}, {"Origin": "http://tauri.localhost"},
    {"Host": "evil.example:4119"}, {"Host": "evil.example"},
])
def test_a_web_page_is_refused_whatever_it_knows(bridge, headers):
    for path, body in (("/v1/chat/completions", CHAT), ("/codex/v1/chat/completions", CHAT), ("/quit", {}), ("/agy/warm", {})):
        r = bridge.post(path, json=body, headers={**MINE, **headers})
        assert r.status_code == 403 and "access-control-allow-origin" not in r.headers
        # As a page can without being asked first: no JSON type, nothing to preflight.
        assert bridge.post(path, content=json.dumps(body), headers={**headers, "Content-Type": "text/plain"}).status_code == 403
    assert bridge.options("/v1/chat/completions", headers=headers).status_code == 403
    assert bridge.asked == []


def test_a_program_without_the_key_is_refused(bridge):
    for headers in ({}, {cc.KEY_HEADER: "guess"}, {cc.KEY_HEADER: ""}, {"Authorization": f"Bearer {KEY}"}):
        for path in ("/v1/chat/completions", "/quit", "/agy/warm", "/agy/v1/chat/completions"):
            r = bridge.post(path, json=CHAT, headers=headers)
            assert r.status_code == 401 and KEY not in r.text
    assert bridge.asked == []


def test_the_primnox_that_started_it_is_answered(bridge):
    r = bridge.post("/v1/chat/completions", json=CHAT, headers=MINE)
    assert r.status_code == 200 and r.json()["choices"][0]["message"]["content"] == "OK"


def test_what_says_nothing_is_open_and_health_says_whose_it_is(bridge):
    assert bridge.get("/v1/models").status_code == bridge.get("/agy/v1/models").status_code == 200
    assert bridge.get("/health").json()["yours"] is False
    assert bridge.get("/health", headers=MINE).json()["yours"] is True


def test_started_by_hand_it_has_no_key_and_still_answers_no_page(monkeypatch):
    monkeypatch.setattr(cc, "GIVEN_KEY", "")
    mod = load()
    ask = lambda **h: mod.refused("POST", "/v1/chat/completions", {"host": "127.0.0.1:4119", **h})       # noqa: E731
    assert ask() is None
    assert ask(origin="https://evil.example")[0] == 403 and ask(host="evil.example")[0] == 403


# ── the key goes to the bridge and nowhere else ──────────────────────────────
def test_every_request_to_a_model_through_the_bridge_says_the_key(monkeypatch):
    from primnox2.models import gateway
    said = lambda url: gateway._BridgeKey().http_request(urllib.request.Request(url)).unredirected_hdrs        # noqa: E731
    name = cc.KEY_HEADER.capitalize()
    assert said(cc._bridge_base() + "/codex/v1/chat/completions")[name] == cc.BRIDGE_KEY
    for other in ("http://127.0.0.1:11434/v1/chat/completions", f"http://127.0.0.1:{cc.BRIDGE_PORT}0/v1",
                  f"http://127.0.0.1:{cc.BRIDGE_PORT}@evil.example/", "http://example.com/v1"):
        assert name not in said(other)
    assert any(isinstance(h, gateway._BridgeKey) for h in urllib.request._opener.handlers)


def test_the_key_is_not_in_the_environment_of_what_it_starts():
    out = subprocess.run([sys.executable, "-c", "from primnox2.settings import cli_connections as c; import os, json;"
                          "print(json.dumps([c.GIVEN_KEY, c.BRIDGE_KEY, c.KEY_ENV in os.environ, c.KEY_ENV in c.clean_env()]))"],
                         cwd=BACKEND, env={**os.environ, cc.KEY_ENV: KEY}, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout.splitlines()[-1]) == [KEY, KEY, False, False]


# ── starting one ─────────────────────────────────────────────────────────────
def test_the_installed_app_starts_itself_as_the_bridge(monkeypatch, tmp_path):
    exe = tmp_path / "primnox_backend.exe"
    exe.write_text("")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    assert cc._bridge_argv() == [str(exe), "--bridge"]
    assert cc.bridge_code() == str(exe.stat().st_mtime_ns), "an update is a new bridge"


def test_the_build_reads_the_bridge_in():
    entry = (BACKEND / "pyinstaller_entry.py").read_text(encoding="utf-8")
    assert "\n    import claude_code_bridge" in entry, "PyInstaller packs what the entry imports"
    # Before the engine is imported: a bridge that opened the database would be a second engine.
    assert entry.index("claude_code_bridge.main()") < entry.index("from primnox2.app import app")


def _get(url, headers=None, data=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers or {}), timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def _gone(port, within=8.0) -> bool:
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)):
                return True
        time.sleep(0.1)
    return False


def test_a_real_one_is_started_used_guarded_and_stopped(monkeypatch):
    port = free_port()
    monkeypatch.setattr(cc, "BRIDGE_PORT", port)
    try:
        assert cc.ensure_bridge() and cc.ensure_bridge(), "and asked again, the same one"
        base = cc._bridge_base()
        body = json.dumps(CHAT).encode()
        assert _get(f"{base}/quit", {"Origin": "https://evil.example"}, b"{}")[0] == 403
        assert _get(f"{base}/quit", {"Content-Type": "application/json"}, b"{}")[0] in (401, 200) and cc.bridge_healthy()
        assert _get(f"{base}/v1/chat/completions", {cc.KEY_HEADER: "guess"}, body)[0] == 401
    finally:
        cc.stop_bridge()
    assert _gone(port)


@pytest.mark.parametrize("how", ["ends", "is killed"])
def test_it_goes_with_the_primnox_that_started_it(how, tmp_path):
    port = free_port()
    code = ("import time\nfrom primnox2.settings import cli_connections as c\n"
            "print('up' if c.ensure_bridge() else 'down', flush=True)\n" + ("" if how == "ends" else "time.sleep(60)\n"))
    owner = subprocess.Popen([sys.executable, "-c", code], cwd=BACKEND, stdout=subprocess.PIPE, text=True,
                             env={**os.environ, "CLAUDE_BRIDGE_PORT": str(port)})
    try:
        assert owner.stdout.readline().strip() == "up"
        if how == "is killed":
            owner.kill()
        owner.wait(10)
        assert _gone(port), "it stayed, holding the port and, in the installed app, the files of the next update"
    finally:
        owner.kill()


# ── when there is none ───────────────────────────────────────────────────────
@pytest.mark.parametrize("answer, says", [
    ({"yours": False, "clis": []}, "Another Primnox"), ({}, "Another program is using port"), (None, "Restart Primnox"),
])
def test_why_there_is_none_is_what_is_so(monkeypatch, answer, says):
    monkeypatch.setattr(cc, "BRIDGE_PORT", free_port())
    monkeypatch.setattr(cc, "_ask_health", lambda: answer)
    assert says in cc.why_no_bridge()


def test_another_primnoxs_bridge_is_waited_for_and_not_used(monkeypatch):
    left = iter([{"yours": False, "clis": []}] * 3 + [None] * 2)
    now = types.SimpleNamespace(up=False)
    monkeypatch.setattr(cc, "_retire_stale_bridge", lambda: None)
    monkeypatch.setattr(cc, "_ask_health", lambda: {"yours": True, "clis": []} if now.up else next(left))

    def start(argv, **kw):
        now.up = True
        assert kw["env"][cc.KEY_ENV] == cc.BRIDGE_KEY and kw["env"][cc.OWNER_ENV] == str(os.getpid())
        return types.SimpleNamespace(poll=lambda: None)

    monkeypatch.setattr(cc.subprocess, "Popen", start)
    monkeypatch.setattr(cc, "_started", None)
    assert cc.ensure_bridge() and now.up


# ── what it leaves ───────────────────────────────────────────────────────────
def test_a_reply_it_could_not_read_is_in_no_file(tmp_path, monkeypatch, caplog):
    mod = load()
    monkeypatch.setattr(mod.tempfile, "tempdir", str(tmp_path))
    mod._parse_calls('Asha is ill. <tool_call>{"name": "remember", "text": "divorce lawyer"')
    assert list(tmp_path.iterdir()) == []
    assert "<tool_call" in caplog.text and "divorce" not in caplog.text and "Asha" not in caplog.text


def test_what_one_that_was_cut_off_left_is_cleared(tmp_path, monkeypatch):
    mod = load()
    monkeypatch.setattr(mod.tempfile, "tempdir", str(tmp_path))
    old, new, others = (tmp_path / n for n in ("claude-bridge-unparsed-x.txt", "claude-bridge-y.md", "my-bridge-plans.txt"))
    for f in (old, new, others):
        f.write_text("words")
    (folder := tmp_path / "agy-bridge-z").mkdir()
    for f in (old, others, folder):
        os.utime(f, (time.time() - 7200,) * 2)
    mod._sweep()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["claude-bridge-y.md", "my-bridge-plans.txt"]
