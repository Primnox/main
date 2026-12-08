"""Schedules and watchers in Code sessions (coding/schedules.py), and `primnox code` (cli.py)."""
from __future__ import annotations

import argparse
import os
import time
from pathlib import Path

import pytest

from primnox2.chat import turns
from primnox2.coding import schedules, sessions
from primnox2.models import gateway


@pytest.fixture(autouse=True)
def _clean():
    schedules.stop()
    if schedules._file().exists():
        schedules._file().unlink()
    yield
    if schedules._file().exists():
        schedules._file().unlink()


@pytest.fixture
def model(monkeypatch):
    replies = {"text": "Done."}

    def fake(messages, usage=None, **_):
        if usage is not None:
            usage["model"] = "scripted"
        yield replies["text"]
    monkeypatch.setattr(gateway, "stream_completion", fake)
    return replies


@pytest.fixture
def conv(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n")
    return sessions.create(str(tmp_path), "edits")["id"]


def _settle(task_id: str, now: float) -> dict:
    """Let the run started by the last tick finish, then tick so it is seen."""
    from conftest import wait_for_turn
    t = next(t for t in schedules._load() if t["id"] == task_id)
    if t.get("last_turn_id"):
        wait_for_turn(t["last_turn_id"])
    schedules.tick(now)
    return next(t for t in schedules._load() if t["id"] == task_id)


# ── intervals ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text,secs", [("10m", 600), ("1h30m", 5400), ("2 hours", 7200), ("90s", 90),
                                       ("1d", 86400), (120, 120), ("3600", 3600), ("1.5h", 5400)])
def test_intervals(text, secs):
    assert schedules.parse_every(text) == secs


@pytest.mark.parametrize("text", ["5s", "0m", "8d", "soon", "", "10x", "m10", True])
def test_bad_intervals(text):
    with pytest.raises(schedules.ScheduleError):
        schedules.parse_every(text)


def test_create_checks_what_it_is_given(conv, tmp_path):
    with pytest.raises(schedules.ScheduleError):
        schedules.create(conv, "", every="10m")
    with pytest.raises(schedules.ScheduleError):
        schedules.create(conv, "x", every="10m", watch="src/**")
    with pytest.raises(schedules.ScheduleError):
        schedules.create(conv, "x")
    with pytest.raises(schedules.ScheduleError):
        schedules.create(conv, "x", watch="../outside/*")
    with pytest.raises(schedules.ScheduleError):
        schedules.create(conv, "x", every="10m", times=0)
    with pytest.raises(schedules.ScheduleError):
        schedules.create("not-a-session", "x", every="10m")
    assert schedules.list_for(conv) == []


# ── running ──────────────────────────────────────────────────────────────────
def test_a_schedule_runs_when_due_and_waits_for_the_last_run(conv, model):
    t = schedules.create(conv, "run the tests", every="10m")
    now = time.time()
    schedules.tick(now)
    assert schedules.list_for(conv)[0]["runs"] == 0                  # not due yet
    schedules.tick(now + 601)
    t = schedules.list_for(conv)[0]
    assert t["runs"] == 1 and t["last_status"] == "running"
    t = _settle(t["id"], now + 602)
    assert t["last_status"] == "completed" and t["next_at"] == pytest.approx(now + 602 + 600)
    schedules.tick(now + 700)
    assert schedules.list_for(conv)[0]["runs"] == 1                   # counted from the end of the run
    history = turns.get_history(conv)
    assert history[0]["user_message"]["text"] == "run the tests"


def test_a_missed_run_happens_once_not_once_per_interval(conv, model):
    t = schedules.create(conv, "check", every="1m")
    schedules.tick(time.time() + 3600 * 5)                            # five hours closed
    t = _settle(t["id"], time.time() + 3600 * 5 + 1)
    assert t["runs"] == 1


def test_until_ends_it(conv, model):
    model["text"] = "Tests: ALL PASS."
    t = schedules.create(conv, "fix tests", every="1m", until="all pass", start_now=True)
    schedules.tick()
    t = _settle(t["id"], time.time())
    assert t["enabled"] is False and "all pass" in t["ended"]


def test_times_ends_it(conv, model):
    t = schedules.create(conv, "once", every="1m", times=1, start_now=True)
    schedules.tick()
    t = _settle(t["id"], time.time())
    assert t["enabled"] is False and t["runs"] == 1 and "as many times" in t["ended"]


def test_a_busy_session_is_not_interrupted(conv, model, monkeypatch):
    t = schedules.create(conv, "x", every="1m", start_now=True)
    monkeypatch.setattr(schedules, "_busy", lambda c: True)
    schedules.tick()
    assert schedules.list_for(conv)[0]["runs"] == 0
    with pytest.raises(schedules.ScheduleError, match="busy"):
        schedules.run_now(t["id"])


def test_a_closed_session_ends_its_schedules(conv, model):
    schedules.create(conv, "x", every="1m", start_now=True)
    turns.archive_conversation(conv)
    schedules.tick()
    t = schedules.list_for(conv)[0]
    assert t["enabled"] is False and t["runs"] == 0 and "closed" in t["ended"]


def test_pause_resume_and_delete(conv):
    t = schedules.create(conv, "x", every="1m")
    assert schedules.update(t["id"], enabled=False)["enabled"] is False
    schedules.tick(time.time() + 3600)
    assert schedules.list_for(conv)[0]["runs"] == 0
    assert schedules.update(t["id"], enabled=True)["enabled"] is True
    assert schedules.delete(t["id"]) and not schedules.delete(t["id"])
    with pytest.raises(schedules.ScheduleError):
        schedules.update("nope", enabled=True)


