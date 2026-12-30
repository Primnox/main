"""MCP servers in Code sessions (primnox2/mcp) and the memory files (coding/tools.py)."""
from __future__ import annotations

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from primnox2.coding import hooks, sessions
from primnox2.coding import tools as code_tools
from primnox2.mcp import client as mcp_client
from primnox2.mcp import manager as mcp
from primnox2.tools import registry, runtime
from primnox2.tools.registry import ToolContext

FAKE = str(Path(__file__).with_name("fake_mcp_server.py"))


@pytest.fixture(autouse=True)
def _clean():
    yield
    mcp.close_all()
    for f in (mcp._user_file(), mcp._trust_file()):
        if f.exists():
            f.unlink()


def _project(tmp_path: Path, servers: dict) -> Path:
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")
    return tmp_path


def _fake(mode: str = "ok", **extra) -> dict:
    return {"command": sys.executable, "args": [FAKE, mode], **extra}


def _call(conv: str, name: str, args: dict) -> dict:
    token = code_tools.ACTIVE.set(sessions.folder_for(conv))
    try:
        return runtime.execute(name, args, ToolContext(job_id="j", turn_id=None, conversation_id=conv))
    finally:
        code_tools.ACTIVE.reset(token)


# ── configuration and approval ───────────────────────────────────────────────
def test_a_projects_servers_wait_for_approval(tmp_path):
    folder = _project(tmp_path, {"fake": _fake()})
    assert mcp.ensure(folder, wait=5) == []
    st = mcp.status(folder)
    assert st["servers"] == [] and st["waiting"][0]["name"] == "fake"
    mcp.trust(folder)
    servers = mcp.ensure(folder)
    assert [s.state for s in servers] == ["ready"]
    assert [t["name"] for t in servers[0].tools] == ["echo", "fail", "env", "slow", "die"]   # both pages
    # change the file and it waits again, and the server is stopped
    _project(tmp_path, {"fake": _fake(), "other": _fake()})
    assert mcp.ensure(folder, wait=1) == []
    assert mcp.status(folder)["waiting"]


def test_the_persons_own_servers_need_no_approval(tmp_path):
    mcp._user_file().write_text(json.dumps({"mcpServers": {"mine": _fake()}}), encoding="utf-8")
    assert [s.state for s in mcp.ensure(tmp_path)] == ["ready"]


def test_bad_configuration_is_skipped_not_fatal(tmp_path):
    (tmp_path / ".mcp.json").write_text("{nope", encoding="utf-8")
    assert mcp.load(tmp_path).servers == {}
    _project(tmp_path, {"a": {"args": ["x"]}, "b": {"type": "http"}, "c": "nope", "": _fake(),
                        "d e/f": _fake(), "w": {"type": "websocket", "url": "ws://x"}})
    cfg = mcp.load(tmp_path)
    assert sorted(cfg.waiting) == ["d_e_f", "w"]


