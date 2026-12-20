"""Which file a workspace edit is for (tools/builtins.py `_edit_path`).

2026-12-20, DeepSeek Flash fixing a deck in a workspace of deck.js and run.js:
`{"file": "deck.js", "old": …}` and then an edit with no file at all were both
refused as "no file ''", and the turn was later stopped for repeating itself."""
from __future__ import annotations

from primnox2.chat import turns
from primnox2.tools import registry
from primnox2.tools import runtime  # noqa: F401  registers the tools
from primnox2.tools.builtins import _edit_path
from primnox2.workspaces import service as workspaces

FILES = {"deck.js": "const title = 'Old title';\n", "run.js": "require('./deck.js');\n"}


def test_other_names_for_the_file_are_taken():
    for key in ("path", "file", "filename", "file_path", "name"):
        assert _edit_path({key: "deck.js", "old": "x"}, FILES, {}) == "deck.js"


def test_with_no_file_the_one_holding_the_old_text_is_used():
    assert _edit_path({"old": "Old title"}, FILES, {}) == "deck.js"


def test_old_text_in_two_files_is_not_guessed():
    assert _edit_path({"old": ";\n"}, FILES, {}) == ""


def test_the_update_applies_and_a_miss_says_what_to_add():
    cid = turns.create_conversation("edit path")["id"]
    try:
        ws = workspaces.create("node", "deck", dict(FILES), conversation_id=cid)
        wid = ws.get("id") or ws.get("workspace_id")
        ctx = registry.ToolContext(conversation_id=cid)
        tool = registry.get("update_workspace").handler
        out = tool({"workspace_id": wid, "edits": [{"file": "deck.js", "old": "Old title", "new": "New title"}]}, ctx)
        assert out["status"] == "success", out
        assert "New title" in workspaces.get(wid)["files"]["deck.js"]
        out = tool({"workspace_id": wid, "edits": [{"old": ";\n", "new": "x"}]}, ctx)
        assert out["status"] == "error" and 'Add "path"' in out["output"]
    finally:
        turns.delete_conversation(cid)
