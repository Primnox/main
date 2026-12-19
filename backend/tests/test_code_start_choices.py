"""What the Code start screen chooses before a session exists: a folder's
branches, a new folder to start from scratch, and the branch to work on."""
import subprocess

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.coding import project

git = project._git_exe()
pytestmark = pytest.mark.skipif(git is None, reason="git not installed")


def _repo(folder):
    subprocess.run([git, "init", "-q", "-b", "main", str(folder)], check=True)
    subprocess.run([git, "-C", str(folder), "config", "user.email", "t@example.com"], check=True)
    subprocess.run([git, "-C", str(folder), "config", "user.name", "T"], check=True)
    (folder / "a.txt").write_text("a", encoding="utf-8")
    project.commit(folder, "first")
    subprocess.run([git, "-C", str(folder), "branch", "feature"], check=True)


def test_a_folders_branches_before_a_session(tmp_path):
    _repo(tmp_path)
    r = TestClient(app).get("/code/folder-branches", params={"folder": str(tmp_path)})
    assert r.json()["current"] == "main" and set(r.json()["branches"]) == {"main", "feature"} and r.json()["repo"]


def test_a_folder_that_isnt_a_repository_has_none(tmp_path):
    r = TestClient(app).get("/code/folder-branches", params={"folder": str(tmp_path)})
    assert r.json() == {"branches": [], "current": None, "repo": False}
    assert TestClient(app).get("/code/folder-branches", params={"folder": str(tmp_path / "gone")}).json()["repo"] is False


def test_start_from_scratch_makes_a_new_repository(tmp_path, monkeypatch):
    monkeypatch.setattr(project, "NEW_PROJECTS", tmp_path)
    first = TestClient(app).post("/code/new-project", json={"name": "Trip planner"}).json()["folder"]
    second = TestClient(app).post("/code/new-project", json={"name": "Trip planner"}).json()["folder"]
    assert first.endswith("Trip planner") and second.endswith("Trip planner 2")
    assert (tmp_path / "Trip planner" / ".git").exists()


def test_a_session_starts_on_the_chosen_branch(tmp_path):
    _repo(tmp_path)
    r = TestClient(app).post("/code/sessions", json={"folder": str(tmp_path), "branch": "feature"})
    assert r.status_code == 200, r.text
    assert project.branches(tmp_path)["current"] == "feature"


def test_a_worktree_starts_from_the_chosen_branch(tmp_path):
    _repo(tmp_path)
    subprocess.run([git, "-C", str(tmp_path), "switch", "-q", "feature"], check=True)
    (tmp_path / "b.txt").write_text("b", encoding="utf-8")
    project.commit(tmp_path, "on feature")
    subprocess.run([git, "-C", str(tmp_path), "switch", "-q", "main"], check=True)
    r = TestClient(app).post("/code/sessions", json={"folder": str(tmp_path), "branch": "feature", "worktree": True})
    assert r.status_code == 200, r.text
    from pathlib import Path
    assert (Path(r.json()["folder"]) / "b.txt").exists()
    assert project.branches(tmp_path)["current"] == "main"


def test_a_switch_that_would_lose_work_says_what_to_do(tmp_path):
    _repo(tmp_path)
    subprocess.run([git, "-C", str(tmp_path), "switch", "-q", "feature"], check=True)
    (tmp_path / "a.txt").write_text("feature", encoding="utf-8")
    project.commit(tmp_path, "change a")
    subprocess.run([git, "-C", str(tmp_path), "switch", "-q", "main"], check=True)
    (tmp_path / "a.txt").write_text("uncommitted", encoding="utf-8")
    r = TestClient(app).post("/code/sessions", json={"folder": str(tmp_path), "branch": "feature"})
    assert r.status_code == 400 and "Worktree" in r.json()["detail"] and "fatal" not in r.json()["detail"]