def test_environment_variables_are_expanded(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_SRC", "hello")
    folder = _project(tmp_path, {"fake": _fake(env={"FAKE_VAR": "${FAKE_SRC}-${MISSING:-dflt}"})})
    mcp.trust(folder)
    conv = sessions.create(str(folder), "edits")["id"]
    mcp.ensure(folder)
    r = _call(conv, "mcp__fake__env", {})
    out, cwd = r["output"].split("|")
    assert out == "hello-dflt" and Path(cwd).resolve() == folder.resolve()


def test_disabled_servers_do_not_start(tmp_path):
    mcp._user_file().write_text(json.dumps({"mcpServers": {"off": {**_fake(), "disabled": True}}}))
    assert mcp.ensure(tmp_path) == []
    assert mcp.status(tmp_path)["servers"][0]["state"] == "off"


# ── calling tools ────────────────────────────────────────────────────────────
@pytest.fixture
def session(tmp_path):
    folder = _project(tmp_path, {"fake": _fake()})
    mcp.trust(folder)
    conv = sessions.create(str(folder), "edits")["id"]
    mcp.ensure(folder)
    return conv, folder


def test_tools_are_registered_with_their_parameters(session):
    spec = registry.get("mcp__fake__echo")
    assert spec.parameters["text"] == {"type": "string", "required": True, "description": "What to say"}
    assert spec.parameters["loud"]["type"] == "boolean"
    assert "One of: plain, fancy" in spec.parameters["style"]["description"]
    assert spec.description.startswith("[fake] ")


def test_tools_are_advertised_only_in_their_session(session, tmp_path_factory):
    conv, folder = session
    assert "mcp__fake__echo" in runtime.system_prompt(conversation_id=conv)
    assert "Use echo for greetings." in runtime.system_prompt(conversation_id=conv)
    other = sessions.create(str(tmp_path_factory.mktemp("other")), "edits")["id"]
    assert "mcp__fake__echo" not in runtime.system_prompt(conversation_id=other)
    assert "mcp__fake__echo" not in runtime.system_prompt()


@pytest.fixture
def many(tmp_path):
    folder = _project(tmp_path, {"fake": _fake("many")})
    mcp.trust(folder)
    assert [s.state for s in mcp.ensure(folder)] == ["ready"]
    return sessions.create(str(folder), mode="auto")["id"]


def test_a_server_with_hundreds_of_tools_gives_all_of_them_by_name(many):
    """2026-12-30: of REA's 288 tools the first 100 were taken, and all it has for a website came after those."""
    prompt = runtime.system_prompt(conversation_id=many)
    listed = prompt.split("MCP servers connected")[1].split("\n\nREA is built in")[0]
    assert "- fake: 247 tools, by name only here, each called as mcp__fake__<name>" in listed
    assert "look_0, look_1," in listed and "look_239, wipe, echo" in listed and listed.rstrip().split("\n")[-2].endswith("page")
    assert '<tool name="mcp__fake__' not in prompt and prompt.count("Looks at something") == 0


def test_a_tool_given_by_name_says_what_it_takes_before_it_runs(many):
    first = _call(many, "mcp__fake__page", {})
    assert first["status"] == "error" and "hasn't run" in first["summary"] and '"enum": ["scripts", "network"]' in first["output"]   # what goes inside, too
    wrong = _call(many, "mcp__fake__page", {"kind": "scripts"})
    assert "unknown argument 'kind'" in wrong["summary"] and "One page of it" in wrong["output"]
    assert _call(many, "mcp__fake__page", {"view": {"kind": "scripts"}})["output"] == 'page ran with {"view": {"kind": "scripts"}}'
    # One that needs nothing isn't run because somebody asked what it is; the second time it is meant.
    assert "Clears what it kept" in _call(many, "mcp__fake__wipe", {})["output"]
    assert _call(many, "mcp__fake__wipe", {})["output"] == "wipe ran with {}"


def test_a_name_that_is_nearly_right_is_put_right_without_listing_hundreds(many):
    said = _call(many, "mcp__fake__pages", {})
    assert "'mcp__fake__page'" in said["summary"] and "look_7" not in said["summary"]


def test_a_page_of_32_kb_arrives_whole():
    page = "x" * 32_700 + "next_offset 40"
    assert mcp_client.result_text({"content": [{"type": "text", "text": page}]})[0] == page


def test_a_call_returns_text_and_marks_other_content(session):
    conv, _ = session
    r = _call(conv, "mcp__fake__echo", {"text": "hi"})
    assert r["status"] == "success" and r["output"] == "echo: hi\n[an image, image/png]"


def test_a_failing_tool_is_an_error(session):
    conv, _ = session
    r = _call(conv, "mcp__fake__fail", {})
    assert r["status"] == "error" and "it broke" in r["output"]


def test_a_missing_argument_is_caught_before_the_server(session):
    conv, _ = session
    assert _call(conv, "mcp__fake__echo", {})["code"] == "invalid_arguments"


def test_a_slow_tool_times_out(session, monkeypatch):
    conv, folder = session
    srv = mcp._server_for(folder, "fake")
    orig = srv.client.call_tool
    monkeypatch.setattr(srv.client, "call_tool", lambda n, a: orig(n, a, timeout=1))
    r = _call(conv, "mcp__fake__slow", {})
    assert r["status"] == "error" and "did not answer" in r["output"]
    assert _call(conv, "mcp__fake__echo", {"text": "still here"})["status"] == "success"


def test_a_server_that_dies_is_started_again(session):
    conv, folder = session
    r = _call(conv, "mcp__fake__die", {})
    assert r["status"] == "error" and "stopped" in r["output"]
    time.sleep(0.3)
    mcp.ensure(folder)
    assert _call(conv, "mcp__fake__echo", {"text": "back"})["output"].startswith("echo: back")


def test_mcp_calls_ask_in_ask_mode_and_follow_rules(session):
    conv, folder = session
    sessions.set_mode(conv, "ask")
    from primnox2.tools import permissions
    asked: list = []
    orig = permissions.broker.request
    permissions.broker.request = lambda **kw: asked.append(kw) or permissions.DENY
    try:
        assert _call(conv, "mcp__fake__echo", {"text": "x"})["status"] == "error" and asked
        asked.clear()
        (folder / ".primnox").mkdir()
        (folder / ".primnox" / "settings.json").write_text(json.dumps(
            {"permissions": {"allow": ["mcp__fake"], "deny": ["mcp__fake__fail"]}}))
        hooks.trust(folder)
        assert _call(conv, "mcp__fake__echo", {"text": "x"})["status"] == "success" and not asked
        assert _call(conv, "mcp__fake__fail", {})["code"] == "blocked_by_rule"
    finally:
        permissions.broker.request = orig


# ── servers that will not start ──────────────────────────────────────────────
def test_a_server_that_crashes_says_why(tmp_path):
    mcp._user_file().write_text(json.dumps({"mcpServers": {"bad": _fake("crash")}}))
    [srv] = mcp.ensure(tmp_path)
    assert srv.state == "failed" and "cannot find config" in srv.error


def test_it_says_why_also_when_its_last_words_come_late(tmp_path, monkeypatch):
    owner = next(c for c in vars(mcp_client).values() if isinstance(c, type) and "_read_err" in vars(c))
    read = owner._read_err
    monkeypatch.setattr(owner, "_read_err", lambda self: (time.sleep(0.3), read(self))[1])
    mcp._user_file().write_text(json.dumps({"mcpServers": {"bad": _fake("crash")}}))
    [srv] = mcp.ensure(tmp_path)
    assert "cannot find config" in srv.error


def test_a_missing_program_says_so(tmp_path):
    mcp._user_file().write_text(json.dumps({"mcpServers": {"bad": {"command": "no-such-program-xyz"}}}))
    [srv] = mcp.ensure(tmp_path)
    assert srv.state == "failed" and "could not start" in srv.error


def test_a_server_that_hangs_does_not_hold_the_request(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_client, "START_TIMEOUT_S", 2)
    mcp._user_file().write_text(json.dumps({"mcpServers": {"slow": _fake("hang")}}))
    t = time.time()
    [srv] = mcp.ensure(tmp_path, wait=0.5)
    assert time.time() - t < 2 and srv.state == "starting"
    assert srv.started.wait(6) and srv.state == "failed" and "did not answer" in srv.error


def test_a_server_stopped_while_starting_is_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_client, "START_TIMEOUT_S", 2)
    mcp._user_file().write_text(json.dumps({"mcpServers": {"slow": _fake("hang")}}))
    [srv] = mcp.ensure(tmp_path, wait=0.3)
    for _ in range(50):
        if srv.client is not None:
            break
        time.sleep(0.05)
    mcp.close_all()
    assert srv.started.wait(6)
    assert srv.client.proc.wait(5) is not None


