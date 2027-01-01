"""What Primnox's team says to every copy of it: words, and which parts rest. Nothing else gets in this way (2026-12-31)."""
from __future__ import annotations

import time

import httpx
import pytest
from fastapi.testclient import TestClient

from primnox2.account import admin_proxy, controls
from primnox2.app import app

ORIGIN = {"Origin": "http://localhost:5273"}
SOON, PAST = "2999-01-01T00:00:00.000Z", "2020-01-01T00:00:00.000Z"
SAYS = {"notice": {"id": "1", "text": "We’re fixing it.", "kind": "warning", "until": SOON}, "off": ["sync", "credits"]}


@pytest.fixture
def server(monkeypatch):
    """What Primnox's server answers with, and what it was asked."""
    said = {"json": SAYS, "status": 200, "asked": []}

    def get(url, **_kw):
        said["asked"].append(url)
        if said["status"] == 0:
            raise httpx.ConnectError("away")
        return httpx.Response(said["status"], json=said["json"], request=httpx.Request("GET", url))
    monkeypatch.setattr(controls.httpx, "get", get)
    monkeypatch.setattr(controls, "_kept", {"notice": None, "off": []})
    monkeypatch.setattr(controls, "_heard", -1e9)
    monkeypatch.setattr(controls, "_on", False)                 # no thread of its own here
    return said


def test_it_is_heard_and_holds_while_the_server_is_away_for_an_hour(server, monkeypatch):
    assert controls.now() == {"notice": None, "off": []}
    assert controls.ask() and controls.now() == SAYS and controls.rests("sync")
    server["status"] = 0
    assert not controls.ask() and controls.rests("credits")
    monkeypatch.setattr(controls, "_heard", time.monotonic() - controls.HOLDS_S - 1)
    assert controls.now() == {"notice": None, "off": []}


@pytest.mark.parametrize("answer, notice, off", [
    ([], None, []), ("<html>", None, []), ({"off": "sync"}, None, []), ({"off": ["memory", "sync", 7], "run": "calc.exe"}, None, ["sync"]),
    ({"notice": {"id": "1", "text": "Old", "until": PAST}, "off": []}, None, []), ({"notice": {"id": 1, "text": "No id", "until": SOON}}, None, []),
    ({"notice": {"id": "1", "text": "Hi", "until": SOON, "kind": "script", "url": "https://evil.example"}}, {"id": "1", "text": "Hi", "kind": "info", "until": SOON}, [])])
def test_only_what_is_known_is_taken(server, answer, notice, off):
    server["json"] = answer
    controls.ask()
    assert controls.now() == {"notice": notice, "off": off}


def test_nothing_of_who_asks_goes_along(server):
    controls.ask()
    from primnox2.remote.connector import server_url
    assert server["asked"] == [server_url() + "/controls"]


def test_the_window_gets_it(server):
    controls.ask()
    assert TestClient(app, headers=ORIGIN).get("/web/controls").json() == SAYS


def test_a_reply_on_ai_credits_says_so_at_once_and_other_models_go_on(server, monkeypatch, conversation):
    from conftest import run_turn, wait_until
    from primnox2.chat import turns
    from primnox2.settings import models
    controls.ask()
    monkeypatch.setattr(models, "active_name", lambda: admin_proxy.CREDIT_PROFILE)
    run_turn(conversation, "hello")
    wait_until(lambda: turns.get_history(conversation)[-1]["status"] in ("failed", "completed"), what="the reply")
    last = turns.get_history(conversation)[-1]
    assert last["status"] == "failed" and last["error"]["code"] == "credits_rest" and last["error"]["retryable"]
    assert last["error"]["message"] == controls.CREDITS_REST
    from primnox2.kernel import scheduler
    assert not scheduler._credits_rest("Mine")
    monkeypatch.setattr(models, "active_name", lambda: "Mine")
    assert not scheduler._credits_rest(None) and scheduler._credits_rest(admin_proxy.CREDIT_PROFILE)


def test_sync_rests_and_goes_on_from_where_it_was(server, tmp_path):
    from primnox2.storage import db
    from primnox2.sync import worker
    from sync_fakes import Account, Browser
    was = db._db_path
    db.configure(tmp_path / "c.db")
    db.init()
    try:
        account = Account()
        w = worker.Worker(tmp_path, "u-1", api=account.api(), listen=False)
        web = Browser(account)
        w.round(whole=True)
        controls.ask()
        cid = web.chat("conv_web-1", "Planned")
        asked = account.asked
        assert w.round(whole=True) is False and w.state == "resting" and account.asked == asked
        server["json"] = {"notice": None, "off": []}
        controls.ask()
        w.round(whole=True)
        assert w.state == "ok" and db.connect().execute("SELECT title FROM conversations WHERE id = ?", (cid,)).fetchone()[0] == "Planned"
    finally:
        db.configure(was)


def test_changing_it_goes_to_the_server_which_decides_who_may(server, monkeypatch):
    sent = []
    monkeypatch.setattr(admin_proxy, "_call", lambda *a: sent.append(a) or {"notice": None, "off": []})
    r = TestClient(app, headers=ORIGIN).put("/web/admin/controls", json={"notice": {"text": "Hi"}, "off": ["sync"], "extra": 1})
    assert r.status_code == 200 and sent == [("PUT", "/admin/controls", {"notice": {"text": "Hi"}, "off": ["sync"]})]
