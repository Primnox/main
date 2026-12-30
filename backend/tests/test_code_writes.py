"""How a Code session's edits land on disk, and what is said when one breaks a file."""
from __future__ import annotations

import contextvars
import os
import re
import stat
from pathlib import Path

import pytest

from primnox2.coding import checks, sessions
from primnox2.coding import tools as code_tools
from primnox2.tools import runtime


def test_a_write_that_fails_half_way_leaves_the_old_file(tmp_path, monkeypatch):
    target = tmp_path / "a.py"
    target.write_text("the person's work\n")
    real = Path.write_bytes

    def full(self, data):
        real(self, data[:3])
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(Path, "write_bytes", full)
    # With the disk full the fallback fails as well; what matters is the first try, which must not touch the file.
    seen = []
    monkeypatch.setattr(os, "replace", lambda *a: seen.append(a))
    with pytest.raises(OSError):
        code_tools._write(tmp_path / "new.py", "x" * 100, False)
    assert target.read_text() == "the person's work\n" and not seen
    assert [p.name for p in tmp_path.iterdir() if "primnox-new" in p.name] == []


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_a_script_stays_runnable_and_nothing_is_left_beside_it(tmp_path):
    target = tmp_path / "run.sh"
    target.write_text("old\n")
    target.chmod(0o755)
    code_tools._write(target, "new\n", False)
    assert target.read_text() == "new\n" and stat.S_IMODE(target.stat().st_mode) == 0o755
    assert [p.name for p in tmp_path.iterdir()] == ["run.sh"]


@pytest.mark.parametrize("name,before,after,said", [
    ("a.py", "x = 1\n", "x = (1\n", True), ("a.py", "x = 1\n", "x = 2\n", False), ("a.py", None, "def f(:\n", True),
    ("a.py", "print 'python 2'\n", "print 'still python 2'\n", False),     # not ours to say
    ("p.json", "{}", '{"a": 1,}', True), ("p.json", "// a comment\n{}", "// a comment\n{\"a\": 1}", False),
    ("p.toml", "a = 1\n", "a = \n", True), ("a.ts", "let x = 1", "let x = (", False), ("e.json", None, "", False)])
def test_an_edit_that_breaks_a_file_is_told_with_the_edit(name, before, after, said):
    assert ("no longer parses" in code_tools._broke(name, before, after)) is said


def test_a_check_is_offered_only_where_there_is_one(tmp_path):
    contextvars.copy_context().run(_offered_or_not, tmp_path)


@pytest.mark.parametrize("ranked", [["remember"], ["code_check"], ["code_edit"], ["artifact_update", "github_issue"]])
def test_a_shortlist_with_nothing_on_it_opens_nothing_hidden(tmp_path, monkeypatch, ranked):
    """The encoder's five best were all left out of a Code session, and it was offered everything, hidden ones too."""
    def offered():
        code_tools.ACTIVE.set(tmp_path)
        return runtime._system_prompt(conversation_id=conv, request="fix the bug", user_text="fix the bug", code_folder=tmp_path)
    monkeypatch.setattr(runtime, "_shortlist", lambda request: ranked)
    conv = sessions.create(str(tmp_path), mode="plan")["id"]
    prompt = contextvars.copy_context().run(offered)
    assert not [n for n in ("code_check", "code_edit", "code_write") if f'<tool name="{n}">' in prompt]


def test_a_file_a_skill_brings_is_written_by_its_name(tmp_path):
    """The looks kit is 90 kB: no model types that out, and none should. It is a write like any other: asked, shown, undone."""
    from primnox2.skills import loader
    from primnox2.tools.registry import ToolContext
    conv = sessions.create(str(tmp_path), mode="edits")["id"]
    ctx = ToolContext(conversation_id=conv, turn_id="t")
    args = {"path": "public/looks.js", "content": "skill:standout-looks/kit/looks.js"}
    kit = (loader.get("standout-looks").root / "kit" / "looks.js").read_text(encoding="utf-8")
    assert code_tools._write_precheck(args, ctx) is None and "+/* Primnox looks kit" in code_tools._write_preview(args, ctx)
    assert code_tools._write_file(args, ctx)["status"] == "success"
    assert (tmp_path / "public" / "looks.js").read_bytes().replace(b"\r\n", b"\n").decode() == kit
    for wrong in ("skill:standout-looks/../loader.py", "skill:standout-looks/kit/nothing.js", "skill:nobody/kit/looks.js"):
        assert "There is no file" in code_tools._write_precheck({**args, "content": wrong}, ctx)
    # Words that only speak of one are words.
    assert code_tools._of_skill("see skill:standout-looks/kit/looks.js\n") == "see skill:standout-looks/kit/looks.js\n"


def _offered_or_not(tmp_path):
    conv = sessions.create(str(tmp_path), mode="auto")["id"]
    code_tools.ACTIVE.set(tmp_path)
    offered = lambda: runtime._system_prompt(conversation_id=conv, request="fix the bug", user_text="fix the bug", code_folder=tmp_path)       # noqa: E731
    assert [offered()[m.start() - 90:m.end() + 60] for m in re.finditer("code_check", offered())] == []
    assert "code_edit" in offered()
    checks.set_command(tmp_path, "python -m pytest -q")
    try:
        assert "code_check" in offered()
    finally:
        checks.set_command(tmp_path, None)
