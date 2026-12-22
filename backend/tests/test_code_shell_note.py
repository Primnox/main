"""PowerShell refuses commands written for another shell; the model is shown the form that works."""
from __future__ import annotations

import contextvars
import shutil

import pytest

from primnox2.coding import sessions
from primnox2.coding import tools as code_tools
from primnox2.tools.registry import ToolContext


def test_only_for_a_command_that_was_not_read():
    note = code_tools._unread_command
    assert "| python -" in note(1, "ParserError: \nMissing file specification after redirection operator.")
    assert "| python -" in note(1, "    + FullyQualifiedErrorId : ParentContainsErrorRecordException")       # Windows PowerShell 5
    assert note(0, "a page about ParserError") == "" and note(1, "sqlglot.errors.ParseError: bad SQL") == "" and note(None, "") == ""


@pytest.mark.skipif(not (shutil.which("pwsh") or shutil.which("powershell")), reason="needs PowerShell")
def test_the_form_it_shows_works(tmp_path):
    conv = sessions.create(str(tmp_path), mode="auto")["id"]

    def run(command):
        code_tools.ACTIVE.set(tmp_path)
        return code_tools._run({"command": command}, ToolContext(conversation_id=conv))
    refused = contextvars.copy_context().run(run, "python - <<'PY'\nprint(1)\nPY")
    shown = refused["output"].split("start of its line:\n")[1]
    assert contextvars.copy_context().run(run, shown)["output"].strip() == "any quotes"
