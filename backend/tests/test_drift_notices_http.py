"""Drift notices over HTTP: they come back with a reopened conversation, Dismiss
is remembered, incognito stores nothing, the diagnostics summary has a route, and
the table that holds it all upgrades cleanly. Models are scripted."""
from __future__ import annotations

import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.chat import turns
from primnox2.cognition import drift
from primnox2.models.oneshot import JsonResult
from primnox2.storage import db


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _judge(*verdicts):
    queue = list(verdicts)

    def call(messages, schema, **kw):
        verdict, why = queue.pop(0)
        return JsonResult({"verdict": verdict, "why": why}, None, "", 1, 1, "fake")
    return call


def _now() -> int:
    return int(time.time() * 1000)


def _drifted_turn(client, *, fail: bool = True) -> tuple[str, str]:
    cid = client.post("/conversations", json={"title": "drift http"}).json()["id"]
    turn = turns.create_turn(cid, "what is 2+2?")
    drift.check_chat_turn(cid, turn["turn_id"], "what is 2+2?", "The weather is nice.",
                          call=_judge(("fail" if fail else "pass", "off topic"), ("pass", "ok")), now_ms=_now())
    return cid, turn["turn_id"]


def _history(client, cid: str) -> list[dict]:
    return client.get(f"/conversations/{cid}/history").json()["turns"]


# ── reopening a conversation ─────────────────────────────────────────────────
def test_a_reopened_conversation_carries_the_notice_under_the_turn_that_has_one(client):
    cid, drifted = _drifted_turn(client)
    ok = turns.create_turn(cid, "hi")
    drift.check_chat_turn(cid, ok["turn_id"], "hi", "hello", call=_judge(("pass", "ok"), ("pass", "ok")),
                          now_ms=_now())
    by_id = {t["turn_id"]: t for t in _history(client, cid)}
    assert by_id[drifted]["drift_notice"] == {
        "message": drift.NOTICE_MESSAGE,
        "checks": ["answers"],
        "reasons": ["The reply does not address the question. off topic"],
    }
    assert "drift_notice" not in by_id[ok["turn_id"]]


def test_a_conversation_nothing_failed_in_has_no_notice_at_all(client):
    cid, _ = _drifted_turn(client, fail=False)
    assert all("drift_notice" not in t for t in _history(client, cid))


# ── Dismiss ──────────────────────────────────────────────────────────────────
def test_dismiss_is_stored_and_the_notice_stays_gone_after_a_reload(client):
    cid, turn_id = _drifted_turn(client)
    resp = client.post(f"/turns/{turn_id}/dismiss-drift-notice")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"turn_id": turn_id, "dismissed": 1}
    assert all("drift_notice" not in t for t in _history(client, cid))
    # Pressing it again, or from a second window, is not an error.
    again = client.post(f"/turns/{turn_id}/dismiss-drift-notice")
    assert again.status_code == 200 and again.json()["dismissed"] == 0


def test_dismissing_a_turn_that_does_not_exist_is_a_404(client):
    assert client.post("/turns/no-such-turn/dismiss-drift-notice").status_code == 404


def test_dismiss_leaves_the_check_in_the_diagnostics_record(client):
    _, turn_id = _drifted_turn(client)
    client.post(f"/turns/{turn_id}/dismiss-drift-notice")
    row = db.connect().execute(
        "SELECT passed, deleted_at FROM drift_checks WHERE turn_id = ? AND check_name = 'answers'",
        (turn_id,)).fetchone()
    assert row["passed"] == 0 and row["deleted_at"] is None


# ── Retry focused still works ────────────────────────────────────────────────
def test_retry_focused_still_makes_a_new_turn_that_names_the_drifted_one(client, monkeypatch):
    from primnox2 import app as app_module
    queued: list[tuple[str, dict]] = []
    monkeypatch.setattr(app_module.scheduler, "enqueue", lambda turn_id, kind, payload: queued.append((kind, payload)))
    cid, turn_id = _drifted_turn(client)
    resp = client.post(f"/turns/{turn_id}/retry-focused")
    assert resp.status_code == 200, resp.text
    assert queued and queued[0][0] == "chat.reply" and queued[0][1]["focus"] is True
    history = _history(client, cid)
    assert history[-1]["retry_of"] == turn_id
    # The notice is still on the turn it was about; the screen hides it because a retry exists.
    assert next(t for t in history if t["turn_id"] == turn_id)["drift_notice"]["checks"] == ["answers"]


# ── incognito ────────────────────────────────────────────────────────────────
def test_an_incognito_conversation_stores_nothing_and_reopens_without_a_notice(client):
    cid = client.post("/conversations", json={"title": "private", "incognito": True}).json()["id"]
    assert turns.is_incognito(cid)
    turn = turns.create_turn(cid, "a private question")
    assert drift.schedule_chat_turn(cid, turn["turn_id"], "a private question", "a reply", incognito=True) is False
    resp = client.post(f"/turns/{turn['turn_id']}/dismiss-drift-notice")
    assert resp.status_code == 200 and resp.json()["dismissed"] == 0
    assert db.connect().execute("SELECT COUNT(*) AS n FROM drift_checks WHERE scope_id = ?",
                                (cid,)).fetchone()["n"] == 0
    assert all("drift_notice" not in t for t in _history(client, cid))


