"""A workspace's files run together: one may require or import another.

2026-12-20, a deck built twice in a row: the model kept deck.js and added
run.js with `require('./deck.js')`, and both runs failed with "Cannot find
module './deck.js'": only the file that was run reached the sandbox."""
from __future__ import annotations

from pathlib import Path

from primnox2.chat import turns
from primnox2.sandbox import workspace
from primnox2.tools import registry
from primnox2.tools import runtime  # noqa: F401  registers the tools
from primnox2.workspaces import service as workspaces


def _run(kind: str, files: dict[str, str], file: str) -> dict:
    cid = turns.create_conversation("siblings")["id"]
    ws = workspaces.create(kind, "two files", files, conversation_id=cid)
    try:
        return registry.get("run_workspace_script").handler(
            {"workspace_id": ws.get("id") or ws.get("workspace_id"), "file": file}, registry.ToolContext(conversation_id=cid))
    finally:
        turns.delete_conversation(cid)


def test_a_node_file_can_require_its_neighbour(sandbox_ready):
    out = _run("node", {"deck.js": "module.exports = () => 'slides: 13';\n",
                        "run.js": "console.log(require('./deck.js')());\n"}, "run.js")
    assert out["status"] == "success", out
    assert "slides: 13" in (out.get("stdout") or out.get("output") or "")
    # Brought along, not made by the run.
    assert "deck.js" not in ((out.get("changes") or {}).get("created") or [])


def test_a_python_file_can_import_its_neighbour(sandbox_ready):
    out = _run("python", {"helper.py": "def answer():\n    return 42\n",
                          "main_job.py": "import helper\nprint(helper.answer())\n"}, "main_job.py")
    assert out["status"] == "success", out
    assert "42" in (out.get("stdout") or out.get("output") or "")


def test_names_that_would_leave_the_folder_or_replace_the_script_are_left_out(tmp_path):
    (tmp_path / "primnox_main.js").write_text("// the script", encoding="utf-8")
    written = workspace.write_siblings(tmp_path, {
        "lib/util.js": "ok", "../escape.js": "no", "C:/Windows/evil.js": "no", "/abs.js": "fine, made relative",
        "primnox_main.js": "would replace the script",
    })
    assert sorted(written) == ["abs.js", "lib/util.js"]
    assert (tmp_path / "primnox_main.js").read_text(encoding="utf-8") == "// the script"
    assert not (tmp_path.parent / "escape.js").exists()


def test_files_sent_as_text_with_a_brace_too_many_are_taken():
    """The 21,000-character `files` of 2026-12-20 ended in one brace too many and
    the whole update was refused. Anything else after the JSON still is."""
    cid = turns.create_conversation("braces")["id"]
    ctx = registry.ToolContext(conversation_id=cid)
    try:
        made = registry.get("create_workspace").handler(
            {"kind": "node", "title": "t", "files": '{"deck.js": "module.exports = 1;\\n"}}'}, ctx)
        assert made["status"] == "success", made
        wid = made.get("workspace_id") or made.get("id")
        ok = registry.get("update_workspace").handler(
            {"workspace_id": wid, "files": '{"deck.js": "module.exports = 2;\\n"}}\n'}, ctx)
        assert ok["status"] == "success", ok
        bad = registry.get("update_workspace").handler(
            {"workspace_id": wid, "files": '{"deck.js": "x"} and some words'}, ctx)
        assert bad["status"] == "error"
    finally:
        turns.delete_conversation(cid)