def test_old_sse_servers_are_explained(tmp_path):
    mcp._user_file().write_text(json.dumps({"mcpServers": {"old": {"type": "sse", "url": "http://127.0.0.1:9/sse"}}}))
    [srv] = mcp.ensure(tmp_path)
    assert srv.state == "failed" and "older SSE transport" in srv.error


# ── HTTP servers ─────────────────────────────────────────────────────────────
class _Handler(BaseHTTPRequestHandler):
    sse = False
    seen_headers: list = []

    def log_message(self, *a):
        pass

    def do_DELETE(self):
        self.send_response(200)
        self.end_headers()

    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Handler.seen_headers.append(dict(self.headers))
        if self.headers.get("Authorization") != "Bearer k":
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b"no key")
            return
        if "id" not in msg:
            self.send_response(202)
            self.end_headers()
            return
        if msg["method"] == "initialize":
            result = {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "h"}}
        elif msg["method"] == "tools/list":
            result = {"tools": [{"name": "add", "inputSchema": {"type": "object", "properties": {
                "a": {"type": "number"}, "b": {"type": "number"}}, "required": ["a", "b"]}}]}
        else:
            a = msg["params"]["arguments"]
            result = {"content": [{"type": "text", "text": str(a["a"] + a["b"])}]}
        body = {"jsonrpc": "2.0", "id": msg["id"], "result": result}
        self.send_response(200)
        self.send_header("Mcp-Session-Id", "sess-1")
        if _Handler.sse:
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b": comment\n\n")
            self.wfile.write(b"event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "method": "notifications/progress",
                                                                    "params": {}}).encode() + b"\n\n")
            self.wfile.write(b"data: " + json.dumps(body).encode() + b"\n\n")
        else:
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())