def test_even_a_stray_row_under_an_incognito_id_is_never_shown(client):
    cid = client.post("/conversations", json={"title": "private", "incognito": True}).json()["id"]
    turn = turns.create_turn(cid, "q")
    drift.record("conversation", cid, turn["turn_id"], 0, [drift.Result("answers", False, "x")], now_ms=_now())
    assert all("drift_notice" not in t for t in _history(client, cid))


# ── deleting a conversation ──────────────────────────────────────────────────
def test_deleting_a_conversation_deletes_what_its_checks_recorded(client):
    cid, turn_id = _drifted_turn(client)
    assert db.connect().execute("SELECT COUNT(*) AS n FROM drift_checks WHERE scope_id = ?", (cid,)).fetchone()["n"]
    assert client.delete(f"/conversations/{cid}").status_code == 200
    assert db.connect().execute("SELECT COUNT(*) AS n FROM drift_checks WHERE scope_id = ?",
                                (cid,)).fetchone()["n"] == 0


# ── Settings › Diagnostics ───────────────────────────────────────────────────
def test_the_summary_route_counts_each_check_over_the_logged_days(client, monkeypatch):
    monkeypatch.delenv("PRIMNOX2_DRIFT_LOG_DAYS", raising=False)
    before = client.get("/drift/summary").json()
    _drifted_turn(client)
    after = client.get("/drift/summary").json()
    assert after["days"] == 30
    assert after["checks"]["answers"]["failed"] == before["checks"]["answers"]["failed"] + 1
    # A new conversation has no established facts, so there is nothing to judge a contradiction against.
    assert after["checks"]["contradiction"]["not_judged"] == before["checks"]["contradiction"]["not_judged"] + 1
    for name in ("answers", "contradiction", "focus", "convention", "citation"):
        assert set(after["checks"][name]) == {"passed", "failed", "not_judged"}


def test_the_summary_window_defaults_to_the_log_setting_and_can_be_asked_for(client, monkeypatch):
    monkeypatch.setenv("PRIMNOX2_DRIFT_LOG_DAYS", "7")
    assert client.get("/drift/summary").json()["days"] == 7
    assert client.get("/drift/summary?days=90").json()["days"] == 90
    assert client.get("/drift/summary?days=0").json()["days"] == 1
    assert client.get("/drift/summary?days=9999").json()["days"] == 365


def test_the_summary_says_whether_main_chat_is_being_checked(client, monkeypatch):
    monkeypatch.delenv("PRIMNOX2_DRIFT_CHAT_CHECKS", raising=False)
    assert client.get("/drift/summary").json()["chat_checks"] is False
    monkeypatch.setenv("PRIMNOX2_DRIFT_CHAT_CHECKS", "1")
    assert client.get("/drift/summary").json()["chat_checks"] is True


def test_an_old_result_is_not_in_the_summary(client):
    cid = client.post("/conversations", json={"title": "old"}).json()["id"]
    turn = turns.create_turn(cid, "q")
    drift.record("conversation", cid, turn["turn_id"], 0, [drift.Result("citation", False, "old")],
                 now_ms=_now() - 60 * 86_400_000)
    mine = [r for r in db.connect().execute("SELECT created_at FROM drift_checks WHERE turn_id = ?",
                                            (turn["turn_id"],))]
    assert len(mine) == 1
    inside = client.get("/drift/summary?days=90").json()["checks"]["citation"]["failed"]
    outside = client.get("/drift/summary?days=30").json()["checks"]["citation"]["failed"]
    assert inside == outside + 1


# ── the schema ───────────────────────────────────────────────────────────────
def test_the_notice_flag_is_a_column_of_the_checks_table_not_a_second_table():
    cols = {r["name"] for r in db.connect().execute("PRAGMA table_info(drift_checks)")}
    assert "dismissed_at" in cols
    assert db.SCHEMA_VERSION == 17
    assert db.connect().execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()["v"] == 17


V16_DRIFT_CHECKS = """
CREATE TABLE drift_checks (
    id TEXT PRIMARY KEY,
    scope_kind TEXT NOT NULL CHECK (scope_kind IN ('lesson', 'conversation')),
    scope_id TEXT NOT NULL, turn_id TEXT, attempt INTEGER NOT NULL DEFAULT 0,
    check_name TEXT NOT NULL, passed INTEGER CHECK (passed IN (0, 1)), detail TEXT,
    created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, deleted_at INTEGER
)"""


def _v16_database() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(V16_DRIFT_CHECKS)
    conn.execute("INSERT INTO drift_checks VALUES ('dc1','conversation','c1','t1',0,'answers',0,'off topic',1,1,NULL)")
    return conn


def test_a_v16_database_gains_the_column_and_keeps_its_rows():
    conn = _v16_database()
    db._m017_drift_notice_dismissed(conn)
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(drift_checks)")}
    assert "dismissed_at" in cols
    row = conn.execute("SELECT * FROM drift_checks WHERE id = 'dc1'").fetchone()
    assert row["detail"] == "off topic" and row["dismissed_at"] is None


def test_the_migration_is_safe_to_run_twice_and_on_an_empty_database():
    conn = _v16_database()
    db._m017_drift_notice_dismissed(conn)
    db._m017_drift_notice_dismissed(conn)
    empty = sqlite3.connect(":memory:")
    empty.row_factory = sqlite3.Row
    db._m017_drift_notice_dismissed(empty)  # no table yet: schema.sql builds it
    assert [v for v, _, _ in db._MIGRATIONS if v == 17] == [17]
