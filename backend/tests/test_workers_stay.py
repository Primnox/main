"""A worker outlives a database that can't be read for a moment (kernel/scheduler.py). Each such moment used to end one for good,
and after eight of them every message stayed "queued"."""
from __future__ import annotations

import sqlite3
import threading
import time

from conftest import wait_until
from primnox2.kernel import scheduler as kernel


def one_worker(monkeypatch, claim, run=lambda job: None, finish=lambda *a, **k: None):
    s = kernel.Scheduler()
    monkeypatch.setattr(s, "_claim", claim)
    monkeypatch.setattr(s, "_run", run)
    monkeypatch.setattr(s, "_finish", finish)
    stop = threading.Event()
    t = threading.Thread(target=s._loop, args=(stop,), daemon=True)
    t.start()
    return t, stop


def test_it_looks_again_after_the_database_could_not_be_read(monkeypatch):
    looks, done = [], []

    def claim():
        looks.append(1)
        if len(looks) == 1:
            raise sqlite3.OperationalError("database is locked")
        return {"id": "job_1"} if len(looks) == 2 else None

    t, stop = one_worker(monkeypatch, claim, run=lambda job: done.append(job["id"]))
    wait_until(lambda: done == ["job_1"], timeout=5, what="the job after the error")
    assert t.is_alive()
    stop.set()
    kernel._wake.set()
    t.join(5)
    assert not t.is_alive()


def test_nor_does_it_end_when_a_failure_cannot_be_written_down(monkeypatch):
    jobs = [{"id": "job_1"}, {"id": "job_2"}]
    seen = []

    def run(job):
        seen.append(job["id"])
        raise ValueError("no")

    def finish(*_a, **_k):
        raise sqlite3.OperationalError("disk I/O error")

    t, stop = one_worker(monkeypatch, lambda: jobs.pop(0) if jobs else None, run, finish)
    wait_until(lambda: seen == ["job_1", "job_2"], timeout=5, what="the second job")
    time.sleep(0.05)
    assert t.is_alive()
    stop.set()
    kernel._wake.set()
    t.join(5)
