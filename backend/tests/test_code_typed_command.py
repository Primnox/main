"""`!npm test` in Code: run as typed, kept in the session (coding/routes.py `run_typed_command`)."""
from __future__ import annotations

import pytest

from primnox2.chat import turns
from primnox2.coding import routes, sessions
from primnox2.storage import db


@pytest.fixture
def session(tmp_path):
    (tmp_path / "hello.txt").write_text("hi", encoding="utf-8")
    return sessions.create(str(tmp_path))["id"]


def test_the_command_runs_and_its_output_stays_in_the_session(session):
    out = routes.run_typed_command(session, "echo primnox-typed")
    assert out["status"] == "success" and out["exit_code"] == 0
    row = db.connect().execute(
        "SELECT t.status, m.text FROM turns t JOIN messages m ON m.turn_id = t.id AND m.role = 'assistant'"
        " WHERE t.id = ?", (out["turn_id"],)).fetchone()
    assert row["status"] == "completed" and "primnox-typed" in row["text"]
    user = db.connect().execute("SELECT text FROM messages WHERE turn_id = ? AND role = 'user'",
                                (out["turn_id"],)).fetchone()
    assert user["text"] == "!echo primnox-typed"


def test_not_while_a_request_runs(session):
    turns.create_turn(session, "still working")
    with pytest.raises(ValueError, match="still working on a request"):
        routes.run_typed_command(session, "echo no")


def test_an_empty_command_says_what_to_type(session):
    with pytest.raises(ValueError, match="after the !"):
        routes.run_typed_command(session, "   ")
