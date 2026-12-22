"""Who may ask this backend for anything: Primnox's own window, not any program on the PC.

Until 2026-12-22 a request with no Origin was the person's, so a command the model ran in Auto mode
could curl the recovery words, turn the Privacy Mirror off, trust a project's hooks and put its own
session in Auto. Now the shell's key of this launch goes with every request (primnox2/local_key.py)."""
from __future__ import annotations

import asyncio
import os
import re
import stat
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from primnox2 import local_key
from primnox2.app import app
from primnox2.remote import connector, policy

KEY = "ab" * 32
APP = "tauri://localhost"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(local_key, "_key", KEY)
    with TestClient(app) as c:
        yield c


ASKED = [("POST", "/vault/phrase"), ("PATCH", "/settings"), ("GET", "/settings"), ("GET", "/remote"), ("GET", "/conversations"),
         ("GET", "/models/export"), ("GET", "/knowledge/view?scope=x"), ("POST", "/models"), ("GET", "/openapi.json")]


@pytest.mark.parametrize("method,path", ASKED)
@pytest.mark.parametrize("origin", [None, APP, policy.ORIGIN, "primnox-cli://localhost"])
def test_nothing_is_answered_without_the_key_whatever_the_origin_says(client, method, path, origin):
    headers = {"Origin": origin} if origin else {}
    for given in ({}, {"X-Primnox-Key": "00" * 32}, {"X-Primnox-Key": ""}):
        r = client.request(method, path, headers=headers | given, json={} if method != "GET" else None)
        assert r.status_code == 401 and r.json()["detail"] == local_key.REFUSED


def test_with_the_key_the_window_is_answered_and_the_older_checks_still_hold(client):
    key = {"X-Primnox-Key": KEY}
    assert client.get("/settings", headers=key | {"Origin": APP}).status_code == 200
    assert client.patch("/settings", headers=key | {"Origin": "https://evil.example"}, json={"settings": {}}).status_code == 403
    assert client.post("/vault/phrase", headers=key | {"Origin": policy.ORIGIN}).status_code == 403


def test_the_browser_can_ask_whether_it_may_send_the_key(client):
    r = client.options("/settings", headers={"Origin": APP, "Access-Control-Request-Method": "GET",
                                             "Access-Control-Request-Headers": "x-primnox-key"})
    assert r.status_code == 200 and "x-primnox-key" in r.headers["access-control-allow-headers"].lower()


def test_what_a_page_opens_by_itself_needs_none(client):
    for path in ("/assets/none/download", "/assets/none/slide-image/1", "/benchmark/runs/none/report"):
        assert client.get(path).status_code == 404
    assert client.get("/account/oauth/callback").status_code != 401
    assert client.get("/assets/none/preview").status_code == 401
    assert client.delete("/assets/none").status_code == 401


@pytest.mark.parametrize("path", ["/ws", "/code/sessions/x/pty"])
def test_a_socket_without_it_is_closed(client, path):
    for offered in (None, ["primnox"], ["primnox", "primnox-key." + "00" * 32]):
        with pytest.raises(WebSocketDisconnect) as refused:
            with client.websocket_connect(path, headers={"Origin": APP}, subprotocols=offered):
                pass
        assert refused.value.code == 1008


def test_a_socket_with_it_opens_and_is_not_told_it_back(client):
    with client.websocket_connect("/ws", headers={"Origin": APP}, subprotocols=local_key.protocols(KEY)) as ws:
        assert ws.accepted_subprotocol == "primnox"
        ws.send_json({"type": "hello", "last_event_seen": 0, "conversations": []})
        assert ws.receive_json()


def test_every_route_but_the_open_few_asks_for_it():
    """Read from the app, so a route added later is held to it too."""
    def walk(routes):
        for r in routes:
            inner = getattr(r, "original_router", None)
            yield from walk(inner.routes) if inner is not None else [r]
    routes = [r for r in walk(app.routes) if getattr(r, "methods", None)]
    assert len(routes) > 250                    # the included routers too
    open_ones = {(m, r.path) for r in routes for m in r.methods if local_key._OPEN.match(re.sub(r"{[^}]+}", "x", r.path))}
    assert {p for m, p in open_ones if m == "GET"} == {
        "/health", "/assets/{asset_id}/download", "/assets/{asset_id}/slide-image/{ref}", "/benchmark/runs/{run_id}/report",
        "/account/oauth/callback", "/integrations/google/callback"}
    assert {m for m, _p in open_ones} <= {"GET", "HEAD"}


def test_it_is_not_left_in_the_environment_for_what_primnox_starts():
    out = subprocess.run([sys.executable, "-c", "import os; from primnox2 import local_key as k; print(k._key, 'PRIMNOX2_LOCAL_KEY' in os.environ)"],
                         capture_output=True, text=True, env={**os.environ, "PRIMNOX2_LOCAL_KEY": KEY}, cwd=os.path.dirname(os.path.dirname(__file__)))
    assert out.stdout.split() == [KEY, "False"], out.stderr


def test_the_terminal_client_finds_it_for_the_right_port_only(tmp_path, monkeypatch):
    from primnox2 import cli
    monkeypatch.setattr(local_key, "_key", KEY)
    monkeypatch.setenv("PRIMNOX2_HOME", str(tmp_path))
    local_key.leave(tmp_path, 4109)
    if os.name != "nt":
        assert stat.S_IMODE((tmp_path / local_key.FILE).stat().st_mode) == 0o600
    assert cli.Backend("http://127.0.0.1:4109").http.headers["x-primnox-key"] == KEY
    assert "x-primnox-key" not in cli.Backend("http://127.0.0.1:5000").http.headers
    assert "x-primnox-key" not in cli.Backend("http://example.test:4109").http.headers
    local_key.forget(tmp_path)
    assert "x-primnox-key" not in cli.Backend("http://127.0.0.1:4109").http.headers


def test_a_launch_with_no_key_clears_the_last_ones(tmp_path, monkeypatch):
    monkeypatch.setattr(local_key, "_key", KEY)
    local_key.leave(tmp_path, 4109)
    monkeypatch.setattr(local_key, "_key", "")
    local_key.leave(tmp_path, 4109)
    assert not (tmp_path / local_key.FILE).exists()
    assert local_key.allows("POST", "/vault/phrase", {}) and local_key.allows_socket({})


def test_remote_control_says_it_on_the_pcs_own_side(tmp_path, monkeypatch):
    """The connector is Primnox's own, so it has the key; what it may ask is still policy.py's."""
    monkeypatch.setattr(local_key, "_key", KEY)
    seen = {}

    class Stop(Exception):
        pass

    import httpx

    class Http(httpx.AsyncClient):
        def __init__(self, **kw):
            seen.update(kw["headers"])
            raise Stop
    monkeypatch.setattr(httpx, "AsyncClient", Http)
    c = connector.Connector(tmp_path, token=lambda: "t")
    with pytest.raises(Stop):
        asyncio.run(c._main())
    assert seen == {"Origin": policy.ORIGIN, "x-primnox-key": KEY}
