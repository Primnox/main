"""code_browser (coding/tools.py): the Code agent opens a page in Primnox's
built-in browser and reads it back; the system prompt tells it the browser
is there."""
from __future__ import annotations

import http.server
import threading
from pathlib import Path

import pytest

from primnox2.coding import sessions, tools as code_tools
from primnox2.tools.registry import ToolContext
from primnox2.tools.runtime import system_prompt

PAGE = b"<html><head><title>My app</title><style>x{}</style></head><body><h1>Hello there</h1><script>1</script></body></html>"


@pytest.fixture
def server():
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            body, code = (PAGE, 200) if self.path == "/" else (b"nope", 404)
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()


@pytest.fixture
def ctx(tmp_path: Path) -> ToolContext:
    return ToolContext(conversation_id=sessions.create(str(tmp_path))["id"])


def test_prompt_says_the_browser_is_built_in(ctx):
    prompt = system_prompt(conversation_id=ctx.conversation_id)
    assert "code_browser" in prompt and "built in" in prompt


def test_opens_a_port_and_reads_the_page(ctx, server):
    r = code_tools._browser({"url": str(server)}, ctx)
    assert r["status"] == "success"
    assert r["url"] == f"http://localhost:{server}/"
    assert "title: My app" in r["output"] and "Hello there" in r["output"]
    assert "x{}" not in r["output"] and "<h1>" not in r["output"]


def test_a_missing_page_is_an_error_with_its_status(ctx, server):
    r = code_tools._browser({"url": f"127.0.0.1:{server}/gone"}, ctx)
    assert r["status"] == "error" and "HTTP 404" in r["output"]


def test_nothing_listening_says_to_start_the_server(ctx):
    r = code_tools._browser({"url": "http://127.0.0.1:9/"}, ctx)
    assert r["status"] == "error" and "start it" in r["output"]


def test_refuses_what_is_not_a_web_address(ctx):
    r = code_tools._browser({"url": "file:///etc/passwd"}, ctx)
    assert r["status"] != "success"