def test_a_broken_file_is_an_empty_list(conv):
    schedules._file().write_text("{not json")
    assert schedules.list_for() == []
    schedules._file().write_text('[1, "x", {"no": "id"}]')
    assert schedules.list_for() == []


# ── watching ─────────────────────────────────────────────────────────────────
def test_a_watcher_runs_once_files_are_still(conv, model):
    folder = sessions.folder_for(conv)
    t = schedules.create(conv, "re-run the type check", watch="src/**")
    now = time.time()
    schedules.tick(now)
    assert schedules.list_for(conv)[0]["runs"] == 0                   # nothing changed
    f = folder / "src" / "a.py"
    f.write_text("x = 2\n")
    os.utime(f, (now + 10, now + 10))
    (folder / "notes.txt").write_text("not watched\n")
    schedules.tick(now + 1)
    assert schedules.list_for(conv)[0]["runs"] == 0                   # just changed: wait
    os.utime(f, (now + 20, now + 20))                                 # still being written
    schedules.tick(now + 2)
    schedules.tick(now + 4)
    assert schedules.list_for(conv)[0]["runs"] == 0
    schedules.tick(now + 2 + schedules.DEBOUNCE_S + 1)
    t = schedules.list_for(conv)[0]
    assert t["runs"] == 1
    from conftest import wait_for_turn
    wait_for_turn(t["last_turn_id"])
    text = turns.get_history(conv)[-1]["user_message"]["text"]
    assert "re-run the type check" in text and "src/a.py" in text and "notes.txt" not in text


def test_a_watcher_ignores_build_folders(conv):
    folder = sessions.folder_for(conv)
    (folder / "node_modules" / "x").mkdir(parents=True)
    (folder / "node_modules" / "x" / "a.js").write_text("")
    assert "node_modules/x/a.js" not in schedules._snapshot(conv, "**/*.js")


# ── primnox code ─────────────────────────────────────────────────────────────
class _FakeBackend:
    def __init__(self, sessions_list):
        self.listed = sessions_list
        self.calls = []

    def get(self, path, **_):
        return {"sessions": self.listed}

    def post(self, path, body=None):
        self.calls.append(("post", path, body))
        return {"id": "new", "folder": body["folder"], "mode": body["mode"]}

    def patch(self, path, body):
        self.calls.append(("patch", path, body))
        return {}


def _args(**kw):
    base = dict(dir=None, session=None, cont=False, mode=None)
    base.update(kw)
    return argparse.Namespace(**base)


def test_cli_code_session_choice(tmp_path):
    from primnox2 import cli
    folder = str(tmp_path.resolve())
    b = _FakeBackend([{"id": "abc123", "folder": folder, "mode": "ask", "title": "Fix tests"},
                      {"id": "zzz", "folder": "/elsewhere", "mode": "ask", "title": "Other"}])
    assert cli._code_session(None, b, _args(dir=folder, cont=True))["id"] == "abc123"
    assert cli._code_session(None, b, _args(dir=folder, session="abc"))["id"] == "abc123"
    assert cli._code_session(None, b, _args(dir=folder, session="fix tests"))["id"] == "abc123"
    with pytest.raises(LookupError):
        cli._code_session(None, b, _args(dir=folder, session="nope"))
    assert cli._code_session(None, b, _args(dir=folder))["id"] == "new"
    cli._code_session(None, b, _args(dir=folder, cont=True, mode="plan"))
    assert ("patch", "/code/sessions/abc123", {"mode": "plan"}) in b.calls
    b2 = _FakeBackend([])
    assert cli._code_session(None, b2, _args(dir=folder, cont=True, mode="edits"))["mode"] == "edits"


def test_cli_every():
    from primnox2 import cli
    assert cli._parse_every("10m") == 600 and cli._parse_every("1h30m") == 5400
    with pytest.raises(LookupError):
        cli._parse_every("soon")


def test_cli_loop_stops_on_until_and_times(monkeypatch):
    from primnox2 import cli

    class R:
        def __init__(self, text):
            self.status, self.text, self.turn_id = "completed", text, "t"

    replies = iter(["still failing", "ALL PASS now", "never"])
    printed = []

    class FakeCli:
        args = argparse.Namespace(json=True)

        def send(self, text):
            return R(next(replies))
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    monkeypatch.setattr("builtins.print", lambda *a, **k: printed.append(a))
    assert cli.code_loop(FakeCli(), "fix", 60, "all pass", None) == cli.EXIT_OK
    assert len(printed) == 2
    replies2 = iter(["a", "b", "c"])
    FakeCli.send = lambda self, text: R(next(replies2))
    printed.clear()
    cli.code_loop(FakeCli(), "fix", 60, None, 2)
    assert len(printed) == 2


def test_cli_parses_code_arguments():
    from primnox2 import cli
    _, subs = cli.build_parsers()
    a = subs["code"].parse_args(["-d", "x", "--mode", "plan", "--every", "5m", "--until", "ok", "--times", "3", "hi"])
    assert (a.dir, a.mode, a.every, a.until, a.times, a.words) == ("x", "plan", "5m", "ok", 3, ["hi"])
    assert cli._first_word(["--mode", "plan", "code", "x"]) == 2
