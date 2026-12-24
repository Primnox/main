"""A tool server is somebody else's program. One that misbehaves costs its own call, and nothing more."""
from __future__ import annotations

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from primnox2.mcp import client as mcp_client
from primnox2.mcp import manager as mcp
from primnox2.mcp.client import McpError, StdioClient

ANSWERS = {
    "a word": {"result": "hello"}, "an error that is a word": {"error": "bad"}, "a list of nothing": ["x", None],
    "fine": {"result": {"content": [{"type": "text", "text": "fine"}]}}, "bare text": {"result": {"content": "text"}},
}


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200, **headers):
        body = json.dumps(obj).encode()
        self.send_response(code)
        for k, v in {"Content-Type": "application/json", "Content-Length": str(len(body)), **headers}.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(body)

    def do_DELETE(self):
        self._json({})

    def do_POST(self):
        srv = self.server
        msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if msg["method"] == "initialize":
            srv.started += 1
            srv.sessions.add(f"s{srv.started}")
            return self._json({"id": msg["id"], "result": {}}, Mcp_Session_Id=f"s{srv.started}")
        if "id" not in msg:
            return self._json({}, 202)
        if self.headers.get("Mcp-Session-Id") not in srv.sessions:
            return self._json({"error": "no such session"}, 404)
        if srv.mode in ("still here", "endless"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            try:
                while True:
                    self.wfile.write(b": still here\n\n" if srv.mode == "still here" else b"data: " + b"x" * 100_000)
                    self.wfile.flush()
                    time.sleep(0.05 if srv.mode == "still here" else 0)
            except OSError:
                return
        if srv.mode == "in pieces":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            said = json.dumps({"id": msg["id"], "result": {"content": [{"type": "text", "text": "grüß dich"}]}}, ensure_ascii=False)
            for byte in f"event: message\r\ndata: {said}\r\n\r\n".encode():
                self.wfile.write(bytes([byte]))
                self.wfile.flush()
            return
        answer = ANSWERS[srv.mode]
        self._json(answer if isinstance(answer, list) else {"id": msg["id"], **answer})


@pytest.fixture
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.daemon_threads = True
    srv.mode, srv.sessions, srv.started = "fine", set(), 0
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv.client = mcp_client.HttpClient("t", f"http://127.0.0.1:{srv.server_port}/mcp")
    srv.client.initialize()
    yield srv
    srv.client.close()
    srv.shutdown()
    srv.server_close()


@pytest.mark.parametrize("mode", ["a word", "an error that is a word", "a list of nothing"])
def test_an_answer_of_the_wrong_shape_is_an_error_it_can_say(server, mode):
    server.mode = mode
    with pytest.raises(McpError):
        server.client.call_tool("x", {}, timeout=5)


def test_text_given_plainly_is_read(server):
    server.mode = "bare text"
    assert mcp_client.result_text(server.client.call_tool("x", {}, timeout=5)) == ("text", False)


def test_one_that_only_says_it_is_there_is_left_at_the_time_limit(server):
    server.mode = "still here"
    began = time.monotonic()
    with pytest.raises(McpError, match="did not finish"):
        server.client.call_tool("x", {}, timeout=1)
    assert time.monotonic() - began < 4


def test_one_that_never_stops_sending_is_cut_off(server, monkeypatch):
    monkeypatch.setattr(mcp_client, "MAX_ANSWER_BYTES", 1024 * 1024)
    server.mode = "endless"
    with pytest.raises(McpError, match="sent more than"):
        server.client.call_tool("x", {}, timeout=10)


def test_an_answer_that_comes_a_byte_at_a_time_is_whole(server):
    server.mode = "in pieces"
    assert mcp_client.result_text(server.client.call_tool("x", {}, timeout=10))[0] == "grüß dich"


def test_a_server_that_was_restarted_is_joined_again(server):
    server.sessions.clear()
    assert mcp_client.result_text(server.client.call_tool("x", {}, timeout=5))[0] == "fine"
    assert server.started == 2


PROGRAM = """
import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    if m["method"] == "initialize": out = {"id": m["id"], "result": {}}
    elif MODE == "odd ids":
        for i in ([1], {"a": 1}, None, 999): print(json.dumps({"id": i, "result": {}}), flush=True)
        out = {"id": m["id"], "result": {"content": [{"type": "text", "text": "fine"}]}}
    else:
        while True: sys.stdout.write("x" * 100000)
    print(json.dumps(out), flush=True)
"""


def _program(mode: str) -> mcp_client.StdioClient:
    client = mcp_client.StdioClient("p", sys.executable, ["-c", f"MODE = {mode!r}\n{PROGRAM}"])
    client.initialize()
    return client


def test_a_program_that_answers_what_nobody_asked_still_works():
    client = _program("odd ids")
    try:
        for _ in range(2):
            assert mcp_client.result_text(client.call_tool("x", {}, timeout=5))[0] == "fine"
        assert client._pending == {} and client._waiting == set()
    finally:
        client.close()


def test_a_program_that_never_ends_its_line_is_stopped(monkeypatch):
    monkeypatch.setattr(mcp_client, "MAX_ANSWER_BYTES", 1024 * 1024)
    client = _program("endless")
    with pytest.raises(McpError, match="in one message"):
        client.call_tool("x", {}, timeout=10)
    client.close()


def test_two_long_names_that_start_alike_stay_two_tools():
    long = "list_every_repository_collaborator_with_permission_level_"
    a, b = mcp.tool_name("github-enterprise", long + "admin"), mcp.tool_name("github-enterprise", long + "read")
    assert a != b and len(a) == len(b) == mcp.NAME_LIMIT
    assert mcp.tool_name("github", "search") == "mcp__github__search"


ANSWERS_AND_GOES = "import sys,json; m=json.loads(sys.stdin.readline()); print(json.dumps({'jsonrpc':'2.0','id':m['id'],'result':{'said':'yes'}}), flush=True)"


def test_a_server_that_answers_and_goes_is_heard(monkeypatch):
    """The end of the program was seen before its answer was read, on a busy computer: "t has stopped (exit 0)"."""
    read = StdioClient._read_out
    monkeypatch.setattr(StdioClient, "_read_out", lambda self: (time.sleep(0.8), read(self)))
    client = StdioClient("t", sys.executable, ["-c", ANSWERS_AND_GOES])
    try:
        assert client.request("anything", timeout=10) == {"said": "yes"}
    finally:
        client.close()


def test_one_that_goes_without_a_word_is_not_waited_for(monkeypatch):
    """Also when something it left behind holds its output open."""
    monkeypatch.setattr(StdioClient, "_read_out", lambda self: time.sleep(8))
    client = StdioClient("t", sys.executable, ["-c", "import sys; sys.stdin.readline()"])
    began = time.monotonic()
    try:
        with pytest.raises(McpError, match="has stopped"):
            client.request("anything", timeout=20)
    finally:
        client.close()
    assert time.monotonic() - began < 6
