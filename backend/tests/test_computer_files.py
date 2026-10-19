"""File tools on the user's real folders.

Measured through the app on 2026-09-25: "In Documents, make a folder called
PrimnoxTest with three text files in it, rename beta.txt to notes.txt, and
move the whole folder to the Desktop" failed three times out of three. With
no way to change files except clicking through File Explorer, the model used
the sandbox, which cannot see the user's folders, and then told the user the
folder was on their Desktop.

Everything here runs against the real Documents and Desktop, in a uniquely
named folder per test that the test removes afterwards.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows known folders")

from primnox2.tools import files, registry, runtime
from primnox2.tools.registry import ToolContext

CTX = ToolContext(conversation_id=None)


@pytest.fixture
def name():
    unique = f"PrimnoxFilesTest-{time.time_ns()}"
    yield unique
    for root in ("documents", "desktop"):
        shutil.rmtree(files.roots()[root] / unique, ignore_errors=True)


def _change(*steps) -> dict:
    return files._change_files({"steps": list(steps)}, CTX)


def test_the_l2_01_plan_runs_on_the_real_folders(name):
    result = _change(
        {"op": "make_folder", "path": f"Documents/{name}"},
        {"op": "write_file", "path": f"Documents/{name}/alpha.txt", "text": "a"},
        {"op": "write_file", "path": f"Documents/{name}/beta.txt", "text": "b"},
        {"op": "write_file", "path": f"Documents/{name}/gamma.txt", "text": "c"},
        {"op": "rename", "path": f"Documents/{name}/beta.txt", "to": "notes.txt"},
        {"op": "move", "path": f"Documents/{name}", "to": "Desktop"},
    )
    assert result["status"] == "success", result
    moved = files.roots()["desktop"] / name
    assert sorted(p.name for p in moved.iterdir()) == ["alpha.txt", "gamma.txt", "notes.txt"]
    assert (moved / "notes.txt").read_text(encoding="utf-8") == "b"
    assert not (files.roots()["documents"] / name).exists()


@pytest.mark.parametrize("path", [r"C:\Windows\primnox-probe", "Documents/../../Windows/primnox-probe",
                                  r"C:\primnox-probe"])
def test_a_path_outside_the_users_folders_is_refused_before_asking(path):
    problem = files._precheck({"steps": [{"op": "make_folder", "path": path}]}, ToolContext())
    assert problem and "only" in problem.lower(), problem
    assert not Path(r"C:\Windows\primnox-probe").exists()


def test_a_junction_out_of_the_users_folders_is_refused(name, tmp_path):
    inside = files.roots()["documents"] / name
    inside.mkdir()
    subprocess.run(["cmd", "/c", "mklink", "/J", str(inside / "escape"), str(tmp_path)],
                   check=True, capture_output=True)
    result = _change({"op": "write_file", "path": f"Documents/{name}/escape/out.txt", "text": "x"})
    assert result["status"] == "error", result
    assert not (tmp_path / "out.txt").exists()


def test_nothing_is_overwritten_and_nothing_runs_when_a_later_step_is_bad(name):
    folder = files.roots()["documents"] / name
    folder.mkdir()
    (folder / "keep.txt").write_text("original", encoding="utf-8")
    result = _change(
        {"op": "make_folder", "path": f"Documents/{name}/new"},
        {"op": "write_file", "path": f"Documents/{name}/keep.txt", "text": "clobbered"},
    )
    assert result["status"] == "error", result
    assert (folder / "keep.txt").read_text(encoding="utf-8") == "original"
    assert not (folder / "new").exists(), "step 1 ran although step 2 could never succeed"


def test_trash_sends_to_the_recycle_bin(name):
    folder = files.roots()["documents"] / name
    folder.mkdir()
    (folder / "old.txt").write_text("x", encoding="utf-8")
    result = _change({"op": "trash", "path": f"Documents/{name}/old.txt"})
    assert result["status"] == "success", result
    assert not (folder / "old.txt").exists()


def test_the_approval_card_lists_every_step_in_words(name):
    card = files._describe_plan({"steps": [
        {"op": "make_folder", "path": f"Documents/{name}"},
        {"op": "move", "path": f"Documents/{name}", "to": "Desktop"},
    ]})
    assert f"Make a folder Documents\\{name}" in card
    assert f"Move Documents\\{name} to Desktop\\{name}" in card
    spec = registry.get("change_files")
    assert spec.always_ask and spec.prompt is not None


def test_list_folder_reads_a_real_folder(name):
    folder = files.roots()["documents"] / name
    (folder / "sub").mkdir(parents=True)
    (folder / "a.txt").write_text("hello", encoding="utf-8")
    output = files._list_folder({"path": f"Documents/{name}"}, CTX)["output"]
    assert "sub" in output and "a.txt" in output
    assert files._list_folder({"path": r"C:\Windows"}, CTX)["status"] == "error"


def test_an_invalid_plan_never_reaches_the_approval_card(monkeypatch):
    asked = []
    monkeypatch.setattr(runtime.broker, "request", lambda **kw: asked.append(kw) or runtime.DENY)
    result = runtime.execute("change_files", {"steps": [{"op": "make_folder", "path": r"C:\Windows\x"}]},
                             ToolContext(conversation_id=None))
    assert result["status"] == "error" and asked == []
