"""What a sandboxed run says it created, and where.

Measured through the app on 2026-09-25: asked to move a folder to the Desktop,
the model ran Python in the sandbox, where `~` does not expand, so it made a
folder literally named `~` in the sandbox's own directory. The tool reported
"ran successfully, created ~/Desktop/PrimnoxTest/alpha.txt, …", and the reply
told the user the folder was on their Desktop. Nothing was.

The real sandbox, not a stand-in.
"""
from __future__ import annotations

import json

from primnox2.chat import turns
from primnox2.tools import builtins
from primnox2.tools import runtime as _tools  # noqa: F401 — registers the built-in tools
from primnox2.tools.registry import ToolContext

from conftest import run_turn, wait_for_turn

# A relative "Desktop" folder: `~` itself now fails loudly (see
# test_sandbox_reach_is_honest), but a path that merely looks like the user's
# Desktop still has to be reported as the sandbox's.
CODE = (
    "import os\n"
    "folder = os.path.join('Desktop', 'PrimnoxTest')\n"
    "os.makedirs(folder, exist_ok=True)\n"
    "open(os.path.join(folder, 'alpha.txt'), 'w').write('a')\n"
    "print('done')\n"
)


def _shell(command: str) -> str:
    return f'<tool name="run_shell">\n{json.dumps({"command": command})}\n</tool>'


MAKE_FOLDER = "mkdir Desktop\\PrimnoxTest\r\ntype nul > Desktop\\PrimnoxTest\\alpha.txt"


def _notices(conversation_id: str, turn_id: str) -> list[dict]:
    row = next(t for t in turns.get_history(conversation_id) if t["turn_id"] == turn_id)
    return [b for b in row["assistant_message"]["blocks"] if b["type"] == "notice"]


def test_a_reply_claiming_the_users_desktop_gets_the_apps_own_notice(
        scripted, conversation, monkeypatch):
    """gemma4 through the app, three times: the tool result said the files
    were in the sandbox, and the reply said the folder was on the Desktop."""
    monkeypatch.setenv("PRIMNOX2_AUTO_APPROVE", "all")
    scripted(_shell(MAKE_FOLDER), "Done: PrimnoxTest has been moved to your Desktop.")
    turn_id = run_turn(conversation, "make a PrimnoxTest folder on my Desktop")
    assert wait_for_turn(turn_id) == "completed"
    notices = _notices(conversation, turn_id)
    assert [n["code"] for n in notices] == ["sandbox_files"], notices
    assert "not in your Desktop" in notices[0]["message"]


def test_a_reply_that_does_not_mention_the_users_folders_gets_no_notice(
        scripted, conversation, monkeypatch):
    monkeypatch.setenv("PRIMNOX2_AUTO_APPROVE", "all")
    scripted(_shell("type nul > report.txt"), "Here is report.txt.")
    turn_id = run_turn(conversation, "make me an empty report file")
    assert wait_for_turn(turn_id) == "completed"
    assert _notices(conversation, turn_id) == []


def test_files_a_sandboxed_run_creates_are_said_to_be_in_the_sandbox():
    result = builtins._execute_code("python", CODE, ToolContext(conversation_id=None), "safe")
    assert result["status"] == "success", result
    assert "alpha.txt" in result["summary"], result["summary"]
    assert "not on the user's computer" in result["summary"], result["summary"]
