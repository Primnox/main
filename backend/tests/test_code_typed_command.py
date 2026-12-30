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


def test_without_powershell_a_sentence_says_what_to_install(session, monkeypatch, tmp_path):
    """It was "[Errno 2] No such file or directory: 'powershell'", for the person and for the model."""
    from primnox2.coding import project, tools as code_tools
    from primnox2.tools import runtime
    from primnox2.tools.registry import ToolContext
    monkeypatch.setattr(project.shutil, "which", lambda name: None)
    with pytest.raises(project.PathError, match="Install PowerShell 7"):
        project.run_command(tmp_path, "echo hi")
    monkeypatch.setattr(runtime.broker, "request", lambda **kw: "allow_once")
    token = code_tools.ACTIVE.set(sessions.folder_for(session))
    try:
        said = runtime.execute("code_run", {"command": "echo hi", "description": "Say hi"}, ToolContext(conversation_id=session))
    finally:
        code_tools.ACTIVE.reset(token)
    assert said["status"] == "error" and "Install PowerShell 7" in said["output"] and "Errno" not in said["output"]
