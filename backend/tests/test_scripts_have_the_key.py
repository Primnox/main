"""The person's own scripts, and the benchmark in Settings, still reach the app now that it asks for a key."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def app(tmp_path):
    """Something on a port that writes down the key it is given, and a data folder holding that key."""
    seen = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.headers.get("X-Primnox-Key"))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

        def log_message(self, *_):
            pass
    server = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    (tmp_path / "local-key.json").write_text(json.dumps({"port": server.server_port, "key": "k" * 64}))
    yield f"http://127.0.0.1:{server.server_port}", seen, {**os.environ, "PRIMNOX2_HOME": str(tmp_path)}
    server.shutdown()


@pytest.mark.parametrize("code", [
    "from scripts.harness.client import Backend; assert Backend({url!r}).alive()",
    "from scripts.harness import drawing; drawing._get({url!r}, '/x')",
    "import sys; sys.path.insert(0, 'scripts'); import setup_local_model as s; import urllib.request; urllib.request.urlopen({url!r})"])
def test_a_script_sends_it(app, code):
    url, seen, env = app
    done = subprocess.run([sys.executable, "-c", code.format(url=url)], cwd=REPO, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert seen == ["k" * 64]


def test_it_goes_nowhere_else(app):
    url, seen, env = app
    other = url.replace(url.rsplit(":", 1)[1], "1")
    code = ("from scripts import primnox_key as p\n"
            f"print([bool(p.key(u)) for u in ({url!r}, {other!r}, 'http://example.test:' + {url!r}.rsplit(':', 1)[1])])")
    out = subprocess.run([sys.executable, "-c", code], cwd=REPO, env=env, capture_output=True, text=True)
    assert out.stdout.strip() == "[True, False, False]", out.stderr


def test_the_benchmark_that_drives_the_app_is_given_the_key_and_the_reference_run_is_not(monkeypatch, tmp_path):
    from primnox2 import local_key
    from primnox2.benchmark import service
    monkeypatch.setattr(local_key, "_key", "k" * 64)
    monkeypatch.setattr(service, "available", lambda: None)
    monkeypatch.setattr(service, "results_dir", lambda: tmp_path)
    monkeypatch.setattr(service, "_current", None)
    started = []

    class Done:
        stdout, pid = [], 0

        def __init__(self, command, env, **_):
            started.append(env.get("PRIMNOX2_LOCAL_KEY"))

        def wait(self):
            return 0
    monkeypatch.setattr(service.subprocess, "Popen", Done)
    scope = next(iter(service.SCOPES))
    for agent in ("primnox", "reference"):
        service.start(agent, scope, "http://127.0.0.1:4109")
        for t in threading.enumerate():
            if t.name == "primnox2-benchmark":
                t.join(5)
    assert started == ["k" * 64, None]


def test_loading_it_leaves_a_programs_own_handlers_in_place():
    code = ("import urllib.request, sys\nfrom primnox2.models import gateway, keep_alive\nsys.path.insert(0, '../scripts')\nimport primnox_key\n"
            "kinds = [type(h).__name__ for h in urllib.request._opener.handlers]\n"
            "print({'_KeySafeRedirect', 'Https', '_WithKey'} <= set(kinds))")
    out = subprocess.run([sys.executable, "-c", code], cwd=REPO / "backend", capture_output=True, text=True)
    assert out.stdout.strip() == "True", out.stderr
