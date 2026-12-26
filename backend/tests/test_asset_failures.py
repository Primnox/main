"""An attachment that can't be read must say so, once, and end everything
waiting on it.

Before: a crash while reading a file left the asset `ingesting` for ever. Every
reply that used it waited ASSET_WAIT_S and then failed with "still being
processed. Try again in a moment", which was false, so trying again repeated
it for ever. `fail_asset` existed and nothing called it.
"""
from __future__ import annotations

import time

from conftest import run_turn, wait_for_turn, wait_until

from primnox2.assets import service as assets
from primnox2.chat import turns
from primnox2.kernel import scheduler
from primnox2.storage import db


def _status(asset_id: str) -> str:
    return db.connect().execute("SELECT status FROM assets WHERE id=?", (asset_id,)).fetchone()["status"]


def test_a_crash_while_reading_marks_the_file_failed_and_says_why(monkeypatch, events):
    def boom(path, kind):
        raise RuntimeError("the extractor fell over")
    monkeypatch.setattr(assets, "_extract_text", boom)

    aid = assets.ingest_bytes(b"crash-me %f" % time.time(), "notes.txt")["id"]

    wait_until(lambda: _status(aid) == "failed", what="asset marked failed")
    failed = [e for e in events.of_kind("asset.failed") if e["payload"]["asset_id"] == aid]
    assert failed and "extractor fell over" in failed[0]["payload"]["reason"]


def test_a_reply_using_a_failed_file_fails_at_once_and_names_it(conversation, scripted):
    scripted("should never be asked")
    aid = assets.ingest_bytes(b"broken %f" % time.time(), "minutes.pdf")["id"]
    wait_until(lambda: _status(aid) != "ingesting", what="ingest finished")
    assets.fail_asset(aid, "the file is damaged")

    started = time.time()
    turn_id = run_turn(conversation, "summarise this", asset_ids=(aid,))
    assert wait_for_turn(turn_id, timeout=15) == "failed"
    assert time.time() - started < scheduler.ASSET_WAIT_S / 4   # not the full wait

    row = db.connect().execute(
        "SELECT error_code, error_message, error_retryable FROM turns WHERE id=?", (turn_id,)).fetchone()
    assert row["error_code"] == "asset_failed"
    assert "minutes.pdf" in row["error_message"] and "damaged" in row["error_message"]
    assert row["error_retryable"] == 0             # trying again cannot help


def test_the_boot_sweep_fails_files_nothing_will_finish_reading(events):
    aid_orphan = assets.ingest_bytes(b"orphan %f" % time.time(), "a.txt")["id"]
    aid_queued = assets.ingest_bytes(b"queued %f" % time.time(), "b.txt")["id"]
    def jobs_done() -> bool:
        return db.connect().execute(
            "SELECT COUNT(*) FROM jobs WHERE kind='asset.ingest' AND status IN ('queued','running')"
            " AND (payload LIKE ? OR payload LIKE ?)",
            (f"%{aid_orphan}%", f"%{aid_queued}%")).fetchone()[0] == 0
    wait_until(jobs_done, what="both ingest jobs finished")
    with db.tx() as c:
        c.execute("UPDATE assets SET status='ingesting' WHERE id IN (?,?)", (aid_orphan, aid_queued))
        # b.txt's ingest job is still live (`running` so no worker here takes
        # it mid-test); a.txt's has ended, so nothing will ever finish it.
        c.execute("UPDATE jobs SET status='running' WHERE kind='asset.ingest' AND payload LIKE ?",
                  (f'%{aid_queued}%',))

    swept = assets.sweep_on_boot()

    assert _status(aid_orphan) == "failed"
    assert _status(aid_queued) == "ingesting"
    assert swept == 1
    assert [e for e in events.of_kind("asset.failed") if e["payload"]["asset_id"] == aid_orphan]


# ── the same rule for the reply itself ───────────────────────────────────────
def test_a_reply_that_crashes_outside_the_model_call_still_ends_failed(conversation, scripted,
                                                                       monkeypatch, events):
    """The model call has its own handler (scheduler._stream_once). A crash
    anywhere else — building context, reading a file — went to the worker loop,
    which marked the JOB failed and left the TURN mid-flight: a spinner until
    the next restart's sweep."""
    from primnox2.context import service as context

    scripted("never reached")

    def boom(*a, **k):
        raise RuntimeError("context fell over")
    monkeypatch.setattr(context, "build", boom)

    turn_id = run_turn(conversation, "hello")
    assert wait_for_turn(turn_id, timeout=15) == "failed"
    # Said to whoever listens once it is written down, so a moment after the turn reads as failed.
    wait_until(lambda: events.of_kind("turn.failed", turn_id), what="the event about it")
    failed = events.of_kind("turn.failed", turn_id)
    assert failed and failed[0]["payload"]["retryable"] is True
