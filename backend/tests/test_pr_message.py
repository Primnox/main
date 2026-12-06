"""A pull request title and description drafted from the branch (tracker 9.8).

A suggestion in the form, never an opened PR. It describes what the branch
adds over its base (commits and diff), leaves uncommitted work out, and a
model that is down leaves the form empty with a reason.
"""
from __future__ import annotations

import shutil
import subprocess
from types import SimpleNamespace

import pytest

from primnox2.coding import pr_message, project

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def _git(folder, *args):
    subprocess.run(["git", "-C", str(folder), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                   check=True, capture_output=True)


def _commit(folder, name, text, msg):
    (folder / name).write_text(text)
    _git(folder, "add", "-A")
    _git(folder, "commit", "-qm", msg)


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, "app.py", "x = 1\n", "Add the app")
    _git(tmp_path, "checkout", "-qb", "feature")
    _commit(tmp_path, "app.py", "x = 2\n", "Bump x\n\nBecause 1 was wrong.")
    _commit(tmp_path, "util.py", "def f(): pass\n", "Add a helper")
    return tmp_path


def _answer(title, body="", seen=None, error=None):
    def call(messages, schema, **kw):
        if seen is not None:
            seen.append(messages)
        data = None if title is None else {"title": title, "body": body}
        return SimpleNamespace(data=data, error=error)
    return call


def test_it_drafts_from_the_commits_and_diff_the_branch_adds(repo):
    seen = []
    r = pr_message.draft(repo, call=_answer("Fix x and add a helper", "Fixes x.\n\n- Bump x\n- Add f", seen))
    assert r == {"title": "Fix x and add a helper", "body": "Fixes x.\n\n- Bump x\n- Add f", "base": "main"}
    asked = seen[0][-1]["content"]
    assert "Branch feature, into main" in asked
    assert "Bump x" in asked and "Because 1 was wrong." in asked and "Add a helper" in asked
    assert "+x = 2" in asked and "+def f(): pass" in asked
    assert "Add the app" not in asked          # already on main: not part of this PR


def test_uncommitted_work_is_not_described(repo):
    (repo / "app.py").write_text("x = 99\n")
    seen = []
    pr_message.draft(repo, call=_answer("T", seen=seen))
    assert "x = 99" not in seen[0][-1]["content"]


def test_master_is_found_when_there_is_no_main(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "master")
    _commit(tmp_path, "a", "1", "first")
    _git(tmp_path, "checkout", "-qb", "work")
    _commit(tmp_path, "a", "2", "second")
    assert pr_message.draft(tmp_path, call=_answer("T"))["base"] == "master"


def test_the_remotes_default_branch_wins(repo, tmp_path_factory):
    remote = tmp_path_factory.mktemp("remote")
    _git(remote, "init", "-q", "--bare", "-b", "trunk")
    _git(repo, "branch", "trunk", "main")
    _git(repo, "remote", "add", "origin", str(remote))
    _git(repo, "push", "-q", "origin", "trunk")
    _git(repo, "remote", "set-head", "origin", "trunk")
    assert pr_message.base_branch(repo, "feature") == "origin/trunk"


def test_nothing_to_describe_says_why(repo, tmp_path):
    _git(repo, "checkout", "-q", "main")
    with pytest.raises(project.GitError, match="no main or master branch to compare main with"):
        pr_message.draft(repo, call=_answer("T"))
    _git(repo, "checkout", "-qb", "empty")
    with pytest.raises(project.GitError, match="empty has no commits that main doesn't have"):
        pr_message.draft(repo, call=_answer("T"))
    _git(repo, "checkout", "-q", "--detach", "HEAD")
    with pytest.raises(project.GitError, match="Not on a branch"):
        pr_message.draft(repo, call=_answer("T"))
    with pytest.raises(project.GitError):
        pr_message.draft(tmp_path / "nowhere", call=_answer("T"))


def test_a_model_that_fails_leaves_a_reason_not_an_error(repo):
    r = pr_message.draft(repo, call=_answer(None, error="timed out"))
    assert r == {"title": "", "body": "", "base": "main", "reason": "timed out"}

    def boom(*a, **k):
        raise ConnectionError("x")
    r = pr_message.draft(repo, call=boom)
    assert r["title"] == "" and "ConnectionError" in r["reason"]

    r = pr_message.draft(repo, call=_answer("   ", "body only"))
    assert r["title"] == "" and r["reason"]


def test_title_is_tidied_and_the_body_is_bounded(repo):
    r = pr_message.draft(repo, call=_answer('"Title: ' + "word " * 30 + '."\nsecond line', "b" * 9000))
    assert len(r["title"]) <= 72 and "\n" not in r["title"] and not r["title"].endswith(".")
    assert len(r["body"]) <= pr_message.BODY_MAX + 3 and r["body"].endswith("…")
    r = pr_message.draft(repo, call=_answer("Fine", None))       # a body that isn't a string
    assert r["body"] == ""


def test_a_huge_diff_is_cut_with_a_note(repo):
    _commit(repo, "big.txt", "line\n" * 20_000, "Add a big file")
    seen = []
    pr_message.draft(repo, call=_answer("T", seen=seen))
    asked = seen[0][-1]["content"]
    assert "the rest of the diff isn't shown" in asked
    assert len(asked) < pr_message.MAX_DIFF_CHARS + 2_000


def test_the_route_drafts_for_a_session_and_says_why_when_it_cant(repo, monkeypatch):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    from primnox2.coding import sessions
    from primnox2.models import oneshot
    monkeypatch.setattr(oneshot, "complete_json_any", _answer("Fix x", "- Bump x"))
    sid = sessions.create(str(repo))["id"]
    with TestClient(app) as c:
        r = c.post(f"/code/sessions/{sid}/git/draft-pr")
        assert r.status_code == 200 and r.json() == {"title": "Fix x", "body": "- Bump x", "base": "main"}
        _git(repo, "checkout", "-qb", "empty", "main")
        r = c.post(f"/code/sessions/{sid}/git/draft-pr")
        assert r.status_code == 400 and "no commits" in r.text
