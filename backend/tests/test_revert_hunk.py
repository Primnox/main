"""Reject one hunk of an uncommitted change (tracker 9.4).

Reject puts that hunk back as it is in the last commit and leaves the rest of
the file alone. It is refused, changing nothing, when the file changed since
the diff was shown (Primnox may still be editing it), for a new file (reject
would mean deleting it: Undo file changes does that), and for a hunk that
isn't there.
"""
from __future__ import annotations

import shutil
import subprocess

import pytest

from primnox2.coding import project

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")

BEFORE = "".join(f"line {i}\n" for i in range(1, 31))


def _git(folder, *args):
    # The machine's own autocrlf setting would rewrite the line endings under test.
    subprocess.run(["git", "-C", str(folder), "-c", "user.email=t@t", "-c", "user.name=t",
                    "-c", "core.autocrlf=false", *args],
                   check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "app.py").write_text(BEFORE)
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "start")
    # Two changes far apart: two hunks.
    lines = BEFORE.splitlines(keepends=True)
    lines[2] = "line 3 CHANGED\n"
    lines[26] = "line 27 CHANGED\n"
    lines.insert(27, "an added line\n")
    (tmp_path / "app.py").write_text("".join(lines))
    return tmp_path


def _hunks(diff: str) -> int:
    return sum(1 for l in diff.splitlines() if l.startswith("@@"))


def test_the_diff_says_how_many_hunks_and_carries_a_fingerprint(repo):
    d = project.git_diff(repo, "app.py")
    assert _hunks(d["diff"]) == 2
    assert d["hash"] and len(d["hash"]) >= 12


def test_rejecting_the_second_hunk_keeps_the_first(repo):
    d = project.git_diff(repo, "app.py")
    after = project.revert_hunk(repo, "app.py", 1, d["hash"])
    text = (repo / "app.py").read_text()
    assert "line 3 CHANGED" in text, "the other hunk is untouched"
    assert "line 27 CHANGED" not in text and "an added line" not in text
    assert "line 27\n" in text
    assert _hunks(after["diff"]) == 1 and after["hash"] != d["hash"]


def test_rejecting_both_one_after_the_other_gives_the_committed_file(repo):
    d = project.git_diff(repo, "app.py")
    d = project.revert_hunk(repo, "app.py", 0, d["hash"])
    d = project.revert_hunk(repo, "app.py", 0, d["hash"])
    assert (repo / "app.py").read_text() == BEFORE
    assert d["diff"] == ""


def test_a_file_changed_since_it_was_shown_is_left_alone(repo):
    d = project.git_diff(repo, "app.py")
    (repo / "app.py").write_text((repo / "app.py").read_text() + "more from Primnox\n")
    snapshot = (repo / "app.py").read_text()
    with pytest.raises(project.PathError, match="changed since"):
        project.revert_hunk(repo, "app.py", 0, d["hash"])
    assert (repo / "app.py").read_text() == snapshot


def test_a_hunk_that_is_not_there_is_refused(repo):
    d = project.git_diff(repo, "app.py")
    for bad in (2, -1):
        with pytest.raises(project.PathError):
            project.revert_hunk(repo, "app.py", bad, d["hash"])


def test_a_new_file_is_refused_not_deleted(repo):
    (repo / "new.py").write_text("print('hi')\n")
    d = project.git_diff(repo, "new.py")
    with pytest.raises(project.PathError, match="new file"):
        project.revert_hunk(repo, "new.py", 0, d["hash"])
    assert (repo / "new.py").exists()
    # Also once it has been staged.
    _git(repo, "add", "new.py")
    d = project.git_diff(repo, "new.py")
    with pytest.raises(project.PathError, match="new file"):
        project.revert_hunk(repo, "new.py", 0, d["hash"])
    assert (repo / "new.py").exists()


def test_a_path_outside_the_folder_is_refused(repo):
    with pytest.raises(project.PathError):
        project.revert_hunk(repo, "../elsewhere.py", 0, "x")


def test_a_file_without_a_final_newline(repo):
    (repo / "app.py").write_text(BEFORE.replace("line 30\n", "line 30 CHANGED"))
    d = project.git_diff(repo, "app.py")
    project.revert_hunk(repo, "app.py", 0, d["hash"])
    assert (repo / "app.py").read_text() == BEFORE


def test_a_staged_change_is_put_back_in_the_working_file(repo):
    _git(repo, "add", "app.py")
    d = project.git_diff(repo, "app.py")
    project.revert_hunk(repo, "app.py", 0, d["hash"])
    assert "line 3 CHANGED" not in (repo / "app.py").read_text()
    assert _hunks(project.git_diff(repo, "app.py")["diff"]) == 1


def test_unicode_and_crlf_lines(repo):
    text = BEFORE.replace("line 5\n", "línea 5 ✓\n").replace("\n", "\r\n")
    (repo / "app.py").write_bytes(BEFORE.replace("\n", "\r\n").encode())
    _git(repo, "commit", "--allow-empty", "-qam", "crlf")   # already CRLF on Windows
    (repo / "app.py").write_bytes(text.encode())
    d = project.git_diff(repo, "app.py")
    project.revert_hunk(repo, "app.py", 0, d["hash"])
    assert (repo / "app.py").read_bytes() == BEFORE.replace("\n", "\r\n").encode()


def test_the_route(repo, monkeypatch):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    from primnox2.coding import sessions

    monkeypatch.setattr(sessions, "folder_for", lambda cid: repo)
    c = TestClient(app)
    d = c.get("/code/sessions/s/git/diff", params={"path": "app.py"}).json()
    r = c.post("/code/sessions/s/git/revert-hunk", json={"path": "app.py", "hunk": 0, "seen": d["hash"]})
    assert r.status_code == 200 and _hunks(r.json()["diff"]) == 1
    stale = c.post("/code/sessions/s/git/revert-hunk", json={"path": "app.py", "hunk": 0, "seen": d["hash"]})
    assert stale.status_code == 409 and "changed since" in stale.json()["detail"]
    bad = c.post("/code/sessions/s/git/revert-hunk", json={"path": "app.py", "hunk": "x", "seen": "y"})
    assert bad.status_code == 400
