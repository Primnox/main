"""A turn that ends with nothing to show is judged by its LAST model call.

Found live on the edited Gemma 4 E2B: "open spotify" ran launch_app, then
list_windows, then the third call came back with nothing to show, and the turn
said "The model replied with an unfinished tool call". The check looked at the
raw text of every call in the turn, and the first two calls were tool calls,
so it could never tell a model that wrote half a tool block from one that sent
back nothing at all.
"""
from __future__ import annotations

import logging

from primnox2.kernel import scheduler
from primnox2.storage import db

from conftest import run_turn, wait_for_turn

TOOL_CALL = '<tool name="run_python">\n{"code": "print(1)"}\n</tool>'


def _error(turn_id: str):
    return db.connect().execute(
        "SELECT error_code, error_message FROM turns WHERE id=?", (turn_id,)).fetchone()


def test_an_empty_last_call_after_a_tool_call_is_not_blamed_on_markup(
        conversation, scripted, sandbox_ready, monkeypatch):
    monkeypatch.setattr(scheduler, "_served_locally", lambda: True)
    scripted(TOOL_CALL, "")
    tid = run_turn(conversation, "compute something")
    assert wait_for_turn(tid, timeout=180) == "failed"

    row = _error(tid)
    assert row["error_code"] == "empty_reply"
    assert "unfinished tool call" not in row["error_message"]
    assert row["error_message"].startswith("The model on this computer sent no text back.")


def test_the_log_says_what_the_last_call_sent(conversation, scripted, sandbox_ready,
                                              monkeypatch, caplog):
    monkeypatch.setattr(scheduler, "_served_locally", lambda: True)
    scripted(TOOL_CALL, "")
    with caplog.at_level(logging.WARNING, logger="primnox2.routing.scheduler"):
        tid = run_turn(conversation, "compute something")
        assert wait_for_turn(tid, timeout=180) == "failed"

    lines = [r.getMessage() for r in caplog.records if tid in r.getMessage()]
    assert any("last call sent 0 characters" in line for line in lines), lines


def test_an_unfinished_tool_block_in_the_last_call_still_says_so(
        conversation, scripted, sandbox_ready):
    scripted(TOOL_CALL, '<tool name="run_python">{"code": "print(2)"')
    tid = run_turn(conversation, "compute something")
    assert wait_for_turn(tid, timeout=180) == "failed"

    row = _error(tid)
    assert row["error_code"] == "empty_reply"
    assert "unfinished tool call" in row["error_message"]
