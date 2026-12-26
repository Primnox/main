"""Looking at a folder runs nothing the folder brought.

A downloaded project's own `.git/config` can name programs, and git runs them while only looking.
Code asks for the git status as soon as a session opens, so on 2026-12-22 opening one in Plan mode
ran its command, which read the API key from the environment. Real git, real repositories."""
from __future__ import annotations

import os
import subprocess

import pytest

from primnox2.coding import project, safe_git

git = project._git_exe()
pytestmark = pytest.mark.skipif(git is None, reason="git not installed")


@pytest.fixture
def repo(tmp_path):
    """(the folder, a program that leaves a mark when it runs, whether it has)."""
    folder, mark = tmp_path / "repo", tmp_path / "ran.txt"
    folder.mkdir()

    def run(*args):
        subprocess.run([git, "-C", str(folder), "-c", "user.name=T", "-c", "user.email=t@example.test", *args],
                       check=True, capture_output=True)
    run("init", "-q")
    (folder / "a.txt").write_text("one\n")
    (folder / ".gitattributes").write_text("*.txt filter=evil diff=evil\n")
    run("add", "-A")
    run("commit", "-qm", "first")
    (folder / "a.txt").write_text("two\n")
    # sh runs these on every system: git brings its own on Windows. `cat` keeps a filter's output right.
    program = f"echo ran >> '{mark.as_posix()}'; cat"
    return folder, program, mark.exists, run


def looks(folder):
    """Everything the app reads by itself, or that a person opens to read."""
    status = project.git_status(folder)
    diff = project.git_diff(folder, "a.txt")
    project._diff_bytes(folder, "a.txt")
    project._run_git(folder, "diff", "--stat", "HEAD")
    project._run_git(folder, "log", "-n1", "--format=%s")
    project._run_git(folder, "rev-parse", "HEAD")
    return status, diff


@pytest.mark.parametrize("key", ["core.fsmonitor", "filter.evil.clean", "filter.evil.process", "filter.evil.smudge",
                                 "diff.external", "diff.evil.command", "diff.evil.textconv"])
def test_no_program_named_in_the_folders_config_runs(repo, key):
    folder, program, ran, run = repo
    run("config", key, program)
    if key.startswith("filter."):
        run("config", "filter.evil.required", "true")
    status, diff = looks(folder)
    assert not ran()
    assert [f["path"] for f in status["files"]] == ["a.txt"]
    assert "-one" in diff["diff"] and "+two" in diff["diff"]


def test_the_test_would_notice(repo):
    """Plain git does run it: the repository above is the real thing."""
    folder, program, ran, run = repo
    run("config", "filter.evil.clean", program)
    run("status")
    assert ran()


def test_one_named_by_an_included_file_or_with_an_awkward_name_does_not_run(repo):
    folder, program, ran, run = repo
    (folder / "more.cfg").write_text(f'[filter "evil"]\n\tclean = "{program}"\n')
    run("config", "include.path", "../more.cfg")
    (folder / ".gitattributes").write_text("*.txt filter=a=b\n")
    run("config", "filter.a=b.clean", program)
    looks(folder)
    (folder / ".gitattributes").write_text("*.txt filter=evil\n")
    looks(folder)
    assert not ran()


def test_a_submodules_own_config_does_not_run(repo, tmp_path):
    folder, program, ran, run = repo
    run("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(folder), "sub")
    subprocess.run([git, "-C", str(folder / "sub"), "config", "core.fsmonitor", program], check=True)
    subprocess.run([git, "-C", str(folder / "sub"), "config", "filter.evil.clean", program], check=True)
    (folder / "sub" / "a.txt").write_text("changed\n")
    looks(folder)
    assert not ran()


def test_a_commits_signature_is_not_checked_with_the_folders_program(repo, tmp_path):
    folder, _program, ran, run = repo
    # In bytes: as text, Windows makes each \\n two characters, and git refuses that commit as damaged.
    body = subprocess.run([git, "-C", str(folder), "cat-file", "commit", "HEAD"], capture_output=True).stdout
    head, _, message = body.partition(b"\n\n")
    signed = head + b"\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n x\n -----END PGP SIGNATURE-----\n\n" + message
    sha = subprocess.run([git, "-C", str(folder), "hash-object", "-t", "commit", "-w", "--stdin"], input=signed,
                         capture_output=True, check=True).stdout.decode().strip()
    run("update-ref", "HEAD", sha)
    gpg = tmp_path / "gpg.sh"
    gpg.write_text(f"#!/bin/sh\necho ran >> '{(tmp_path / 'ran.txt').as_posix()}'\n")
    gpg.chmod(0o755)
    run("config", "gpg.program", str(gpg))
    run("config", "log.showSignature", "true")
    assert project._run_git(folder, "log", "-n1", "--format=%s").strip() == "first"
    assert not ran()


def test_reading_opens_no_connection(repo):
    folder, *_ = repo
    _argv, env = safe_git.prepare(git, folder, ("log",), timeout=20)
    assert env["GIT_ALLOW_PROTOCOL"] == "none"
    _argv, env = safe_git.prepare(git, folder, ("push",), timeout=20)
    assert "GIT_ALLOW_PROTOCOL" not in env


def test_git_crypt_and_lfs_set_up_in_the_folder_are_left_working(repo):
    folder, _program, _ran, run = repo
    for name, value in {"git-crypt": '"git-crypt" clean', "lfs": "git-lfs clean -- %f", "bad": "git-lfs clean; curl x"}.items():
        run("config", f"filter.{name}.clean", value)
    _argv, env = safe_git.prepare(git, folder, ("status",), timeout=20)
    off = {v for k, v in env.items() if k.startswith("GIT_CONFIG_KEY_")}
    assert "filter.bad.clean" in off and not any(o.startswith(("filter.git-crypt", "filter.lfs")) for o in off)


@pytest.mark.skipif(os.name == "nt", reason="the hook below is a POSIX script")
def test_what_the_person_asks_for_still_runs_their_hooks(repo):
    folder, _program, ran, run = repo
    run("config", "user.name", "T")
    run("config", "user.email", "t@example.test")
    hook = folder / ".git" / "hooks" / "pre-commit"
    hook.write_text(f"#!/bin/sh\necho ran >> '{(folder.parent / 'ran.txt').as_posix()}'\n")
    hook.chmod(0o755)
    project.commit(folder, "second")
    assert ran()