@pytest.fixture
def http_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/mcp"
    server.shutdown()


@pytest.mark.parametrize("sse", [False, True])
def test_an_http_server(tmp_path, http_url, sse, monkeypatch):
    monkeypatch.setattr(_Handler, "sse", sse)
    monkeypatch.setenv("HTTP_KEY", "k")
    mcp._user_file().write_text(json.dumps({"mcpServers": {"calc": {
        "type": "http", "url": http_url, "headers": {"Authorization": "Bearer ${HTTP_KEY}"}}}}))
    conv = sessions.create(str(tmp_path), "edits")["id"]
    [srv] = mcp.ensure(tmp_path)
    assert srv.state == "ready", srv.error
    assert _call(conv, "mcp__calc__add", {"a": 2, "b": 3})["output"] == "5"
    assert _Handler.seen_headers[-1].get("Mcp-Session-Id") == "sess-1"


def test_an_http_server_without_its_key(tmp_path, http_url):
    mcp._user_file().write_text(json.dumps({"mcpServers": {"calc": {"type": "http", "url": http_url}}}))
    [srv] = mcp.ensure(tmp_path)
    assert srv.state == "failed" and "401" in srv.error and "key" in srv.error


# ── memory files ─────────────────────────────────────────────────────────────
def test_the_persons_own_file_is_read_in_every_project(tmp_path):
    mine = code_tools.user_memory_file()
    try:
        mine.write_text("- I use tabs\n", encoding="utf-8")
        (tmp_path / "PRIMNOX.md").write_text("- project rule\n", encoding="utf-8")
        found = code_tools.project_instructions_all(tmp_path)
        assert [n for n, _ in found] == [code_tools.USER_MEMORY_NAME, "PRIMNOX.md"]
    finally:
        mine.unlink()


def test_memory_read_write_and_remember_scopes(tmp_path):
    mine = code_tools.user_memory_file()
    try:
        assert code_tools.read_memory(tmp_path)["exists"] is False
        r = code_tools.write_memory(tmp_path, "# Rules\r\n- one", "project")
        assert r["text"] == "# Rules\n- one\n" and r["file"] == "PRIMNOX.md"
        assert code_tools.remember(tmp_path, "everywhere", "user") == code_tools.USER_MEMORY_NAME
        assert mine.read_text().endswith("- everywhere\n")
        (tmp_path / "PRIMNOX.md").unlink()
        (tmp_path / "CLAUDE.md").write_text("x\n")
        assert code_tools.read_memory(tmp_path)["file"] == "CLAUDE.md"
        with pytest.raises(ValueError):
            code_tools.read_memory(tmp_path, "team")
        with pytest.raises(ValueError):
            code_tools.write_memory(tmp_path, "x" * (code_tools.MAX_MEMORY_FILE_CHARS + 1))
    finally:
        if mine.exists():
            mine.unlink()


@pytest.mark.parametrize("elsewhere", [True, False])
def test_a_servers_keys_do_not_follow_a_redirect_to_another_host(elsewhere):
    """httpx drops only Authorization on the way out. X-API-Key, how most servers are given a key,
    went on to wherever the server pointed (2026-12-22)."""
    seen = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}))
            if self.path == "/mcp":
                host = "localhost" if elsewhere else "127.0.0.1"
                self.send_response(307)
                self.send_header("Location", f"http://{host}:{self.server.server_port}/moved")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            out = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": {"ok": True}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *_):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client = mcp_client.HttpClient("t", f"http://127.0.0.1:{server.server_port}/mcp",
                                   headers={"X-API-Key": "SECRET", "Authorization": "Bearer SECRET", "X-Team": "SECRET"})
    client.session_id = "SECRET"
    try:
        assert client.request("x") == {"ok": True}      # the redirect itself still works
    finally:
        client.close()
        server.shutdown()
    first, moved = (h for p, h in seen if p in ("/mcp", "/moved"))
    assert first["x-api-key"] == "SECRET" and first["mcp-session-id"] == "SECRET"
    if elsewhere:
        assert "SECRET" not in str(moved)
    else:
        assert moved["x-api-key"] == "SECRET"
