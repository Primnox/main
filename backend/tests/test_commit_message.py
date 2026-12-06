"""A commit message drafted from the diff, so committing is one click.

The draft is a suggestion in the box, never a commit: the person still
presses Commit. It reads only the files being committed, follows the style
of the repository's recent subjects, and a model that is down leaves the box
empty with a reason instead of failing the dialog.
"""
from __future__ import annotations

import shutil
import subprocess
from types import SimpleNamespace

import pytest

from primnox2.coding import commit_message, project

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def _git(folder, *args):
    subprocess.run(["git", "-C", str(folder), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                   check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "app.py").write_text("x = 1\n")
    (tmp_path / "other.py").write_text("y = 1\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "Add the app")
    (tmp_path / "app.py").write_text("x = 2\n")
    (tmp_path / "other.py").write_text("y = 2\n")
    (tmp_path / "new.py").write_text("z = 3\n")
    return tmp_path


def _answer(message, seen=None):
    def call(messages, schema, **kw):
        if seen is not None:
            seen.append(messages)
        return SimpleNamespace(data={"message": message} if message is not None else None, error=None if message else "down")
    return call


def test_it_drafts_from_the_diff_and_the_repos_own_style(repo):
    seen = []
    r = commit_message.draft(repo, None, call=_answer("Bump x and y, add z", seen))
    assert r == {"message": "Bump x and y, add z"}
    asked = seen[0][-1]["content"]
    assert "-x = 1" in asked and "+x = 2" in asked and "+z = 3" in asked
    assert "Add the app" in asked          # recent subjects, for style


def test_only_the_files_being_committed_are_read(repo):
    seen = []
    commit_message.draft(repo, ["app.py"], call=_answer("Bump x", seen))
    asked = seen[0][-1]["content"]
    assert "+x = 2" in asked and "y = 2" not in asked and "z = 3" not in asked


def test_the_draft_is_cleaned(repo):
    r = commit_message.draft(repo, None, call=_answer('```\n"Fix: bump x."\n\nLonger body here.\n```'))
    assert r["message"] == "Fix: bump x\n\nLonger body here."


def test_a_long_subject_is_cut_to_a_line(repo):
    r = commit_message.draft(repo, None, call=_answer("word " * 40))
    assert len(r["message"].splitlines()[0]) <= 72


def test_no_model_leaves_it_empty_with_a_reason(repo):
    r = commit_message.draft(repo, None, call=_answer(None))
    assert r["message"] == "" and r["reason"]


def test_an_error_never_escapes(repo):
    def boom(*a, **k):
        raise RuntimeError("network")
    r = commit_message.draft(repo, None, call=boom)
    assert r["message"] == "" and r["reason"]


def test_nothing_to_commit_says_so(repo):
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "all")
    with pytest.raises(project.GitError):
        commit_message.draft(repo, None, call=_answer("x"))


def test_a_huge_diff_is_cut_before_it_is_sent(repo):
    (repo / "big.py").write_text("a = 1\n" * 50_000)
    seen = []
    commit_message.draft(repo, None, call=_answer("Add big", seen))
    assert len(seen[0][-1]["content"]) < commit_message.MAX_DIFF_CHARS + 4_000


def test_the_route_drafts_for_a_session(repo, monkeypatch):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    from primnox2.coding import sessions
    from primnox2.models import oneshot
    monkeypatch.setattr(oneshot, "complete_json_any", _answer("Bump x"))
    sid = sessions.create(str(repo))["id"]
    with TestClient(app) as c:
        r = c.post(f"/code/sessions/{sid}/git/draft-message", json={"paths": ["app.py"]})
    assert r.status_code == 200 and r.json() == {"message": "Bump x"}
