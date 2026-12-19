"""Making a worktree for a Code session: a leftover branch, an empty repository,
and git's own words never reaching the person."""
import shutil
import subprocess

import pytest

from primnox2.coding import project

pytestmark = pytest.mark.skipif(project._git_exe() is None, reason="git not installed")


def _repo(folder, commit=True):
    git = project._git_exe()
    subprocess.run([git, "init", "-q", "-b", "main", str(folder)], check=True)
    subprocess.run([git, "-C", str(folder), "config", "user.email", "t@example.com"], check=True)
    subprocess.run([git, "-C", str(folder), "config", "user.name", "T"], check=True)
    if commit:
        (folder / "a.txt").write_text("a", encoding="utf-8")
        project.commit(folder, "first")


def test_a_branch_left_by_a_deleted_worktree_does_not_block_the_name(tmp_path):
    _repo(tmp_path)
    first = project.add_worktree(tmp_path, "Try it")
    git = project._git_exe()
    # Deleted by hand, as a person does: the folder goes, the branch stays.
    shutil.rmtree(first)
    subprocess.run([git, "-C", str(tmp_path), "worktree", "prune"], check=True)
    second = project.add_worktree(tmp_path, "Try it")
    assert second.exists() and second.name == "try-it-2"


def test_an_empty_repository_says_to_commit_first(tmp_path):
    _repo(tmp_path, commit=False)
    with pytest.raises(project.GitError, match="no commits yet"):
        project.add_worktree(tmp_path, "x")


def test_gits_own_words_are_not_the_detail(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    from primnox2.coding import sessions

    monkeypatch.setattr(sessions, "_real_folder", lambda f: tmp_path)

    def refuse(*_a, **_k):
        raise project.GitError("fatal: could not lock config file .git/config: Permission denied")

    monkeypatch.setattr(project, "add_worktree", refuse)
    r = TestClient(app).post("/code/sessions", json={"folder": str(tmp_path), "worktree": True})
    assert r.status_code == 400
    assert "fatal" not in r.json()["detail"] and r.json()["detail"].startswith("Couldn't make a worktree. ")
